/**
 * Thin fetch wrapper for the Python backend.
 *
 * Two families of calls:
 *
 *   * Graceful (`fetchPosts`, `fetchPost`, …): time out after
 *     `DEFAULT_TIMEOUT_MS` and turn any failure into an empty list or null.
 *     For surfaces where a missing answer is acceptable: the related-stories
 *     pool, the sitemap, the RSS feed, card images.
 *
 *   * Strict (`fetchPostsStrict`, `fetchPostStrict`): the same request and
 *     timeout, but a timeout, network error, server error or malformed body
 *     throws `ApiUnavailableError`. Only a real answer comes back: a list
 *     (possibly empty) or, for one post, null on a genuine 404. Pages use
 *     these, so a transient API failure is never rendered and cached as an
 *     empty edition or a false "not found": during background revalidation
 *     Next.js keeps serving the last good page and retries on the next
 *     request.
 *
 * Both use Next.js's `next: { revalidate }` ISR knob — the route file is the
 * authority on freshness, this helper just plumbs it through.
 */
import type { LocalizedThreatPost } from "./types";

/** Where the API lives. Context-aware:
 *
 *  - SERVER-SIDE (SSR/ISR/RSC) → use the full URL. Configurable via
 *    `API_URL` env, defaults to localhost:8000 for local dev. This is
 *    the path Next.js renderer uses to populate pages.
 *
 *  - CLIENT-SIDE (browser, `useEffect` fetches) → use a RELATIVE URL
 *    (empty base). nginx on the same host routes `/healthz`, `/posts`,
 *    `/feedback` to the FastAPI upstream. A literal `http://localhost:8000`
 *    on the client would point at the *user's* machine — silent failure.
 *
 *  This is why FeedFreshness (a client-side polling component) used to
 *  render blank in production: the env var wasn't exposed to the browser
 *  (Next.js only ships `NEXT_PUBLIC_*` to the client), and the fallback
 *  hit the user's own port 8000.
 */
const _IS_SERVER = typeof window === "undefined";
export const API_BASE = _IS_SERVER
  ? (process.env.API_URL ?? "http://localhost:8000")
  : "";

/** ISR window — how long Next.js may serve a cached response before
 *  refreshing in the background. 60s = "live enough" without hammering. */
export const REVALIDATE_SECONDS = 60;

/**
 * A visitor's request waits at most 5 s for the API. `next build` is
 * different: it prerenders the homepages and topic pages in parallel against
 * one API process, nobody is waiting, and a page prerendered from a timed-out
 * call would ship as the release's empty first edition. So the build waits
 * up to 30 s per call, and a call that still fails fails the build (strict
 * helpers) instead of being baked in. Runtime requests keep 5 s.
 */
const BUILD_PHASE = process.env.NEXT_PHASE === "phase-production-build";
const DEFAULT_TIMEOUT_MS = BUILD_PHASE ? 30_000 : 5000;

interface FetchOptions {
  /** Override the ISR window for a single call (e.g. trending could be 30s). */
  revalidate?: number;
  /** Hard timeout in ms — beyond which we return empty rather than wait. */
  timeoutMs?: number;
}

interface PostsResponse {
  items: LocalizedThreatPost[];
  total: number;
}

/** Healthz body — duck-typed; backend may add fields without breaking us.
 *  All freshness fields are nullable on cold start (empty store). */
export interface FeedHealth {
  ok: boolean;
  stored_items: number;
  timestamp: string;
  latest_published_at: string | null;
  latest_urgent_at: string | null;
  minutes_since_last_urgent: number | null;
}

/** Fetch a single post by id — used by the detail page. Returns null on
 *  any failure, including 404, so the detail route can render an explicit
 *  "not found" UI without try/catch sprawl. */
export async function fetchPost(
  id: string,
  opts: FetchOptions = {},
): Promise<LocalizedThreatPost | null> {
  return getJson<LocalizedThreatPost>(
    `/posts/${encodeURIComponent(id)}`,
    opts,
  );
}

