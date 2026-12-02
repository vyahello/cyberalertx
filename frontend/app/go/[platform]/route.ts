import type { NextRequest } from "next/server";
import { API_BASE } from "@/lib/api";
import {
  FOLLOW_PLACEMENTS,
  GO_PLATFORMS,
  followUrl,
  type FollowPlacement,
  type GoPlatform,
} from "@/lib/site";
import { isLocale, type Locale } from "@/lib/types";

/**
 * /go/<platform>?ed=<en|ua>&from=<placement>[&story=<id>]
 *
 * First-party follow redirect: counts the click, then sends the reader to the
 * edition's Telegram channel or Threads profile.
 *
 *   * Allowlist only. The platform must be telegram or threads, and the
 *     destination is always the configured account for that edition
 *     (`followUrl` in lib/site.ts). Nothing in the request can choose where
 *     the redirect goes, so this can never be used as an open redirect.
 *   * Aggregate counting. The click is reported to the API's loopback-only
 *     `/internal/follow-click`, which adds 1 to an hourly counter for
 *     (platform, edition, placement[, story]). The request's method, user
 *     agent and Sec-Fetch headers are forwarded only to classify the click
 *     (crawler, prefetch, likely human); they are not stored, and no IP
 *     address, cookie or identifier is sent or kept (cyberalertx/metrics/follow.py).
 *   * HEAD requests are answered but never counted.
 *   * `Cache-Control: no-store` and a 302 (not 301), so browsers and the CDN
 *     do not cache the hop and every click reaches the counter.
 */
export const dynamic = "force-dynamic";

const STORY_RE = /^[0-9a-f]{16}$/;
const RECORD_TIMEOUT_MS = 800;
/** Headers that tell a click from a crawler or a prefetch. Not stored. */
const CLASSIFY_HEADERS = [
  "user-agent",
  "sec-fetch-user",
  "sec-fetch-mode",
  "sec-fetch-dest",
  "purpose",
  "sec-purpose",
  "x-purpose",
  "x-moz",
  "next-router-prefetch",
] as const;

interface Target {
  platform: GoPlatform;
  edition: Locale;
  placement: FollowPlacement;
  story: string;
  destination: string;
  /** False when `ed` or `from` was missing or unknown: the reader is still
   *  redirected (to the English account by default), but the click is not
   *  counted under a placement it did not come from. */
  countable: boolean;
}

function resolve(platform: string, params: URLSearchParams): Target | null {
  if (!(GO_PLATFORMS as readonly string[]).includes(platform)) return null;
  const ed = params.get("ed") ?? "";
  const edition: Locale = isLocale(ed) ? ed : "en";
  const from = params.get("from") ?? "";
  const known = (FOLLOW_PLACEMENTS as readonly string[]).includes(from);
  const placement: FollowPlacement = known ? (from as FollowPlacement) : "footer";
  const story = params.get("story") ?? "";
  return {
    platform: platform as GoPlatform,
    edition,
    placement,
    story: STORY_RE.test(story) ? story : "",
    destination: followUrl(platform as GoPlatform, edition),
    countable: isLocale(ed) && known,
  };
}

function redirect(to: string): Response {
  return new Response(null, {
    status: 302,
    headers: {
      Location: to,
      "Cache-Control": "no-store",
      "X-Robots-Tag": "noindex, nofollow",
      "Referrer-Policy": "no-referrer",
    },
  });
}

function notFound(): Response {
  return new Response("Not found\n", {
    status: 404,
    headers: { "Content-Type": "text/plain; charset=utf-8", "Cache-Control": "no-store" },
  });
}

async function record(t: Target, req: NextRequest): Promise<void> {
  const headers: Record<string, string> = {};
  for (const name of CLASSIFY_HEADERS) {
    const v = req.headers.get(name);
    if (v) headers[name] = v.slice(0, 512);
  }
  try {
    await fetch(`${API_BASE}/internal/follow-click`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        platform: t.platform,
        edition: t.edition,
        placement: t.placement,
        story: t.story || undefined,
        method: req.method,
        headers,
      }),
      cache: "no-store",
      signal: AbortSignal.timeout(RECORD_TIMEOUT_MS),
    });
  } catch {
    // A lost count must never cost the reader the redirect.
  }
}

export async function GET(
  req: NextRequest,
  { params }: { params: Promise<{ platform: string }> },
): Promise<Response> {
  const { platform } = await params;
  const t = resolve(platform, req.nextUrl.searchParams);
  if (!t) return notFound();
  if (t.countable) await record(t, req);
  return redirect(t.destination);
}

export async function HEAD(
  req: NextRequest,
  { params }: { params: Promise<{ platform: string }> },
): Promise<Response> {
  const { platform } = await params;
  const t = resolve(platform, req.nextUrl.searchParams);
  return t ? redirect(t.destination) : notFound();
}
