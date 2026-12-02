/**
 * One article snapshot per page render (OPEN_ISSUES O89).
 *
 * An article page used to read `/posts/{id}` three separate times:
 *  - in generateMetadata (title, canonical, hreflang, robots);
 *  - in the page (headline, body);
 *  - in the @switcher slot (which editions exist).
 *
 * Each read goes through Next's data cache, which serves a stale entry once
 * and refreshes it in the background. During an ISR regeneration the reads
 * could therefore see two versions of the story. On 2 Dec 2026 the UA
 * edition of 03939c1340568b5b appeared between them, and the page came out
 * with the not-found head (noindex, no canonical) over the full article.
 *
 * Now every part of the page takes the same snapshot:
 *  - `getArticle` is wrapped in React's `cache`, so there is one read per
 *    render, shared by the metadata, the page and the switcher;
 *  - `articleView` derives everything from that one object;
 *  - the API's `revision` (a hash of the answer) is written into both the
 *    head and the body, so a mismatch would be visible, and checkable.
 *
 * Caching is unchanged: the page keeps its ISR window and the fetch its
 * data-cache window. They now feed one read instead of three.
 */
import { cache } from "react";
import { fetchPostStrict } from "./api";
import { postUrl } from "./site";
import { SUPPORTED_LOCALES, type Locale, type LocalizedContent, type LocalizedThreatPost } from "./types";

/** Fingerprints are 16 hex chars (see `NewsItem.fingerprint`). */
export const FINGERPRINT_RE = /^[0-9a-f]{16}$/;

/**
 * The story as the API answers it, read once per page render.
 * Strict: a genuine 404 is null, any API failure throws (never cached as
 * "not found"). Malformed ids never reach the API.
 */
export const getArticle = cache(async (id: string): Promise<LocalizedThreatPost | null> => {
  if (!FINGERPRINT_RE.test(id)) return null;
  return fetchPostStrict(id);
});

export type ArticleView =
  | { kind: "missing"; available: Locale[] }
  | {
      kind: "article";
      post: LocalizedThreatPost;
      content: LocalizedContent;
      /** Editions this snapshot has text for (the switcher links only these). */
      available: Locale[];
      /** Reviewed AI edition: indexable and in the sitemap. False for the
       *  rule-based template a live story shows until its AI render exists. */
      indexable: boolean;
      canonical: string;
      /** hreflang map: only indexable editions, only on an indexable page, and
       *  only when there are two of them. Empty otherwise. */
      languages: Record<string, string>;
      revision: string;
    };

const HREFLANG: Record<Locale, string> = { en: "en-US", ua: "uk" };

function editionIndexable(post: LocalizedThreatPost, locale: Locale): boolean {
  // An API without per-edition status (older release) keeps today's behaviour.
  return post.editions?.[locale]?.indexable ?? true;
}

/** Everything the page shows, derived from one snapshot. */
export function articleView(post: LocalizedThreatPost | null, locale: Locale, id: string): ArticleView {
  if (!post) return { kind: "missing", available: [] };
  const available = SUPPORTED_LOCALES.filter((l) => Boolean(post.translations?.[l]));
  const content = post.translations?.[locale];
  if (!content) return { kind: "missing", available };
  const indexable = editionIndexable(post, locale);
  const languages: Record<string, string> = {};
  if (indexable) {
    const listed = available.filter((l) => editionIndexable(post, l));
    if (listed.length > 1) for (const l of listed) languages[HREFLANG[l]] = postUrl(l, id);
  }
  return {
    kind: "article",
    post,
    content,
    available,
    indexable,
    canonical: postUrl(locale, id),
    languages,
    revision: post.revision ?? "",
  };
}
