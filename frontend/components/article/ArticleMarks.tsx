import { ArrowUpRight } from "lucide-react";
import { SeverityMark } from "@/components/marks/SeverityMark";
import { cn } from "@/lib/cn";
import { strings } from "@/lib/i18n";
import { TONE_CLASS, evidenceRows } from "@/lib/evidence";
import type { LocalizedContent, Locale, LocalizedThreatPost, ThreatReference } from "@/lib/types";

interface Props {
  post: LocalizedThreatPost;
  content: LocalizedContent;
  lang: Locale;
  readingSeconds: number;
  /** CVE references in order; `url` is the verified record page or "" (shown unlinked). */
  cves: ThreatReference[];
  className?: string;
}

/**
 * "At a glance": the brief's facts as one panel — severity and why, what is
 * established, what it affects, who should care, the CVE ids, who reported
 * it, when, and how long it takes to read. Every value comes from the post;
 * rows without data are left out rather than filled with "unknown".
 */
export function ArticleMarks({ post, content, lang, readingSeconds, cves, className }: Props) {
  const s = strings(lang);
  const evidence = evidenceRows(post, lang);
  const outlets = post.story_source_count ?? (post.corroborating_sources?.length ?? 0) + 1;
  const whoShouldCare =
    post.who_should_care?.[lang]?.trim() ||
    post.audience_targets.map((a) => s.audience[a]).filter(Boolean).join(", ");
  const reason = content.severity_reason?.trim();

  return (
    <div className={cn("panel overflow-hidden font-sans text-small", className)}>
      <h2 className="border-b border-line px-4 py-3.5 t-kicker text-ink-faint sm:px-5">{s.detail_glance}</h2>
      <dl className="divide-y divide-line">
        <Row label={s.mark_severity}>
          <SeverityMark level={post.threat_level} lang={lang} size="md" />
          {reason && <p className="mt-2 leading-relaxed text-ink-muted">{reason}</p>}
        </Row>
        {evidence.length > 0 && (
          <Row label={s.mark_status}>
            <ul className="space-y-1">
              {evidence.map((r) => (
                <li key={r.key} className={`font-semibold ${TONE_CLASS[r.tone]}`}>
                  {r.value}
                </li>
              ))}
            </ul>
          </Row>
        )}
        {post.affected_platforms.length > 0 && (
          <Row label={s.mark_affects}>
            <span className="text-ink">{post.affected_platforms.join(", ")}</span>
          </Row>
        )}
        {whoShouldCare && (
          <Row label={s.mark_for}>
            <span className="text-ink">{whoShouldCare}</span>
          </Row>
        )}
        {cves.length > 0 && (
          <Row label={s.detail_cves}>
            <ul className="flex flex-wrap gap-1.5">
              {cves.map((r) => (
                <li key={r.label}>
                  {r.url ? (
                    <a
                      href={r.url}
                      target="_blank"
                      rel="noopener noreferrer"
                      className="inline-flex min-h-[32px] items-center rounded-sm border border-line bg-ground-high px-2 font-mono text-[0.8125rem] text-ink transition-colors hover:border-signal/60 hover:text-signal-hover"
                    >
                      {r.label}
                      <span className="sr-only"> ({s.new_tab})</span>
                    </a>
                  ) : (
                    <span
                      data-cve-unpublished=""
                      title={s.cve_unpublished}
                      className="inline-flex min-h-[32px] items-center rounded-sm border border-dashed border-line px-2 font-mono text-[0.8125rem] text-ink-muted"
                    >
                      {r.label}
                      <span className="sr-only"> ({s.cve_unpublished})</span>
                    </span>
                  )}
                </li>
              ))}
            </ul>
          </Row>
        )}
        <Row label={s.mark_source}>
          {post.source_url ? (
            <a
              href={post.source_url}
              target="_blank"
              rel="noopener noreferrer"
              className="link inline-flex items-center gap-0.5 font-semibold"
            >
              {post.source}
              <ArrowUpRight className="h-3.5 w-3.5" aria-hidden />
              <span className="sr-only"> ({s.new_tab})</span>
            </a>
          ) : (
            <span className="font-semibold text-ink">{post.source}</span>
          )}
          <span className="block text-ink-faint">
            {s.mark_trust[post.source_tier]}
            {outlets > 1 && ` · ${s.mark_more_outlets(outlets - 1)}`}
          </span>
        </Row>
        <Row label={s.mark_published}>
          <time dateTime={post.published_at} className="block text-ink tnum">
            {s.published_absolute(post.published_at)}
          </time>
        </Row>
        <Row label={s.mark_reading}>
          <span className="text-ink">{s.reading_time(readingSeconds)}</span>
        </Row>
      </dl>
    </div>
  );
}

function Row({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <div className="grid grid-cols-1 gap-y-1.5 px-4 py-3.5 sm:grid-cols-[9rem_minmax(0,1fr)] sm:gap-x-4 sm:px-5 lg:grid-cols-1">
      <dt className="text-ink-faint">{label}</dt>
      <dd className="min-w-0">{children}</dd>
    </div>
  );
}
