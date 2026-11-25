import { Bug, DatabaseZap, Fish, Newspaper, ShieldAlert, type LucideIcon } from "lucide-react";
import { cn } from "@/lib/cn";
import { strings } from "@/lib/i18n";
import { TOPIC_TEXT, isIndustryNews, topicOf } from "@/lib/presentation";
import type { TopicSlug } from "@/lib/topics";
import type { Locale, LocalizedThreatPost } from "@/lib/types";

export const TOPIC_ICON: Record<TopicSlug, LucideIcon> = {
  vulnerabilities: ShieldAlert,
  malware: Bug,
  breaches: DatabaseZap,
  phishing: Fish,
};

/**
 * The story's kind, as an icon and a short uppercase label in its topic's
 * hue: the first thing a scanning eye uses to tell a vulnerability from a
 * breach. The label is the story's own category ("Zero-day", "Ransomware"),
 * the hue and icon its topic family. Categories outside the four topics get
 * a neutral mark; "other" gets none.
 */
export function CategoryKicker({
  post,
  lang,
  className,
}: {
  post: Pick<LocalizedThreatPost, "category" | "relevance_status">;
  lang: Locale;
  className?: string;
}) {
  const s = strings(lang);
  if (isIndustryNews(post)) {
    return (
      <span data-testid="kicker-industry" className={cn("t-kicker inline-flex items-center gap-1.5 whitespace-nowrap text-ink-faint", className)}>
        <Newspaper aria-hidden className="h-3.5 w-3.5 shrink-0" strokeWidth={2.25} />
        {s.kicker_industry}
      </span>
    );
  }
  if (post.category === "other") return null;
  const topic = topicOf(post);
  const Icon = topic ? TOPIC_ICON[topic] : Newspaper;
  const label = s.category[post.category] ?? post.category;
  return (
    <span
      className={cn(
        "t-kicker inline-flex items-center gap-1.5 whitespace-nowrap",
        topic ? TOPIC_TEXT[topic] : "text-ink-faint",
        className,
      )}
    >
      <Icon aria-hidden className="h-3.5 w-3.5 shrink-0" strokeWidth={2.25} />
      {label}
    </span>
  );
}
