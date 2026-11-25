import Link from "next/link";
import { ArrowUpRight } from "lucide-react";
import { TOPIC_ICON } from "@/components/marks/CategoryKicker";
import { cn } from "@/lib/cn";
import { strings } from "@/lib/i18n";
import type { OverviewCounts } from "@/lib/overview";
import { TOPIC_BG, TOPIC_TEXT } from "@/lib/presentation";
import { TOPIC_SLUGS } from "@/lib/topics";
import type { Locale } from "@/lib/types";

/**
 * The four topic sections as doors: icon and hue (the same mark the cards
 * carry), the section's name, what it covers, and how many briefs it had in
 * the last seven days.
 */
export function TopicGrid({ counts, lang }: { counts: OverviewCounts; lang: Locale }) {
  const s = strings(lang);
  return (
    <section aria-labelledby="topics-heading" className="page mt-section enter">
      <div className="section-head">
        <h2 id="topics-heading" className="t-section text-ink">
          {s.home_topics_heading}
        </h2>
      </div>
      <ul className="mt-6 grid grid-cols-2 gap-3 xl:grid-cols-4">
        {TOPIC_SLUGS.map((t) => {
          const Icon = TOPIC_ICON[t];
          return (
            <li key={t}>
              <Link
                href={`/${lang}/topic/${t}`}
                prefetch={false}
                className="group relative flex h-full flex-col overflow-hidden rounded-lg border border-line bg-ground-raised p-4 sm:p-5
                           transition-colors duration-150 hover:border-line-strong hover:bg-ground-high"
              >
                <span aria-hidden className={cn("absolute inset-x-0 top-0 h-[2px] opacity-70", TOPIC_BG[t])} />
                <span className="flex items-center justify-between">
                  <span
                    aria-hidden
                    className={cn("inline-flex h-10 w-10 items-center justify-center rounded-md bg-ground-high", TOPIC_TEXT[t])}
                  >
                    <Icon className="h-5 w-5" strokeWidth={2} />
                  </span>
                  <ArrowUpRight
                    aria-hidden
                    className="h-4 w-4 text-ink-faint transition-transform duration-150 group-hover:-translate-y-0.5 group-hover:translate-x-0.5 group-hover:text-ink"
                  />
                </span>
                <span className="mt-3 text-[0.9375rem] font-semibold leading-snug tracking-[-0.01em] text-ink sm:mt-4 sm:text-[1.0625rem]">{s.topic[t].name}</span>
                <span className="mt-1.5 hidden text-small text-ink-muted sm:line-clamp-3">{s.topic[t].description}</span>
                <span className="mt-auto pt-3 text-[0.8125rem] font-medium text-ink-faint tnum sm:pt-4 sm:text-small">{s.topic_week(counts.byTopic[t])}</span>
              </Link>
            </li>
          );
        })}
      </ul>
    </section>
  );
}
