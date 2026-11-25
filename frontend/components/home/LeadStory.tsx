import Link from "next/link";
import { ArrowRight, ArrowUpRight } from "lucide-react";
import { CategoryKicker } from "@/components/marks/CategoryKicker";
import { StatusMarks, StoryMeta } from "@/components/marks/FieldMarks";
import { StoryVisual } from "@/components/media/StoryVisual";
import { cn } from "@/lib/cn";
import { strings } from "@/lib/i18n";
import type { OverviewCounts } from "@/lib/overview";
import { SEV_RULE } from "@/lib/presentation";
import { HTML_LANG, contentFor, type Locale, type LocalizedThreatPost } from "@/lib/types";
import { PriorityList } from "./PriorityList";
import { SeverityStrip } from "./SeverityStrip";

interface Props {
  lead: LocalizedThreatPost | null;
  priority: LocalizedThreatPost[];
  overview: OverviewCounts;
  total: number;
  /** Distinct outlets in this edition. */
  sources?: number;
  lang: Locale;
  /** Server render time, so the edition date doesn't drift on hydrate. */
  now: number;
}

/**
 * The first screen. A masthead row (what this is, today's date, the week by
 * severity), then the edition's front: the most significant story right now
 * with its illustration, status, plain-language lead, why it is rated the
 * way it is and the first thing to do; beside it, the other significant
 * stories. One primary action: read the brief.
 */
export function LeadStory({ lead, priority, overview, total, sources, lang, now }: Props) {
  const s = strings(lang);
  return (
    <section aria-labelledby="hero-headline" className="page pt-6 sm:pt-10">
      <div className="grid gap-x-gutter gap-y-6 border-b border-line pb-6 lg:grid-cols-12 lg:items-end lg:pb-8">
        <div className="lg:col-span-6 xl:col-span-7">
          <h1 id="hero-headline" className="t-display text-ink animate-rise break-words hyphens-auto">
            {s.edition_title}
          </h1>
          <p className="mt-3 max-w-[52ch] text-lead text-ink-muted animate-rise [animation-delay:80ms]">
            {s.edition_standfirst}
          </p>
          <p className="mt-4 flex flex-wrap items-center gap-x-2 font-sans text-small text-ink-faint tnum animate-rise [animation-delay:120ms]">
            <span className="inline-flex items-center gap-2 font-semibold text-ink">
              <span aria-hidden className="relative inline-flex h-2 w-2">
                <span className="absolute inset-0 rounded-full bg-signal motion-safe:animate-ping opacity-60" />
                <span className="relative inline-flex h-2 w-2 rounded-full bg-signal" />
              </span>
              <span suppressHydrationWarning>{s.edition_date(new Date(now))}</span>
            </span>
            <span className="whitespace-nowrap">
              <span aria-hidden>· </span>
              {s.edition_count(total)}
            </span>
            {sources ? (
              <span className="whitespace-nowrap">
                <span aria-hidden>· </span>
                {s.edition_sources(sources)}
              </span>
            ) : null}
          </p>
        </div>
        <SeverityStrip counts={overview} lang={lang} className="lg:col-span-6 xl:col-span-5 animate-rise [animation-delay:160ms]" />
      </div>

      <div className="mt-6 grid gap-x-gutter gap-y-10 lg:mt-8 lg:grid-cols-12">
        <div className="lg:col-span-8">
          {lead ? <Lead lead={lead} lang={lang} /> : <Empty lang={lang} />}
        </div>
        <PriorityList posts={priority} lang={lang} className="lg:col-span-4" />
      </div>
    </section>
  );
}

