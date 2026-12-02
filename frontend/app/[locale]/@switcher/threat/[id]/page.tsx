import { LanguageSwitcher } from "@/components/layout/LanguageSwitcher";
import { fetchPost } from "@/lib/api";
import { SUPPORTED_LOCALES, isLocale, type Locale } from "@/lib/types";

export const revalidate = 300;

export function generateStaticParams(): { locale: string; id: string }[] {
  return [];
}

/**
 * Article switcher: links only to editions the story exists in. A UA-only
 * story shows "EN" as unavailable (not a link) on its Ukrainian page, so
 * neither readers nor crawlers are sent to a 404.
 *
 * Graceful fetch on purpose: the article page itself fetches strictly and
 * owns the error and 404 handling, so a failed lookup here must not break
 * the header. Unknown or unreadable: only the current edition is offered.
 */
export default async function ArticleSwitcher({
  params,
}: {
  params: Promise<{ locale: string; id: string }>;
}) {
  const { locale, id } = await params;
  if (!isLocale(locale)) return null;
  const post = /^[0-9a-f]{16}$/.test(id) ? await fetchPost(id, { revalidate }) : null;
  const available: Locale[] = post
    ? SUPPORTED_LOCALES.filter((l) => (post.available_locales ?? []).includes(l))
    : [locale];
  return <LanguageSwitcher lang={locale} available={available} forPath={`/${locale}/threat/${id}`} />;
}
