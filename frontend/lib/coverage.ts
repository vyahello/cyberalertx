import type { Locale, LocalizedThreatPost, StoryCoverage } from "@/lib/types";

/**
 * "Also covered by" for one edition.
 *
 * A headline is shown only in the edition's own language (26 Nov 2026: the
 * English 1Password page listed dev.ua with its Ukrainian headline, and the
 * Ukrainian page listed The Hacker News with its English one). The product's
 * language rule decides the rest:
 *   - English edition: English-language coverage only; Ukrainian articles are
 *     not listed (the English edition carries no Ukrainian content).
 *   - Ukrainian edition: Ukrainian coverage with its headline; English coverage
 *     as the outlet's name and a language note, without the English headline
 *     (the Ukrainian edition carries English-sourced stories, so the link is
 *     useful, but not foreign text).
 * Without the API's `language`, the headline's script decides.
 */
export interface CoverageRow {
  source: string;
  url: string;
  /** "" when the headline is in another language and is not shown. */
  title: string;
  /** The article's language when it differs from the edition's. */
  otherLanguage: Locale | null;
}

const CYRILLIC = /[Ѐ-ӿ]/;

export function coverageLanguage(c: StoryCoverage): Locale {
  if (c.language === "ua" || c.language === "en") return c.language;
  return CYRILLIC.test(c.title ?? "") ? "ua" : "en";
}

export function coverageFor(post: LocalizedThreatPost, lang: Locale): CoverageRow[] {
  const rows: CoverageRow[] = [];
  for (const c of post.story_coverage ?? []) {
    if (!c.url || c.url === post.source_url || c.source === post.source) continue;
    const language = coverageLanguage(c);
    if (language === lang) {
      rows.push({ source: c.source, url: c.url, title: c.title ?? "", otherLanguage: null });
    } else if (lang === "ua") {
      rows.push({ source: c.source, url: c.url, title: "", otherLanguage: language });
    }
  }
  return rows;
}
