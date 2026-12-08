import { LanguageSwitcher } from "@/components/layout/LanguageSwitcher";
import { SwitcherSlot } from "@/components/layout/SwitcherSlot";
import { isLocale } from "@/lib/types";

/**
 * The header's language switcher, as a parallel route (`@switcher`).
 *
 * Every page except an article gets the plain switcher: both editions of a
 * home or topic page always exist. The article version
 * (`threat/[id]/page.tsx`) knows which editions the story has, so the
 * server-rendered HTML never links to a translation that would answer 404.
 */
export default async function SwitcherDefault({ params }: { params: Promise<{ locale: string }> }) {
  const { locale } = await params;
  return isLocale(locale) ? (
    <SwitcherSlot>
      <LanguageSwitcher lang={locale} />
    </SwitcherSlot>
  ) : null;
}
