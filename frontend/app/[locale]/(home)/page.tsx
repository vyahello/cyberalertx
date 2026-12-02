import type { Metadata } from "next";
import { notFound } from "next/navigation";
import { FeedSection } from "@/components/feed/FeedSection";
import { FollowBand } from "@/components/home/FollowBand";
import { LeadStory } from "@/components/home/LeadStory";
import { MethodSection } from "@/components/home/MethodSection";
import { TopicGrid } from "@/components/home/TopicGrid";
import { FeedJsonLd } from "@/components/seo/JsonLd";
import { fetchPostsStrict } from "@/lib/api";
import { slimForFeed } from "@/lib/feed";
import { strings } from "@/lib/i18n";
import { SITE_URL, localeAlternates } from "@/lib/site";
import { countOverview } from "@/lib/overview";
import { pickFrontPage } from "@/lib/significance";
import { SUPPORTED_LOCALES, isLocale, postsAvailableIn } from "@/lib/types";

/** ISR. Literal required by Next.js' static analyser. */
export const revalidate = 60;

/** Canonical + hreflang for the edition home (moved here from the layout so
 *  pages that do not set their own, such as 404s, inherit no canonical). */
export async function generateMetadata({
  params,
}: {
  params: Promise<{ locale: string }>;
}): Promise<Metadata> {
  const { locale } = await params;
  if (!isLocale(locale)) return {};
  return {
    alternates: {
      canonical: `${SITE_URL}/${locale}`,
      ...localeAlternates(),
      types: {
        "application/rss+xml": [
          { url: `${SITE_URL}/${locale}/feed.xml`, title: `CyberAlertX (${locale.toUpperCase()})` },
        ],
      },
    },
  };
}

export function generateStaticParams() {
  return SUPPORTED_LOCALES.map((locale) => ({ locale }));
}

/** Posts shipped to the browser in the filterable feed: about a week. */
const FEED_SIZE = 40;
/** Pool read on the server for the 7-day overview counts (never shipped). */
const OVERVIEW_POOL = 120;

export default async function LocaleHomePage({
  params,
}: {
  params: Promise<{ locale: string }>;
}) {
  const { locale } = await params;
  if (!isLocale(locale)) notFound();

  // Only AI-rendered items (cachedOnly) so the rule-based fallback never
  // reaches the public feed; newest first from the API. Strict: an API
  // failure throws, so a revalidation keeps the last good edition instead
  // of caching an empty one; a genuinely empty list renders the empty state.
  const pool = postsAvailableIn(
    await fetchPostsStrict(locale, OVERVIEW_POOL, { cachedOnly: true }),
    locale,
  );
  const posts = pool.slice(0, FEED_SIZE);
  const now = Date.now();
  const { lead, priority } = pickFrontPage(posts, now);
  const overview = countOverview(pool, now);
  const s = strings(locale);

  return (
    <main>
      <FeedJsonLd posts={posts} lang={locale} />
      <LeadStory
        lead={lead}
        priority={priority}
        overview={overview}
        total={posts.length}
        sources={new Set(posts.map((p) => p.source)).size}
        lang={locale}
        now={now}
      />
      <TopicGrid counts={overview} lang={locale} />
      <FeedSection posts={slimForFeed(posts, locale)} lang={locale} heading={s.section_feed} className="mt-section" />
      <FollowBand lang={locale} />
      <MethodSection posts={posts} lang={locale} />
    </main>
  );
}
