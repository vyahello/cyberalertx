import Link from "next/link";
import { CircleAlert } from "lucide-react";
import { cn } from "@/lib/cn";
import { strings } from "@/lib/i18n";
import type { OverviewCounts } from "@/lib/overview";
import { SEV_FILL, SEV_TEXT } from "@/lib/presentation";
import { severitySegments } from "@/lib/significance";
import type { Locale, ThreatLevel } from "@/lib/types";

const LEVELS: ThreatLevel[] = ["Critical", "High", "Medium", "Low"];

/**
 * The week by severity, in the masthead: one proportional bar, then the four
 * levels as labelled counts (word, segments and number — never colour
 * alone), and the number with confirmed exploitation. Every count opens the
 * matching slice of the feed.
 */
export function SeverityStrip({
  counts,
  lang,
  className,
}: {
  counts: OverviewCounts;
  lang: Locale;
  className?: string;
}) {
  const s = strings(lang);
  if (counts.total === 0) return null;

  return (
    <div className={cn("font-sans", className)}>
      <div className="flex items-baseline justify-between gap-4">
        <h2 className="t-kicker text-ink-faint">
          {s.overview_heading}
          <span className="sr-only">: {s.overview_by_severity}</span>
        </h2>
        <span className="text-small text-ink-faint tnum">{s.overview_total(counts.total)}</span>
      </div>
      <div aria-hidden className="mt-3 flex h-1.5 gap-[3px] overflow-hidden rounded-full">
        {LEVELS.filter((l) => counts.byLevel[l] > 0).map((l) => (
          <span key={l} className={cn("h-full", SEV_FILL[l])} style={{ flexGrow: counts.byLevel[l] }} />
        ))}
      </div>
      <ul className="mt-3 grid grid-cols-2 gap-x-3 gap-y-1 sm:grid-cols-4">
        {LEVELS.map((level) => {
          const n = counts.byLevel[level];
          const label = s.level[level];
          return (
            <li key={level} className="min-w-0">
              <Link
                href={`/${lang}?level=${level}#feed`}
                prefetch={false}
                aria-label={s.overview_show(label, n)}
                className="-mx-1.5 flex min-h-[44px] items-center gap-2 rounded-md px-1.5 hover:bg-ground-raised sm:flex-col sm:items-start sm:gap-1 sm:py-1.5"
              >
                <span className="text-[1.375rem] font-bold leading-none text-ink tnum sm:text-[1.5rem]">{n}</span>
                <span className={cn("inline-flex min-w-0 items-center gap-1.5 text-small font-medium", SEV_TEXT[level])}>
                  <span aria-hidden className="inline-flex shrink-0 items-end gap-[2px]">
                    {[1, 2, 3, 4].map((i) => (
                      <span
                        key={i}
                        className={cn("w-[3px] rounded-[1px]", i <= severitySegments(level) ? SEV_FILL[level] : "bg-current opacity-25")}
                        style={{ height: `${3 + i * 2}px` }}
                      />
                    ))}
                  </span>
                  <span className="truncate">{label}</span>
                </span>
              </Link>
            </li>
          );
        })}
      </ul>
      {counts.exploited > 0 && (
        <Link
          href={`/${lang}?exploited=1#feed`}
          prefetch={false}
          className="-mx-1.5 mt-1 flex min-h-[44px] items-center gap-2 rounded-md px-1.5 text-small font-medium text-sev-critical hover:bg-ground-raised"
        >
          <CircleAlert aria-hidden className="h-4 w-4 shrink-0" strokeWidth={2.25} />
          <span>
            <span className="font-bold tnum">{counts.exploited}</span> · {s.overview_exploited}
          </span>
        </Link>
      )}
    </div>
  );
}
