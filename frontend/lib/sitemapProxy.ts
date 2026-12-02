/**
 * Fetch the sitemap the API built and decide whether it may be served.
 *
 * The API stores a validated sitemap and serves it as last known good
 * (cyberalertx/seo/sitemap.py). This module only has to make sure the copy
 * that reached us is the whole document. Anything else is a temporary
 * failure: the caller answers 503 with no-store, so neither a crawler nor a
 * cache ever keeps a partial sitemap, and nothing here is ever persisted.
 *
 * A body is accepted only when all of these hold:
 *  - the transfer finished (a reset or abort while reading is a failure);
 *  - its length matches Content-Length, when the API sent one;
 *  - it is UTF-8 and has the XML declaration, an <urlset> and the closing
 *    </urlset>;
 *  - it has as many <url> entries as X-Sitemap-Urls says;
 *  - its SHA-256 matches X-Sitemap-Sha256 (the hash of the stored document).
 *
 * The failure reasons keep two things apart:
 *  - `api_unavailable`: the API answered a deliberate 503 because it has no
 *    valid sitemap. This is an internal state, and the API's own reason is
 *    passed on.
 *  - Everything else: transport or upstream failures, temporary by nature.
 *
 * Log lines carry the reason and short facts (status, byte counts, error
 * class), never the document or any article text.
 */
import { createHash } from "node:crypto";

export const SITEMAP_TIMEOUT_MS = 20_000;
export const RETRY_AFTER_S = "300";

export type SitemapFailure =
  | "upstream_timeout"
  | "upstream_unreachable"
  | "api_unavailable"
  | "upstream_error"
  | "transfer_interrupted"
  | "length_mismatch"
  | "not_a_sitemap"
  | "truncated"
  | "count_mismatch"
  | "checksum_mismatch";

export type SitemapResult =
  | { ok: true; xml: string; status: string; built: string; urls: number }
  | { ok: false; reason: SitemapFailure; detail: string };

type FetchLike = (url: string, init: RequestInit) => Promise<Response>;

function errorName(err: unknown): string {
  if (err instanceof Error) {
    const cause = (err as { cause?: unknown }).cause;
    const code = cause && typeof cause === "object" && "code" in cause ? String((cause as { code: unknown }).code) : "";
    return code ? `${err.name}/${code}` : err.name;
  }
  return typeof err;
}

function isTimeout(err: unknown): boolean {
  return err instanceof Error && (err.name === "TimeoutError" || err.name === "AbortError");
}

/** Errors raised before a connection exists: the API was not reached. */
const CONNECT_CODES = new Set(["ECONNREFUSED", "ENOTFOUND", "EAI_AGAIN", "EHOSTUNREACH", "ENETUNREACH", "ECONNABORTED"]);

/** A fetch() rejection: timeout, not reached at all, or reached and then cut
 *  (undici rejects fetch() itself when the socket closes early enough). */
function classifyFetchError(err: unknown): SitemapFailure {
  if (isTimeout(err)) return "upstream_timeout";
  const cause = err instanceof Error ? (err as { cause?: { code?: unknown } }).cause : undefined;
  const code = cause && typeof cause.code === "string" ? cause.code : "";
  if (code === "UND_ERR_CONNECT_TIMEOUT" || code === "UND_ERR_HEADERS_TIMEOUT" || code === "UND_ERR_BODY_TIMEOUT") {
    return "upstream_timeout";
  }
  if (!code || CONNECT_CODES.has(code)) return "upstream_unreachable";
  return "transfer_interrupted"; // UND_ERR_SOCKET, ECONNRESET, EPIPE, content-length mismatch, …
}

function countUrls(xml: string): number {
  let n = 0;
  for (let i = xml.indexOf("<url>"); i !== -1; i = xml.indexOf("<url>", i + 5)) n++;
  return n;
}

