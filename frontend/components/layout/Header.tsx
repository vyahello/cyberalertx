import Link from "next/link";
import { strings } from "@/lib/i18n";
import type { Locale } from "@/lib/types";
import { FollowLinks } from "./FollowLinks";
import { LanguageSwitcher } from "./LanguageSwitcher";
import { MobileMenu } from "./MobileMenu";
import { SiteNav } from "./SiteNav";
import { Wordmark } from "./Wordmark";

/**
 * One bar, three zones: the wordmark; the sections (Latest and the four
 * topics); then Follow (Telegram, Threads, RSS for this edition) and the
 * language switch. Sticky, near-opaque, with a hairline underneath. No
 * backdrop-filter: it would make the header the containing block of the
 * mobile menu's fixed sheet and clip it to the bar's height.
 *
 * Below `lg`: wordmark left; language, then the menu button at the far
 * right. The sections and Follow move into the menu. Every control is a
 * 44 px target; the row fits at 320 px.
 */
export function Header({ lang, switcher }: { lang: Locale; switcher?: React.ReactNode }) {
  const s = strings(lang);
  return (
    <header
      className="sticky top-0 z-30 border-b border-line bg-ground/[0.97] pt-[env(safe-area-inset-top)]"
    >
      <div className="page flex h-16 items-center gap-3">
        <Link
          href={`/${lang}`}
          prefetch={false}
          aria-label={`${s.brand} — ${s.nav_latest}`}
          data-testid="header-logo"
          className="inline-flex h-11 min-w-0 shrink items-center text-ink text-[1.125rem] min-[360px]:text-[1.25rem] lg:text-[1.3125rem] hover:text-ink"
        >
          <Wordmark />
        </Link>

        <nav aria-label={s.nav_label} className="hidden lg:ml-4 lg:flex xl:ml-8 min-w-0 self-stretch">
          <SiteNav lang={lang} variant="bar" className="flex h-full items-stretch" />
        </nav>

        <div data-testid="header-controls" className="ml-auto flex shrink-0 items-center gap-1 lg:gap-2">
          <div role="group" aria-label={s.footer_follow} data-testid="header-follow" className="hidden lg:block">
            <FollowLinks lang={lang} variant="icons" className="flex items-center gap-0.5" />
          </div>
          <span aria-hidden className="mx-1 hidden h-6 w-px bg-line lg:block" />
          {/* From the layout's `@switcher` slot: on an article it knows which
              editions exist. Falls back to the plain switcher. */}
          {/* Alone in a box-less wrapper so the slot has no sibling: see SwitcherSlot. */}
          <div className="contents">{switcher ?? <LanguageSwitcher lang={lang} />}</div>
          <MobileMenu lang={lang} />
        </div>
      </div>
    </header>
  );
}
