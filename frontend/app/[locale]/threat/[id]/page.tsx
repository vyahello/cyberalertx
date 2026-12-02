import { editionIllustration } from "@/lib/illustration";
import { notFound } from "next/navigation";
import type { Metadata } from "next";
import { ThreatDetail } from "@/components/threat/ThreatDetail";
import { RelatedThreats } from "@/components/threat/RelatedThreats";
import { BreadcrumbJsonLd, ThreatJsonLd } from "@/components/seo/JsonLd";
import { fetchPosts } from "@/lib/api";
import { FINGERPRINT_RE, articleView, getArticle } from "@/lib/article";
import { rememberMissingEdition } from "@/lib/missingEditions";
import { strings } from "@/lib/i18n";
import { absoluteUrl, postUrl } from "@/lib/site";
import { topicForCategory } from "@/lib/topics";
import { isLocale, postsAvailableIn } from "@/lib/types";
import { VARIANTS } from "@/lib/media/card";
import { cardPath, cardSpec, specHash } from "@/lib/media/spec";

/** Search snippets cut around 155–160 characters; cut at a word instead. */
function clampDescription(text: string, max = 158): string {
  const t = text.replace(/\s+/g, " ").trim();
  if (t.length <= max) return t;
  const cut = t.slice(0, max);
  return cut.slice(0, cut.lastIndexOf(" ")).replace(/[,;:—–-]$/, "") + "…";
}

/**
 * Detail pages are cached and revalidated, not re-rendered per request.
 *
 * `revalidate` alone did nothing here. A dynamic segment without
 * `generateStaticParams` opts out of the static/ISR path entirely, so
 * `next build` reported this route as fully dynamic with no revalidate
 * window and every visit paid for three API round-trips. Exporting an
 * empty param list is the documented way to say "prerender none of these
 * at build time, but still cache them on first request" — the pages are
 * generated on demand and then served from cache.
 *
 * 300s rather than 60s: a threat brief is written once and not revised,
 * so the only thing a shorter window buys is load.
 */
export const revalidate = 300;

export function generateStaticParams(): { locale: string; id: string }[] {
  return [];
}

/** Head of an article 404: noindex, and an empty `alternates` so nothing
 *  (canonical, hreflang) is inherited from a parent. */
function NOT_FOUND_METADATA(locale: string): Metadata {
  return {
    title: `${strings(locale === "ua" ? "ua" : "en").detail_not_found_title} — CyberAlertX`,
    robots: { index: false, follow: true },
    alternates: {},
  };
}

/**
 * Per-page metadata. Pulls the localized title + summary so social
 * previews and browser tabs read correctly in either language.
 */
export async function generateMetadata({
  params,
}: {
  params: Promise<{ locale: string; id: string }>;
}): Promise<Metadata> {
  const { locale, id } = await params;
  if (!isLocale(locale)) return {};
  if (!FINGERPRINT_RE.test(id)) return NOT_FOUND_METADATA(locale);
  // The same snapshot the page body and the switcher use (lib/article.ts):
  // one read per render, so head and body always describe one version.
  // Strict: only a genuine 404 is "not found"; an API failure throws.
  const view = articleView(await getArticle(id), locale, id);
  // Unknown id, or no edition in this language: the page answers 404
  // (notFound() below) with noindex and no canonical. Never a canonical to
  // the home page or to the other edition: it is not the same page.
  if (view.kind === "missing") return NOT_FOUND_METADATA(locale);
  const { post, content: c } = view;
  // Per-article, per-locale social card. Without an explicit openGraph here,
  // a shared link would inherit the layout's generic site card (the brand
  // tagline) instead of the article — and in the wrong language. We set the
  // article's own title/summary plus the locale-matched brand image so a
  // shared UA link unfurls in Ukrainian with the actual story.
  // The story's own branded card (localized, versioned by its content hash
  // so a changed headline or a new illustration refreshes social caches).
  // Falls back to the static brand image if the edition has no text.
  const spec = cardSpec(post, locale);
  const art = editionIllustration(post, locale)?.asset_id;
  const ogImage = spec
    ? cardPath(locale, id, "og", "png", specHash(spec) + (art ? `-${art.slice(0, 8)}` : ""))
    : locale === "ua" ? "/brand/og-image-ua.png" : "/brand/og-image.png";
  const ogAlt = spec
    ? `${spec.categoryLabel ? `${spec.categoryLabel}: ` : ""}${spec.title}`
    : "CyberAlertX";
  const ogLocale = locale === "ua" ? "uk_UA" : "en_US";

  // Language alternates for THIS story: only editions that exist and are
  // indexable, and none on a page that is not (articleView). A UA-sourced
  // story has no English version, and the rule-based template a live story
  // shows before its AI render is noindex (O88), so neither is advertised.
  // The page stays readable and keeps its own canonical; once the AI render
  // exists it becomes indexable on the next render, with no manual step.
  return {
    title: `${c.title} — CyberAlertX`,
    description: clampDescription(c.plain_summary?.trim() || c.short_summary),
    alternates: {
      canonical: view.canonical,
      ...(Object.keys(view.languages).length > 1 ? { languages: view.languages } : {}),
    },
    ...(view.indexable ? {} : { robots: { index: false, follow: true } }),
    other: { "cax-article-revision": view.revision },
    openGraph: {
      title: c.title,
      description: clampDescription(c.short_summary),
      type: "article",
      publishedTime: post.published_at,
      siteName: "CyberAlertX",
      locale: ogLocale,
      url: `/${locale}/threat/${id}`,
      images: [
        { url: ogImage, width: VARIANTS.og.width, height: VARIANTS.og.height, type: "image/png", alt: ogAlt },
      ],
    },
    twitter: {
      card: "summary_large_image",
      title: c.title,
      description: clampDescription(c.short_summary),
      images: [ogImage],
    },
  };
}

