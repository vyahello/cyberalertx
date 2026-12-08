import { LanguageSwitcher } from "@/components/layout/LanguageSwitcher";
import { SwitcherSlot } from "@/components/layout/SwitcherSlot";
import { articleView, getArticle } from "@/lib/article";
import { isLocale, type Locale } from "@/lib/types";

export const revalidate = 300;

export function generateStaticParams(): { locale: string; id: string }[] {
  return [];
}

/**
 * Article switcher: links only to editions the story exists in. A UA-only
 * story shows "EN" as unavailable (not a link) on its Ukrainian page, so
 * neither readers nor crawlers are sent to a 404.
 *
 * It reads the same snapshot as the article's head and body (getArticle is
 * one read per render, lib/article.ts), so the switch can never offer an
 * edition the page itself does not know about, or the reverse (O89).
 *
 * Graceful on purpose: the article page owns error and 404 handling, so a
 * failed lookup here must not break the header. Unknown or unreadable: only
 * the current edition is offered.
 */
export default async function ArticleSwitcher({
  params,
}: {
  params: Promise<{ locale: string; id: string }>;
}) {
  const { locale, id } = await params;
  if (!isLocale(locale)) return null;
  let available: Locale[] = [locale];
  try {
    const view = articleView(await getArticle(id), locale, id);
    // A missing edition still lists the editions the story has (the 404
    // page links to them); an unknown id keeps the current edition only.
    if (view.available.length) available = view.available;
  } catch {
    // The page itself reports the failure.
  }
  return (
    <SwitcherSlot>
      <LanguageSwitcher lang={locale} available={available} forPath={`/${locale}/threat/${id}`} />
    </SwitcherSlot>
  );
}
