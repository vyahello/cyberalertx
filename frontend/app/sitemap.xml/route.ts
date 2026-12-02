import { API_BASE } from "@/lib/api";
import { loadSitemap, sitemapResponse } from "@/lib/sitemapProxy";

/**
 * /sitemap.xml — every indexable page: both edition homes, the topic
 * sections, and every published article edition in the archive.
 *
 * The document is built, validated and stored by the API
 * (`cyberalertx/seo/sitemap.py`): complete inventory, URL count equal to the
 * inventory, unique URLs, well-formed XML, no sudden drop. It is replaced only
 * by a newer copy that passed those checks, so the API always has either the
 * last known good sitemap or none.
 *
 * This route passes that document on only if it arrived whole: the transfer
 * finished, and the length, closing tag, URL count and SHA-256 all match what
 * the API declared (lib/sitemapProxy.ts). Any failure (timeout, unreachable
 * API, reset or truncated transfer, an error page, the API's own "no sitemap
 * yet") answers 503 with Retry-After: 300 and no-store, and logs the reason.
 * It never serves, caches or stores a partial or empty sitemap.
 */
export const dynamic = "force-dynamic";

export async function GET(): Promise<Response> {
  const result = await loadSitemap(API_BASE);
  if (!result.ok) {
    console.warn(`[sitemap] 503 ${result.reason}: ${result.detail}`);
  }
  return sitemapResponse(result);
}
