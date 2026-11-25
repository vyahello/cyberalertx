import { cn } from "@/lib/cn";
import { strings } from "@/lib/i18n";
import { SEV_FILL, SEV_TEXT, SEV_TINT } from "@/lib/presentation";
import { severitySegments } from "@/lib/significance";
import type { Locale, ThreatLevel } from "@/lib/types";

interface Props {
  level: ThreatLevel;
  lang: Locale;
  /**
   * `badge` — a tinted pill: the default on cards and article headers.
   * `plain` — the word and segments only, for dense lists.
   */
  variant?: "badge" | "plain";
  size?: "sm" | "md";
  className?: string;
}

/**
 * Severity as three redundant signals: the word, the number of filled
 * segments (1–4) and the colour. A reader who can't tell red from amber
 * still reads "Critical" and sees four bars out of four.
 */
export function SeverityMark({ level, lang, variant = "badge", size = "sm", className }: Props) {
  const s = strings(lang);
  const filled = severitySegments(level);
  return (
    <span
      data-severity={level}
      className={cn(
        "inline-flex items-center gap-1.5 whitespace-nowrap font-sans font-semibold leading-none",
        size === "md" ? "text-[0.9375rem]" : "text-[0.8125rem]",
        SEV_TEXT[level],
        variant === "badge" && cn("rounded-full px-2.5", size === "md" ? "h-8" : "h-6", SEV_TINT[level]),
        className,
      )}
    >
      <span aria-hidden className="inline-flex items-end gap-[2px]">
        {[1, 2, 3, 4].map((i) => (
          <span
            key={i}
            className={cn("w-[3px] rounded-[1px]", i <= filled ? SEV_FILL[level] : "bg-current opacity-25")}
            style={{ height: `${(size === "md" ? 5 : 4) + i * 2}px` }}
          />
        ))}
      </span>
      <span>
        <span className="sr-only">{s.mark_severity}: </span>
        {s.level[level]}
      </span>
    </span>
  );
}