export default async function ThreatDetailPage({
  params,
}: {
  params: Promise<{ locale: string; id: string }>;
}) {
  const { locale, id } = await params;
  if (!isLocale(locale)) notFound();
  // Reject malformed ids before touching the backend.
  if (!FINGERPRINT_RE.test(id)) notFound();

  // Parallel fetches: the single post + a small pool for related-threats.
  //
  // Two non-obvious choices in this fetch:
  //   * `limit = 20`, not 50. RelatedThreats picks 4 items from the pool;
  //     20 is plenty of candidates while shrinking the per-render cost
  //     by 60%.
  //   * `cachedOnly: true`. The pool is a *suggestion surface*, not
  //     content the user is asking for. We never want browsing a detail
  //     page to spend AI tokens speculatively-rendering items the user
  //     might not even read. If an item isn't already AI-cached it's
  //     simply skipped from the pool; related-threats will still find
  //     4 good matches because category-only overlap is plentiful.
  //   * The post is strict: a genuine 404 renders "not found", but a
  //     timeout, network error or server error throws, so it is never
  //     cached as a false "not found" (a revalidation keeps the last good
  //     page; a page never rendered answers 500 and retries next time).
  //   * The pool stays graceful: without it the article still renders,
  //     just without related stories.
  //   * The post comes from getArticle, the one read this render shares
  //     with generateMetadata and the switcher (lib/article.ts, O89).
  const [article, pool] = await Promise.all([
    getArticle(id),
    fetchPosts(locale, 40, { cachedOnly: true }),
  ]);

  // A real 404 (status code and noindex), not a 200 page that says "not
  // found": an unknown or removed id, or a story with no edition in this
  // language (a Ukrainian-sourced story has no English page). The 404 UI is
  // ./not-found.tsx, which links to the edition that does exist.
  //
  // This only works because no loading.tsx sits above this page: a loading
  // boundary streams a 200 shell before the page runs, and notFound() would
  // then render the same UI with status 200 (a soft 404).
  const view = articleView(article, locale, id);
  if (view.kind === "missing") {
    // The cached 404 is invalidated a moment later, so it is never served
    // stale: Next would regenerate a stale 404 into an article with a
    // not-found head once the edition exists (lib/missingEditions.ts, O89).
    rememberMissingEdition(`/${locale}/threat/${id}`);
    notFound();
  }
  const { post, content: c } = view;

  const s = strings(locale);
  const topic = topicForCategory(post.category);
  const crumbs = [
    { name: s.edition_title, url: absoluteUrl(`/${locale}`) },
    ...(topic ? [{ name: s.topic[topic].name, url: absoluteUrl(`/${locale}/topic/${topic}`) }] : []),
    ...(c ? [{ name: c.title, url: postUrl(locale, id) }] : []),
  ];

  return (
    <main data-article-revision={view.revision} data-indexable={view.indexable ? "true" : "false"}>
      <ThreatJsonLd post={post} lang={locale} />
      <BreadcrumbJsonLd items={crumbs} />
      <ThreatDetail post={post} lang={locale} />
      <RelatedThreats pool={postsAvailableIn(pool, locale)} current={post} lang={locale} />
    </main>
  );
}