function Lead({ lead, lang }: { lead: LocalizedThreatPost; lang: Locale }) {
  const s = strings(lang);
  const c = contentFor(lead, lang);
  if (!c) return <Empty lang={lang} />;
  const plain = c.plain_summary?.trim() || c.short_summary?.trim() || "";
  const reason = c.severity_reason?.trim();
  const firstStep = c.what_to_do?.find((x) => x.trim())?.trim().replace(/`/g, "");
  const href = `/${lang}/threat/${lead.id}`;

  return (
    <article lang={HTML_LANG[lang]} aria-labelledby="lead-title" className="flex flex-col">
      <figure className="media-frame bleed rounded-none sm:rounded-md">
        <StoryVisual post={lead} lang={lang} variant="og" eager className="object-center" />
      </figure>
      <div className="mt-5 flex flex-wrap items-center gap-x-4 gap-y-2 animate-rise [animation-delay:40ms]">
        <span className="t-kicker inline-flex items-center gap-2 text-signal-hover">
          <span aria-hidden className="h-[2px] w-5 rounded-full bg-signal" />
          {s.lead_kicker}
        </span>
        <CategoryKicker post={lead} lang={lang} />
      </div>
      <h2
        id="lead-title"
        className="mt-3 font-serif font-semibold text-ink tracking-[-0.016em] leading-[1.12] text-balance
                   text-[clamp(1.75rem,1.25rem+1.9vw,2.75rem)] animate-reveal [animation-delay:60ms]"
      >
        <Link
          href={href}
          prefetch={false}
          className="decoration-signal/70 decoration-2 underline-offset-[7px] hover:underline"
        >
          {c.title}
        </Link>
      </h2>
      {plain && (
        <p className="mt-4 max-w-measure text-lead text-ink-muted text-pretty animate-rise [animation-delay:200ms]">
          {plain}
        </p>
      )}
      <div className="mt-5 flex flex-wrap items-center gap-x-4 gap-y-2 animate-rise [animation-delay:240ms]">
        <StatusMarks post={lead} lang={lang} size="md" />
        <StoryMeta post={lead} lang={lang} />
      </div>
      <AlsoReported lead={lead} lang={lang} />
      {(reason || firstStep) && (
        <dl className="mt-6 grid gap-3 sm:grid-cols-2 animate-rise [animation-delay:300ms]">
          {reason && (
            <div className={cn("rounded-md border border-line border-l-[3px] bg-ground-raised p-4", SEV_RULE[lead.threat_level])}>
              <dt className="t-kicker text-ink-faint">{s.severity_reason(s.level[lead.threat_level])}</dt>
              <dd className="mt-2 text-[0.9375rem] leading-relaxed text-ink">{reason}</dd>
            </div>
          )}
          {firstStep && (
            <div className="rounded-md border border-line border-l-[3px] border-l-signal bg-ground-raised p-4">
              <dt className="t-kicker text-ink-faint">{s.detail_what_to_do}</dt>
              <dd className="mt-2 text-[0.9375rem] leading-relaxed text-ink">{firstStep}</dd>
            </div>
          )}
        </dl>
      )}
      <div className="mt-6 flex flex-wrap items-center gap-x-6 gap-y-3 animate-rise [animation-delay:360ms]">
        <Link href={href} prefetch={false} className="btn-primary">
          {s.lead_read}
          <ArrowRight className="h-4 w-4" aria-hidden />
        </Link>
        {lead.source_url && (
          <a
            href={lead.source_url}
            target="_blank"
            rel="noopener noreferrer"
            className="link inline-flex min-h-[44px] items-center gap-1 font-sans text-[0.9375rem]"
          >
            {s.lead_original(lead.source)}
            <ArrowUpRight className="h-4 w-4" aria-hidden />
            <span className="sr-only"> ({s.new_tab})</span>
          </a>
        )}
      </div>
    </article>
  );
}

/** Other outlets on the same event: the front page shows the event once, and
 *  each outlet's own brief stays one click away. */
function AlsoReported({ lead, lang }: { lead: LocalizedThreatPost; lang: Locale }) {
  const s = strings(lang);
  const seen = new Set([lead.source]);
  const peers = (lead.event_peers ?? []).filter((p) => p.source && !seen.has(p.source) && seen.add(p.source));
  if (!peers.length) return null;
  return (
    <p data-testid="lead-also-reported" className="mt-3 font-sans text-small text-ink-muted">
      {s.lead_also_reported}{" "}
      {peers.map((p, i) => (
        <span key={p.id}>
          {i > 0 && ", "}
          <Link href={`/${lang}/threat/${p.id}`} prefetch={false} className="link">
            {p.source}
          </Link>
        </span>
      ))}
    </p>
  );
}

function Empty({ lang }: { lang: Locale }) {
  const s = strings(lang);
  return (
    <div role="status" className="panel px-6 py-16">
      <p className="text-lead font-semibold text-ink">{s.empty_backend_updating}</p>
      <p className="mt-2 text-ink-muted">{s.empty_no_data_hint}</p>
    </div>
  );
}