async function getJson<T>(path: string, opts: FetchOptions = {}): Promise<T | null> {
  const url = `${API_BASE}${path}`;
  const controller = new AbortController();
  const timeout = setTimeout(
    () => controller.abort(),
    opts.timeoutMs ?? DEFAULT_TIMEOUT_MS,
  );
  try {
    const res = await fetch(url, {
      signal: controller.signal,
      next: { revalidate: opts.revalidate ?? REVALIDATE_SECONDS },
      headers: { Accept: "application/json" },
    });
    if (!res.ok) {
      // 4xx/5xx — log on the server, treat as empty downstream. The UI's
      // empty-state messaging is the same whether the backend is down or
      // simply has no items, which is the right call for the homepage.
      console.warn(`[api] ${url} → ${res.status}`);
      return null;
    }
    return (await res.json()) as T;
  } catch (err) {
    // AbortError, network errors, JSON parse failures — same end state.
    console.warn(
      `[api] ${url} failed: ${err instanceof Error ? err.message : String(err)}`,
    );
    return null;
  } finally {
    clearTimeout(timeout);
  }
}

/**
 * The API did not give a usable answer: timeout, network failure, a non-2xx
 * status other than a genuine 404 on a single post, or a malformed body.
 * Thrown only by the strict helpers; never a statement about the content.
 */
export class ApiUnavailableError extends Error {
  readonly kind: "timeout" | "network" | "status" | "malformed";
  readonly status?: number;
  readonly path: string;
  constructor(path: string, kind: ApiUnavailableError["kind"], detail: string, status?: number) {
    super(`API unavailable (${kind}) for ${path}: ${detail}`);
    this.name = "ApiUnavailableError";
    this.kind = kind;
    this.status = status;
    this.path = path;
  }
}

/**
 * Strict JSON GET. Resolves with the parsed body for 2xx; with null for a 404
 * only when `notFoundIsNull`; throws `ApiUnavailableError` for everything
 * else.
 */
async function getJsonStrict<T>(
  path: string,
  opts: FetchOptions = {},
  notFoundIsNull = false,
): Promise<T | null> {
  const url = `${API_BASE}${path}`;
  const controller = new AbortController();
  const timeout = setTimeout(() => controller.abort(), opts.timeoutMs ?? DEFAULT_TIMEOUT_MS);
  let res: Response;
  try {
    res = await fetch(url, {
      signal: controller.signal,
      next: { revalidate: opts.revalidate ?? REVALIDATE_SECONDS },
      headers: { Accept: "application/json" },
    });
  } catch (err) {
    clearTimeout(timeout);
    const aborted = controller.signal.aborted;
    throw new ApiUnavailableError(
      path,
      aborted ? "timeout" : "network",
      aborted ? `no answer within ${opts.timeoutMs ?? DEFAULT_TIMEOUT_MS} ms` : String(err instanceof Error ? err.message : err),
    );
  }
  try {
    if (res.status === 404 && notFoundIsNull) return null;
    if (!res.ok) throw new ApiUnavailableError(path, "status", `HTTP ${res.status}`, res.status);
    try {
      return (await res.json()) as T;
    } catch (err) {
      throw new ApiUnavailableError(
        path,
        controller.signal.aborted ? "timeout" : "malformed",
        String(err instanceof Error ? err.message : err),
      );
    }
  } finally {
    clearTimeout(timeout);
  }
}

interface FetchPostsOptions extends FetchOptions {
  /** When true, the backend skips items that aren't already AI-cached
   *  instead of generating them on the fly. Use for related-threats
   *  pool fetches: a list view should never speculate-generate. */
  cachedOnly?: boolean;
}

/** Main feed — ranked by threat_score, filtered to a single source language.
 *
 * `language` is required: each locale page (en, uk) sees only items whose
 * original publication language matches. This keeps the feed monolingual
 * even though the metadata layer is bilingual. */
