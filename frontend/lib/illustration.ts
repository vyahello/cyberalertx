import type { Illustration, Locale, LocalizedThreatPost } from "@/lib/types";

/**
 * The illustration one edition shows. Each edition has its own image when its
 * artwork sets words (the UA image carries Ukrainian labels; same story, same
 * composition). `media.illustrations[lang]` decides; `null` there means the
 * edition has no image yet, and the page shows the neutral fallback rather
 * than another edition's words. An older payload without `illustrations`
 * has one shared image.
 */
export function editionIllustration(
  post: Pick<LocalizedThreatPost, "media">,
  lang: Locale,
): Illustration | undefined {
  const per = post.media?.illustrations;
  if (per && lang in per) return per[lang] ?? undefined;
  return post.media?.illustration;
}
