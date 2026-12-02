"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { cn } from "@/lib/cn";
import { strings } from "@/lib/i18n";
import { HTML_LANG, SUPPORTED_LOCALES, type Locale } from "@/lib/types";

const LABELS: Record<Locale, string> = { en: "EN", ua: "UA" };
const NAMES: Record<Locale, string> = { en: "English", ua: "Українська" };

/**
 * Switches edition while keeping the reader on the same page (same story,
 * same topic). A two-segment control: both editions always visible, the
 * current one filled and marked `aria-current`.
 *
 * `available` + `forPath` (article pages, from the `@switcher` route): an
 * edition the story does not exist in is shown but is not a link, so the page
 * never links to a 404. Applied only while the reader is still on `forPath`;
 * after a client-side navigation elsewhere the plain switcher behaviour
 * returns even if the slot has not re-rendered yet.
 */
export function LanguageSwitcher({
  lang,
  className,
  available,
  forPath,
}: {
  lang: Locale;
  className?: string;
  available?: readonly Locale[];
  forPath?: string;
}) {
  const pathname = usePathname() || "/";
  const s = strings(lang);
  const restrict = !!available && !!forPath && pathname.replace(/\/$/, "") === forPath;

  function pathIn(target: Locale): string {
    const parts = pathname.split("/");
    if (parts[1] && (SUPPORTED_LOCALES as readonly string[]).includes(parts[1])) {
      parts[1] = target;
      return parts.join("/") || `/${target}`;
    }
    return `/${target}`;
  }

  return (
    <div role="group" aria-label={s.language_label} className={cn("flex items-center", className)}>
      {SUPPORTED_LOCALES.map((l) => {
        const active = l === lang;
        if (!active && restrict && !available?.includes(l)) {
          return (
            <span
              key={l}
              aria-disabled="true"
              title={s.language_unavailable[l]}
              data-unavailable={l}
              className="inline-flex h-11 min-w-[2.75rem] cursor-not-allowed items-center justify-center font-sans text-[0.8125rem] font-semibold text-ink-faint"
            >
              <span className="inline-flex h-7 min-w-[2.25rem] items-center justify-center rounded-full px-2 tracking-[0.04em]">
                {LABELS[l]}
              </span>
              <span className="sr-only"> — {s.language_unavailable[l]}</span>
            </span>
          );
        }
        return (
          <Link
            key={l}
            href={pathIn(l)}
            hrefLang={HTML_LANG[l]}
            title={NAMES[l]}
            prefetch={false}
            aria-current={active ? "page" : undefined}
            className={cn(
              "group inline-flex h-11 min-w-[2.75rem] items-center justify-center font-sans text-[0.8125rem] font-semibold",
              active ? "text-ground" : "text-ink-muted hover:text-ink",
            )}
          >
            <span
              className={cn(
                "inline-flex h-7 min-w-[2.25rem] items-center justify-center rounded-full px-2 tracking-[0.04em] transition-colors duration-150",
                active ? "bg-ink" : "group-hover:bg-ground-high",
              )}
            >
              {LABELS[l]}
            </span>
          </Link>
        );
      })}
    </div>
  );
}
