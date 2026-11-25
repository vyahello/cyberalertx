"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { Radio } from "lucide-react";
import { TOPIC_ICON } from "@/components/marks/CategoryKicker";
import { cn } from "@/lib/cn";
import { strings } from "@/lib/i18n";
import { TOPIC_TEXT } from "@/lib/presentation";
import { TOPIC_SLUGS } from "@/lib/topics";
import type { Locale } from "@/lib/types";

/**
 * Section links: Latest, then the four topics. Marks the current section
 * for sighted and AT users (`aria-current="page"`).
 *
 * `bar`  — the desktop header: short labels, a cyan rule under the current
 *          section along the header's bottom edge.
 * `menu` — the mobile menu: full section names with their topic icons,
 *          52px rows.
 */
export function SiteNav({
  lang,
  className,
  variant = "bar",
}: {
  lang: Locale;
  className?: string;
  variant?: "bar" | "menu";
}) {
  const s = strings(lang);
  const pathname = usePathname() || "";
  const items = [
    { key: "latest", href: `/${lang}`, label: s.nav_latest, current: pathname === `/${lang}`, topic: null },
    ...TOPIC_SLUGS.map((slug) => ({
      key: slug,
      href: `/${lang}/topic/${slug}`,
      label: variant === "bar" ? s.topic[slug].nav : s.topic[slug].name,
      current: pathname.startsWith(`/${lang}/topic/${slug}`),
      topic: slug,
    })),
  ];
  return (
    <ul className={className}>
      {items.map((item) => {
        const Icon = item.topic ? TOPIC_ICON[item.topic] : Radio;
        return (
          <li key={item.href} className={variant === "bar" ? "flex" : undefined}>
            <Link
              href={item.href}
              prefetch={false}
              aria-current={item.current ? "page" : undefined}
              className={cn(
                "font-sans font-semibold transition-colors duration-150",
                variant === "bar" &&
                  cn(
                    "relative inline-flex items-center whitespace-nowrap px-2 text-[0.9375rem] xl:px-3",
                    "after:absolute after:inset-x-2 after:bottom-[-1px] after:h-[2px] after:rounded-full xl:after:inset-x-3",
                    item.current
                      ? "text-ink after:bg-signal"
                      : "text-ink-muted hover:text-ink after:bg-transparent",
                  ),
                variant === "menu" &&
                  cn(
                    "flex min-h-[52px] w-full items-center gap-3.5 rounded-md px-2 text-[1.125rem] leading-tight",
                    item.current ? "bg-ground-high text-ink" : "text-ink-muted hover:bg-ground-high hover:text-ink",
                  ),
              )}
            >
              {variant === "menu" && (
                <Icon
                  aria-hidden
                  className={cn("h-5 w-5 shrink-0", item.topic ? TOPIC_TEXT[item.topic] : "text-signal")}
                  strokeWidth={2}
                />
              )}
              <span>{item.label}</span>
            </Link>
          </li>
        );
      })}
    </ul>
  );
}
