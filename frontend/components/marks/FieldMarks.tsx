import { CircleAlert } from "lucide-react";
import { cn } from "@/lib/cn";
import { strings } from "@/lib/i18n";
import { TONE_CLASS, evidenceRows } from "@/lib/evidence";
import type { Locale, LocalizedThreatPost } from "@/lib/types";
import { SeverityMark } from "./SeverityMark";
import { TimeAgo } from "./TimeAgo";

interface Props {
  post: LocalizedThreatPost;
  lang: Locale;
  size?: "sm" | "md";
  className?: string;
}

/**
 * How bad, and what is established: the severity badge and the one evidence
 * status worth a scanning reader's glance ("Exploitation confirmed",
 * "Attacks observed"). Muted states ("no exploitation reported") belong on
 * the article page.
 */
export function StatusMarks({ post, lang, size = "sm", className }: Props) {
  const status = evidenceRows(post, lang).find((r) => r.tone !== "muted");
  return (
    <span className={cn("inline-flex flex-wrap items-center gap-x-2.5 gap-y-1.5", className)}>
      <SeverityMark level={post.threat_level} lang={lang} size={size} />
      {status && (
        <span
          className={cn(
            "inline-flex items-center gap-1 font-sans font-semibold leading-tight",
            size === "md" ? "text-[0.9375rem]" : "text-[0.8125rem]",
            TONE_CLASS[status.tone],
          )}
        >
          {status.tone === "critical" && <CircleAlert aria-hidden className="h-3.5 w-3.5 shrink-0" strokeWidth={2.5} />}
          {status.value}
        </span>
      )}
    </span>
  );
}

/** When and who: relative time (absolute in the tooltip), the outlet, +N. */
export function StoryMeta({ post, lang, className }: Omit<Props, "size">) {
  const s = strings(lang);
  const clustered = post.story_source_count ?? (post.corroborating_sources?.length ?? 0) + 1;
  // Outlets on the same event that the clustering kept as separate stories.
  const known = new Set([post.source, ...(post.corroborating_sources ?? [])]);
  const peers = new Set((post.event_peers ?? []).map((p) => p.source).filter((x) => x && !known.has(x)));
  const outlets = clustered + peers.size;
  return (
    <span className={cn("inline-flex flex-wrap items-center gap-x-1.5 font-sans text-small text-ink-faint", className)}>
      <TimeAgo iso={post.published_at} lang={lang} className="tnum whitespace-nowrap" />
      <span aria-hidden>·</span>
      <span className="whitespace-nowrap text-ink-muted">{post.source}</span>
      {outlets > 1 && <span className="whitespace-nowrap">{s.mark_more_outlets(outlets - 1)}</span>}
    </span>
  );
}

/** Both lines together, for compact places (related stories, empty states). */
export function FieldMarks({ post, lang, className }: Omit<Props, "size">) {
  return (
    <div className={cn("flex flex-wrap items-center gap-x-3 gap-y-1.5", className)}>
      <StatusMarks post={post} lang={lang} />
      <StoryMeta post={post} lang={lang} />
    </div>
  );
}