export async function fetchPosts(
  language: "en" | "ua",
  limit = 50,
  opts: FetchPostsOptions = {},
): Promise<LocalizedThreatPost[]> {
  const params = new URLSearchParams({ language, limit: String(limit) });
  if (opts.cachedOnly) params.set("cached_only", "1");
  const data = await getJson<PostsResponse>(`/posts?${params.toString()}`, opts);
  return data?.items ?? [];
}

/**
 * Strict feed: the API's list (possibly empty) or `ApiUnavailableError`.
 * Never turns a failure into an empty edition.
 */
export async function fetchPostsStrict(
  language: "en" | "ua",
  limit = 50,
  opts: FetchPostsOptions = {},
): Promise<LocalizedThreatPost[]> {
  const params = new URLSearchParams({ language, limit: String(limit) });
  if (opts.cachedOnly) params.set("cached_only", "1");
  const path = `/posts?${params.toString()}`;
  const data = await getJsonStrict<PostsResponse>(path, opts);
  if (!data || !Array.isArray(data.items)) {
    throw new ApiUnavailableError(path, "malformed", "response has no items list");
  }
  return data.items;
}

/**
 * Strict single post: the post, null on a genuine 404 (the API answered
 * "post not found"), or `ApiUnavailableError` for any failure.
 */
export async function fetchPostStrict(
  id: string,
  opts: FetchOptions = {},
): Promise<LocalizedThreatPost | null> {
  const path = `/posts/${encodeURIComponent(id)}`;
  const data = await getJsonStrict<LocalizedThreatPost>(path, opts, true);
  if (data !== null && (typeof data !== "object" || typeof (data as { id?: unknown }).id !== "string")) {
    throw new ApiUnavailableError(path, "malformed", "response is not a post");
  }
  return data;
}

/** Trending — urgent_action or Critical, scoped to a source language. */
export async function fetchTrending(
  language: "en" | "ua",
  limit = 10,
  opts: FetchOptions = {},
): Promise<LocalizedThreatPost[]> {
  const data = await getJson<PostsResponse>(
    `/posts/trending?language=${language}&limit=${limit}`,
    opts,
  );
  return data?.items ?? [];
}

/** Most recently published. */
export async function fetchLatest(
  limit = 20,
  opts: FetchOptions = {},
): Promise<LocalizedThreatPost[]> {
  const data = await getJson<PostsResponse>(`/posts/latest?limit=${limit}`, opts);
  return data?.items ?? [];
}

/** Lightweight liveness + freshness probe. Used by the header's "Updated
 *  X ago" indicator. Returns null on any failure — the indicator silently
 *  disappears rather than showing a stale or misleading time. */
export async function fetchFeedHealth(
  opts: FetchOptions = {},
): Promise<FeedHealth | null> {
  return getJson<FeedHealth>("/healthz", opts);
}

/** Submit one feedback record. Returns true on accept, false otherwise.
 *  Failures are silent — feedback is fire-and-forget, never blocking. */
export type FeedbackVote = "up" | "down" | "none";
export type FeedbackReason =
  | "too_vague"
  | "too_technical"
  | "incorrect"
  | "not_relevant"
  | "outdated"
  | "translation";

/** One click on the "Was this helpful?" widget.
 *
 *  A vote says what it replaces (`previous`), so the server can keep exact
 *  counts when a reader switches or takes a vote back, without any reader
 *  identifier. A reason is sent separately, after a 👎, and is optional. */
export type FeedbackSubmission =
  | { kind: "vote"; id: string; locale: "en" | "ua"; vote: FeedbackVote; previous: FeedbackVote }
  | { kind: "reason"; id: string; locale: "en" | "ua"; reason: FeedbackReason };

export async function submitFeedback(body: FeedbackSubmission): Promise<boolean> {
  try {
    const res = await fetch(`${API_BASE}/feedback`, {
      method: "POST",
      headers: { "Content-Type": "application/json", Accept: "application/json" },
      body: JSON.stringify(body),
      // The reader may navigate away the moment they click; let the request
      // finish anyway.
      keepalive: true,
    });
    return res.ok;
  } catch {
    return false;
  }
}
