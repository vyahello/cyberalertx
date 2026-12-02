import { API_BASE } from "@/lib/api";

/**
 * /sitemap.xml — every indexable page: both edition homes, the topic
 * sections, and every published article edition in the archive.
 *
 * The document is built, validated and stored by the API
 * (`cyberalertx/seo/sitemap.py`): complete inventory, URL count equal to the
 * inventory, unique URLs, well-formed XML, no sudden drop. It is replaced only
 * by a newer copy that passed those checks, so this route either serves the
 * last known good sitemap or, if none has ever been built or the API cannot
 * be reached, answers 503 with Retry-After and no-store. It never serves a
 * partial or empty sitemap (the old `app/sitemap.ts` did: an API timeout
 * produced a homes-and-topics-only document that was cached for an hour).
 */
export const dynamic = "force-dynamic";

/** The API answers from disk; a cold first build takes a few seconds. */
const TIMEOUT_MS = 20_000;

function unavailable(retryAfter = "300"): Response {
  return new Response("Sitemap temporarily unavailable.\n", {
    status: 503,
    headers: {
      "Content-Type": "text/plain; charset=utf-8",
      "Cache-Control": "no-store",
      "Retry-After": retryAfter,
      "X-Robots-Tag": "noindex",
    },
  });
}

export async function GET(): Promise<Response> {
  let res: Response;
  try {
    res = await fetch(`${API_BASE}/seo/sitemap.xml`, {
      cache: "no-store",
      signal: AbortSignal.timeout(TIMEOUT_MS),
    });
  } catch (err) {
    console.warn(`[sitemap] API unreachable: ${err instanceof Error ? err.name : String(err)}`);
    return unavailable();
  }
  if (!res.ok) {
    console.warn(`[sitemap] API answered ${res.status} (${res.headers.get("x-sitemap-status") ?? "?"})`);
    return unavailable(res.headers.get("retry-after") ?? "300");
  }
  const body = await res.text();
  // The API validated it; this only guards against a proxy error page.
  if (!body.startsWith("<?xml") || !body.includes("<urlset")) {
    console.warn("[sitemap] API returned a non-sitemap body");
    return unavailable();
  }
  return new Response(body, {
    status: 200,
    headers: {
      "Content-Type": "application/xml; charset=utf-8",
      "Cache-Control": "public, max-age=300",
      "X-Sitemap-Status": res.headers.get("x-sitemap-status") ?? "",
      "X-Sitemap-Built": res.headers.get("x-sitemap-built") ?? "",
    },
  });
}
