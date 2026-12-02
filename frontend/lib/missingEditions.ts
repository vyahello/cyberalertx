/**
 * Cached 404s for article editions are invalidated right after they are
 * written, so a missing edition is never served stale (O89).
 *
 * Why: Next 15 (15.5.x, unchanged in 15.5.29) serves a stale ISR entry and
 * regenerates it in the background with the same response object, after
 * setting that response's status from the stale entry. When the stale entry
 * is a 404 and the edition now exists (a UA render arrived), the background
 * render sees status 404 and builds the head as a not-found head: the
 * layout's title, a bare `noindex`, no canonical, no hreflang. That head is
 * cached over the real article until the next regeneration
 * (app-render.js: `getRSCPayload(..., res.statusCode === 404)`; NonIndex).
 *
 * A page revalidated by tag or path is a cache miss on its next request, and
 * a miss renders blocking with a fresh response, so its head is right. The
 * page cannot revalidate itself (an ISR render, `after()` included, refuses
 * `revalidatePath`), so it records the path here and a timer asks the
 * internal route handler (app/internal/missing-editions) to revalidate it a
 * moment later, once the 404 is in the cache. A missing edition then costs
 * one render per request, which is cheap, and the moment it becomes
 * available is always a blocking render.
 *
 * State is per process (one `next start`). A release starts with an empty
 * ISR cache, so nothing is lost across deploys.
 */

import { request } from "node:http";

const KEY = Symbol.for("cyberalertx.missingEditions");
const MAX_PENDING = 5000;
export const FLUSH_DELAY_MS = 1500;
export const ARTICLE_PATH_RE = /^\/(en|ua)\/threat\/[0-9a-f]{16}$/;

type Flush = () => Promise<void>;
type State = { paths: Set<string>; timer: ReturnType<typeof setTimeout> | null };

function state(): State {
  const g = globalThis as unknown as Record<symbol, State | undefined>;
  let s = g[KEY];
  if (!s) {
    s = { paths: new Set(), timer: null };
    g[KEY] = s;
  }
  return s;
}

// Plain node:http, not fetch: the timer still runs in the render's async
// context, where Next's patched fetch would count this request as dynamic
// usage of the page and refuse it.
function flushOverLoopback(): Promise<void> {
  const port = Number(process.env.PORT || "3000");
  return new Promise((resolve, reject) => {
    const req = request(
      { host: "127.0.0.1", port, method: "POST", path: "/internal/missing-editions", timeout: 5000 },
      (res) => {
        res.resume();
        res.on("end", () => (res.statusCode === 200 ? resolve() : reject(new Error(`HTTP ${res.statusCode}`))));
      },
    );
    req.on("timeout", () => req.destroy(new Error("timeout")));
    req.on("error", reject);
    req.end();
  });
}

/** Note that `path` was just rendered as a 404 and schedule its invalidation. */
export function rememberMissingEdition(path: string, flush: Flush = flushOverLoopback): void {
  if (!ARTICLE_PATH_RE.test(path)) return;
  const s = state();
  if (s.paths.size < MAX_PENDING) s.paths.add(path);
  if (s.timer) return;
  s.timer = setTimeout(() => {
    s.timer = null;
    flush().catch((err: unknown) => {
      console.error(`[missing-editions] invalidation request failed: ${err instanceof Error ? err.message : String(err)}`);
    });
  }, FLUSH_DELAY_MS);
  s.timer.unref?.();
}

/** The recorded paths, emptied. Used by the internal route handler. */
export function takeMissingEditions(): string[] {
  const s = state();
  const out = [...s.paths].filter((p) => ARTICLE_PATH_RE.test(p));
  s.paths.clear();
  return out;
}