export async function loadSitemap(
  apiBase: string,
  { fetchImpl = fetch as FetchLike, timeoutMs = SITEMAP_TIMEOUT_MS }: { fetchImpl?: FetchLike; timeoutMs?: number } = {},
): Promise<SitemapResult> {
  // One signal for the request and the body: a stalled transfer also ends.
  const signal = AbortSignal.timeout(timeoutMs);
  let res: Response;
  try {
    res = await fetchImpl(`${apiBase}/seo/sitemap.xml`, { cache: "no-store", signal });
  } catch (err) {
    return { ok: false, reason: classifyFetchError(err), detail: errorName(err) };
  }

  if (!res.ok) {
    // Drain so the connection is released; the body is not used.
    await res.arrayBuffer().catch(() => undefined);
    if (res.status === 503 && res.headers.get("x-sitemap-status") === "unavailable") {
      return { ok: false, reason: "api_unavailable", detail: res.headers.get("x-sitemap-reason") || "unknown" };
    }
    return { ok: false, reason: "upstream_error", detail: `HTTP ${res.status}` };
  }

  let bytes: Uint8Array;
  try {
    bytes = new Uint8Array(await res.arrayBuffer());
  } catch (err) {
    const reason = classifyFetchError(err);
    return { ok: false, reason: reason === "upstream_unreachable" ? "transfer_interrupted" : reason, detail: errorName(err) };
  }

  const declared = res.headers.get("content-length");
  if (declared !== null && Number(declared) !== bytes.byteLength) {
    return { ok: false, reason: "length_mismatch", detail: `${bytes.byteLength} of ${declared} bytes` };
  }

  let xml: string;
  try {
    xml = new TextDecoder("utf-8", { fatal: true }).decode(bytes);
  } catch {
    return { ok: false, reason: "not_a_sitemap", detail: "body is not UTF-8" };
  }
  if (!xml.startsWith("<?xml") || !xml.includes("<urlset")) {
    return { ok: false, reason: "not_a_sitemap", detail: `${bytes.byteLength} bytes without <urlset>` };
  }
  if (!xml.trimEnd().endsWith("</urlset>")) {
    return { ok: false, reason: "truncated", detail: `${bytes.byteLength} bytes, no closing </urlset>` };
  }

  const urls = countUrls(xml);
  const expected = res.headers.get("x-sitemap-urls");
  if (urls === 0 || (expected && Number(expected) !== urls)) {
    return { ok: false, reason: "count_mismatch", detail: `${urls} <url> entries, header says ${expected ?? "?"}` };
  }

  const sha = res.headers.get("x-sitemap-sha256");
  if (sha) {
    const actual = createHash("sha256").update(bytes).digest("hex");
    if (actual !== sha.trim().toLowerCase()) {
      return { ok: false, reason: "checksum_mismatch", detail: `sha256 ${actual.slice(0, 12)}… ≠ ${sha.slice(0, 12)}…` };
    }
  }

  return {
    ok: true,
    xml,
    status: res.headers.get("x-sitemap-status") ?? "",
    built: res.headers.get("x-sitemap-built") ?? "",
    urls,
  };
}

/** The HTTP answer for a result: the document, or a 503 nobody may cache. */
export function sitemapResponse(result: SitemapResult): Response {
  if (!result.ok) {
    return new Response("Sitemap temporarily unavailable.\n", {
      status: 503,
      headers: {
        "Content-Type": "text/plain; charset=utf-8",
        "Cache-Control": "no-store",
        "Retry-After": RETRY_AFTER_S,
        "X-Robots-Tag": "noindex",
        "X-Sitemap-Error": result.reason,
      },
    });
  }
  return new Response(result.xml, {
    status: 200,
    headers: {
      "Content-Type": "application/xml; charset=utf-8",
      "Cache-Control": "public, max-age=300",
      "X-Sitemap-Status": result.status,
      "X-Sitemap-Built": result.built,
      "X-Sitemap-Urls": String(result.urls),
    },
  });
}
