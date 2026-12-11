import { StoryVisual } from "@/components/media/StoryVisual";
import Link from "next/link";
import { ArrowDown, ArrowUpRight, CalendarDays, ChevronRight, Clock, Newspaper } from "lucide-react";
import { ArticleMarks } from "@/components/article/ArticleMarks";
import { InlineText, RichText } from "@/components/article/RichText";
import { CategoryKicker } from "@/components/marks/CategoryKicker";
import { StatusMarks } from "@/components/marks/FieldMarks";
import { ArticleFollow } from "@/components/threat/ArticleFollow";
import { ShareBar } from "@/components/share/ShareBar";
import { FeedbackWidget } from "./FeedbackWidget";
import { ReportProblem } from "./ReportProblem";
import { cn } from "@/lib/cn";
import { coverageFor } from "@/lib/coverage";
import { editionIllustration } from "@/lib/illustration";
import { isCveRef, resolveRefs, type CveLinks } from "@/lib/cve";
import { evidenceOf, unknownsOf } from "@/lib/evidence";
import { strings } from "@/lib/i18n";
import { topicForCategory } from "@/lib/topics";
import {
  HTML_LANG,
  contentFor,
  type Locale,
  type LocalizedContent,
  type LocalizedThreatPost,
  type ThreatReference,
} from "@/lib/types";

interface Props {
  post: LocalizedThreatPost;
  lang: Locale;
}

const H2 = "font-serif font-semibold text-ink tracking-[-0.012em] text-[clamp(1.375rem,1.15rem+0.7vw,1.75rem)] leading-tight";
const H3 = "font-sans text-[1rem] font-semibold text-ink";
const SECTION = "mt-12 first:mt-0 enter";

/** Words per minute for the reading-time estimate. */
const WPM: Record<Locale, number> = { en: 220, ua: 190 };

function words(c: LocalizedContent): number {
  return [
    c.title,
    c.plain_summary,
    c.short_summary,
    c.detail_body,
    c.why_it_matters,
    ...(c.affected_users ?? []),
    ...(c.am_i_affected ?? []),
    ...(c.if_already_affected ?? []),
    ...(c.what_to_do ?? []),
    ...(c.what_not_to_do ?? []),
    ...(c.quick_facts ?? []),
  ]
    .filter(Boolean)
    .join(" ")
    .split(/\s+/)
    .filter(Boolean).length;
}


/**
 * The brief as one article. Header: what kind of story, how severe and what
 * is established, the headline, the plain-language standfirst, who reported
 * it and when, the illustration. Then the text at a reading measure, with
 * "At a glance" beside it (sticky on wide screens, before the text on
 * phones). Each fact appears once: the plain summary is the standfirst, the
 * attributed summary opens "What happened", the severity reason lives in
 * "At a glance".
 */
export function ThreatDetail({ post, lang }: Props) {
  const s = strings(lang);
  const c = contentFor(post, lang);
  if (!c) return <NotAvailableInLocale lang={lang} post={post} />;

  const plain = c.plain_summary?.trim();
  const short = c.short_summary?.trim();
  const standfirst = plain || short;
  const opener = plain ? short : "";
  // Each recommendation appears once: a later list drops what an earlier one
  // already says (exact or contained), so "what to do" and "if affected"
  // never repeat the same step.
  const seen = new Set<string>();
  const once = (xs: string[] | undefined) => (xs ?? []).filter((x) => {
    const k = norm(x);
    if (!k || seen.has(k) || [...seen].some((y) => y.length > 24 && (y.includes(k) || k.includes(y)))) return false;
    seen.add(k);
    return true;
  });
  const toDo = once(c.what_to_do);
  const recovery = once(c.if_already_affected);
  const checks = once(c.am_i_affected);
  const avoid = once(c.what_not_to_do);
  const prose = norm([c.title, plain, short, c.why_it_matters, c.detail_body].join(" "));
  const facts = (c.quick_facts ?? []).filter((x) => x.trim() && !prose.includes(norm(x)));
  const affected = (c.affected_users ?? []).filter((x) => x.trim());
  const unknowns = unknownsOf(post, lang);
  const topic = topicForCategory(post.category);
  const readingSeconds = Math.round((words(c) / WPM[lang]) * 60);
  // CVE ids link only to a verified record (`cve_links`); an unverified id is a plain chip.
  const links = post.cve_links;
  const refs = resolveRefs(c.references, links);
  const cves = refs.filter(isCveRef);
  const advisories = refs.filter((r) => !isCveRef(r));
  const why = c.why_it_matters?.trim();

  const hasWhat = Boolean(opener || c.detail_body?.trim());
  const hasAffected = affected.length > 0 || checks.length > 0;
  const hasActions = toDo.length > 0 || recovery.length > 0 || avoid.length > 0;
  const contents = [
    hasWhat && { id: "sec-what", label: s.detail_what_happened },
    why && { id: "sec-why", label: s.detail_why },
    hasAffected && { id: "sec-affected", label: s.detail_affected },
    hasActions && { id: "sec-actions", label: s.detail_what_to_do },
    facts.length > 0 && { id: "sec-facts", label: s.detail_key_facts },
    refs.length > 0 && { id: "sec-tech", label: s.detail_technical },
    unknowns.length > 0 && { id: "sec-unknowns", label: s.detail_unknowns },
    { id: "sec-sources", label: s.detail_sources },
  ].filter(Boolean) as { id: string; label: string }[];

  return (
    <article lang={HTML_LANG[lang]} className="page pt-5 sm:pt-8">
      <nav aria-label={s.breadcrumb_label}>
        <ol className="flex flex-wrap items-center gap-x-1.5 font-sans text-small text-ink-faint">
          <li>
            <Link href={`/${lang}`} prefetch={false} className="inline-flex min-h-[32px] items-center hover:text-ink">
              {s.edition_title}
            </Link>
          </li>
          {topic && (
            <>
              <li aria-hidden>
                <ChevronRight className="h-3.5 w-3.5" />
              </li>
              <li>
                <Link
                  href={`/${lang}/topic/${topic}`}
                  prefetch={false}
                  className="inline-flex min-h-[32px] items-center hover:text-ink"
                >
                  {s.topic[topic].name}
                </Link>
              </li>
            </>
          )}
        </ol>
      </nav>

      <header className="mt-4 max-w-[56rem]">
        <div className="flex flex-wrap items-center gap-x-4 gap-y-2.5">
          <CategoryKicker post={post} lang={lang} />
          <StatusMarks post={post} lang={lang} size="md" />
        </div>
        <h1 className="t-head mt-4 text-ink break-words animate-reveal">{c.title}</h1>
        {standfirst && (
          <p className="mt-5 max-w-measure text-lead text-ink-muted animate-rise [animation-delay:160ms]">
            {standfirst}
          </p>
        )}
        <div className="mt-5 flex flex-wrap items-center gap-x-5 gap-y-2 font-sans text-small text-ink-faint">
          <span className="inline-flex items-center gap-1.5">
            <Newspaper aria-hidden className="h-3.5 w-3.5" />
            <span>
              {s.mark_source}{" "}
              {post.source_url ? (
                <a href={post.source_url} target="_blank" rel="noopener noreferrer" className="font-semibold text-ink hover:text-signal-hover">
                  {post.source}
                  <span className="sr-only"> ({s.new_tab})</span>
                </a>
              ) : (
                <span className="font-semibold text-ink">{post.source}</span>
              )}
            </span>
          </span>
          <span className="inline-flex items-center gap-1.5">
            <CalendarDays aria-hidden className="h-3.5 w-3.5" />
            <time dateTime={post.published_at} className="tnum">
              {s.published_absolute(post.published_at)}
            </time>
          </span>
          <span className="inline-flex items-center gap-1.5">
            <Clock aria-hidden className="h-3.5 w-3.5" />
            {s.reading_time(readingSeconds)}
          </span>
          {toDo.length > 0 && (
            <a
              href="#actions"
              className="inline-flex min-h-[36px] items-center gap-1.5 rounded-full bg-signal-tint px-3 font-semibold text-signal-hover hover:bg-signal hover:text-signal-ink sm:ml-auto"
            >
              {s.detail_jump_actions}
              <ArrowDown aria-hidden className="h-3.5 w-3.5" />
            </a>
          )}
        </div>
      </header>

      <div className="mt-7 grid gap-x-10 gap-y-8 sm:mt-8 lg:grid-cols-[minmax(0,1fr)_19rem] xl:grid-cols-[minmax(0,1fr)_21rem] xl:gap-x-14">
        <figure className="media-frame bleed rounded-none sm:rounded-lg lg:col-start-1 lg:row-start-1">
          <StoryVisual post={post} lang={lang} variant="article" eager />
          {editionIllustration(post, lang)?.credit?.[lang] && (
            <figcaption className="mt-2 text-small text-ink-muted">{editionIllustration(post, lang)?.credit?.[lang]}</figcaption>
          )}
        </figure>

        <aside aria-label={s.detail_glance} className="lg:col-start-2 lg:row-start-1 lg:row-span-2">
          <div className="space-y-6 lg:sticky lg:top-[calc(var(--header-h)+1.5rem)]">
            <ArticleMarks
              post={post}
              content={c}
              lang={lang}
              readingSeconds={readingSeconds}
              cves={cves}
            />
            {contents.length > 2 && (
              <nav aria-label={s.detail_contents} className="hidden lg:block">
                <p className="t-kicker text-ink-faint">{s.detail_contents}</p>
                <ol className="mt-2 border-l border-line">
                  {contents.map((x) => (
                    <li key={x.id}>
                      <a
                        href={`#${x.id}`}
                        className="-ml-px flex min-h-[36px] items-center border-l-2 border-transparent pl-4 font-sans text-small text-ink-muted transition-colors hover:border-signal hover:text-ink"
                      >
                        {x.label}
                      </a>
                    </li>
                  ))}
                </ol>
              </nav>
            )}
          </div>
        </aside>

        <div className="min-w-0 lg:col-start-1 lg:row-start-2 lg:pt-4">
          <div className="prose-brief">
            {hasWhat && (
              <section aria-labelledby="sec-what" className={SECTION}>
                <h2 id="sec-what" className={H2}>
                  {s.detail_what_happened}
                </h2>
                <div className="mt-4">
                  {opener && (
                    <p>
                      <InlineText text={opener} links={links} />
                    </p>
                  )}
                  <RichText text={c.detail_body} className="mt-4" links={links} />
                </div>
              </section>
            )}

            {why && (
              <section aria-labelledby="sec-why" className={SECTION}>
                <h2 id="sec-why" className={H2}>
                  {s.detail_why}
                </h2>
                <p className="mt-4 rounded-md border border-line border-l-[3px] border-l-signal bg-ground-raised px-5 py-4">
                  <InlineText text={why} links={links} />
                </p>
              </section>
            )}

            {hasAffected && (
              <section aria-labelledby="sec-affected" className={SECTION}>
                <h2 id="sec-affected" className={H2}>
                  {s.detail_affected}
                </h2>
                {affected.length > 0 && (
                  <ul className="mt-4 space-y-2">
                    {affected.map((u) => (
                      <li key={u} className="flex gap-3">
                        <span aria-hidden className="mt-[0.7em] h-1.5 w-1.5 shrink-0 rounded-full bg-ink-faint" />
                        <span>{u}</span>
                      </li>
                    ))}
                  </ul>
                )}
                {checks.length > 0 && (
                  <>
                    <h3 className={`${H3} mt-6`}>{s.detail_checks_hint}</h3>
                    <ol className="mt-2 list-decimal space-y-2 pl-6 marker:font-sans marker:text-ink-faint">
                      {checks.map((step) => (
                        <li key={step} className="pl-1">
                          <InlineText text={step} links={links} />
                        </li>
                      ))}
                    </ol>
                  </>
                )}
              </section>
            )}

            {hasActions && (
              <section id="actions" aria-labelledby="sec-actions" className={cn(SECTION, "scroll-mt-24")}>
                <h2 id="sec-actions" className={H2}>
                  {s.detail_what_to_do}
                </h2>
                {toDo.length > 0 && (
                  <ol className="mt-5 space-y-3">
                    {toDo.map((item, i) => (
                      <li key={item} className="flex gap-4 rounded-md border border-line bg-ground-raised p-4">
                        <span
                          aria-hidden
                          className="inline-flex h-7 w-7 shrink-0 items-center justify-center rounded-full bg-signal font-sans text-small font-bold text-signal-ink tnum"
                        >
                          {i + 1}
                        </span>
                        <span className="min-w-0 pt-0.5">
                          <InlineText text={item} links={links} />
                        </span>
                      </li>
                    ))}
                  </ol>
                )}
                {recovery.length > 0 && (
                  <div className="mt-5 rounded-md border border-sev-critical/40 bg-sev-critical-tint p-5">
                    <h3 className={`${H3} text-sev-critical`}>{s.detail_already}</h3>
                    <ol className="mt-2 list-decimal space-y-1.5 pl-6 marker:font-sans marker:text-ink-faint">
                      {recovery.map((step) => (
                        <li key={step} className="pl-1">
                          <InlineText text={step} links={links} />
                        </li>
                      ))}
                    </ol>
                  </div>
                )}
                {avoid.length > 0 && (
                  <>
                    <h3 className={`${H3} mt-6`}>{s.detail_avoid}</h3>
                    <ul className="mt-2 space-y-2">
                      {avoid.map((item) => (
                        <li key={item} className="flex gap-3">
                          <span aria-hidden className="mt-[0.62em] h-[2px] w-3 shrink-0 rounded-full bg-sev-critical" />
                          <span>
                            <InlineText text={item} links={links} />
                          </span>
                        </li>
                      ))}
                    </ul>
                  </>
                )}
              </section>
            )}

            {facts.length > 0 && (
              <section aria-labelledby="sec-facts" className={SECTION}>
                <h2 id="sec-facts" className={H2}>
                  {s.detail_key_facts}
                </h2>
                <KeyFacts facts={facts} links={links} />
              </section>
            )}

            {refs.length > 0 && (
              <section aria-labelledby="sec-tech" className={SECTION}>
                <h2 id="sec-tech" className={H2}>
                  {s.detail_technical}
                </h2>
                <TechnicalDetails cves={cves} advisories={advisories} lang={lang} />
              </section>
            )}

            {unknowns.length > 0 && (
              <section aria-labelledby="sec-unknowns" className={SECTION}>
                <h2 id="sec-unknowns" className={H2}>
                  {s.detail_unknowns}
                </h2>
                <p className="mt-2 font-sans text-small text-ink-faint">{s.detail_unknowns_hint}</p>
                <ul className="mt-3 space-y-2">
                  {unknowns.map((u) => (
                    <li key={u} className="flex gap-3">
                      <span aria-hidden className="mt-[0.7em] h-1.5 w-1.5 shrink-0 rounded-full border border-ink-faint" />
                      <span>{u}</span>
                    </li>
                  ))}
                </ul>
              </section>
            )}

            <SourcesSection post={post} lang={lang} />
          </div>

          <div className="mt-14 max-w-prose space-y-8 border-t border-line pt-8 font-sans">
            <ArticleFollow lang={lang} postId={post.id} />
            <ShareBar title={c.title} lang={lang} />
            <FeedbackWidget postId={post.id} lang={lang} />
            <ReportProblem postId={post.id} lang={lang} />
          </div>
        </div>
      </div>
    </article>
  );
}

// ---------------------------------------------------------------- parts

/** Lower-case words only, for comparing list items and facts. */
function norm(text: string): string {
  return (text || "").toLowerCase().replace(/[^\p{L}\p{N}]+/gu, " ").trim();
}

/** "Label: value" facts become a definition list; anything else a list. */
function KeyFacts({ facts, links }: { facts: string[]; links: CveLinks }) {
  const pairs = facts.map((f) => {
    const m = f.match(/^([^:]{2,40}):\s+(.+)$/);
    return m ? { label: m[1].trim(), value: m[2].trim() } : null;
  });
  if (pairs.every(Boolean)) {
    return (
      <dl className="mt-4 grid gap-x-6 gap-y-3 rounded-md border border-line bg-ground-raised p-5 font-sans text-[0.9375rem] sm:grid-cols-[minmax(8rem,auto)_minmax(0,1fr)]">
        {pairs.map((p) => (
          <div key={p!.label + p!.value} className="contents">
            <dt className="text-ink-faint">{p!.label}</dt>
            <dd className="text-ink">
              <InlineText text={p!.value} links={links} />
            </dd>
          </div>
        ))}
      </dl>
    );
  }
  return (
    <ul className="mt-4 space-y-2">
      {facts.map((f) => (
        <li key={f} className="flex gap-3">
          <span aria-hidden className="mt-[0.7em] h-1.5 w-1.5 shrink-0 rounded-full bg-signal" />
          <span>
            <InlineText text={f} links={links} />
          </span>
        </li>
      ))}
    </ul>
  );
}

/** CVE ids as monospace chips, then advisories and vendor links. */
function TechnicalDetails({
  cves,
  advisories,
  lang,
}: {
  cves: ThreatReference[];
  advisories: ThreatReference[];
  lang: Locale;
}) {
  const s = strings(lang);
  return (
    <div className="mt-4 space-y-6 font-sans">
      {cves.length > 0 && (
        <div>
          <h3 className={H3}>{s.detail_cves}</h3>
          <ul className="mt-3 flex flex-wrap gap-2">
            {cves.map((r) => (
              <li key={r.label}>
                {r.url ? (
                  <a
                    href={r.url}
                    target="_blank"
                    rel="noopener noreferrer"
                    className="inline-flex min-h-[40px] items-center gap-2 rounded-md border border-line bg-ground-raised px-3 font-mono text-[0.875rem] text-ink no-underline transition-colors hover:border-signal/60 hover:text-signal-hover"
                  >
                    {r.label}
                    <ArrowUpRight aria-hidden className="h-3.5 w-3.5 text-ink-faint" />
                    <span className="sr-only"> ({s.new_tab})</span>
                  </a>
                ) : (
                  <span
                    data-cve-unpublished=""
                    title={s.cve_unpublished}
                    className="inline-flex min-h-[40px] items-center rounded-md border border-dashed border-line px-3 font-mono text-[0.875rem] text-ink-muted"
                  >
                    {r.label}
                  </span>
                )}
              </li>
            ))}
          </ul>
          {cves.some((r) => !r.url) && <p className="mt-2 text-small text-ink-faint">{s.cve_unpublished}</p>}
        </div>
      )}
      {advisories.length > 0 && (
        <div>
          <h3 className={H3}>{s.detail_advisories}</h3>
          <ul className="mt-2 space-y-1.5 text-[0.9375rem]">
            {advisories.map((r, i) => (
              <li key={`${r.label}-${i}`}>
                <a href={r.url} target="_blank" rel="noopener noreferrer" className="inline-flex items-start gap-1">
                  <span>{r.label}</span>
                  <ArrowUpRight aria-hidden className="mt-1 h-3.5 w-3.5 shrink-0" />
                  <span className="sr-only"> ({s.new_tab})</span>
                </a>
              </li>
            ))}
          </ul>
        </div>
      )}
    </div>
  );
}

function SourcesSection({ post, lang }: { post: LocalizedThreatPost; lang: Locale }) {
  const s = strings(lang);
  // Headlines only in this edition's language (lib/coverage.ts).
  const others = coverageFor(post, lang);
  const ev = evidenceOf(post);
  // A reporter's name is shown as the author; a "Sponsored by …" line is not
  // an author, it is the disclosure below.
  const byline = (post.source_byline ?? "").trim();
  const author = byline && !ev.sponsored && !/sponsor/i.test(byline) ? byline : "";

  return (
    <section aria-labelledby="sec-sources" className={SECTION}>
      <h2 id="sec-sources" className={H2}>
        {s.detail_sources}
      </h2>
      <p className="mt-3 font-sans text-[0.9375rem] text-ink-muted">{s.detail_provenance(post.source)}</p>

      {ev.sponsored && (
        <p className="mt-4 rounded-md border border-sev-medium/40 bg-sev-medium-tint px-4 py-3 font-sans text-[0.9375rem] text-ink">
          {s.detail_sponsored(ev.sponsor)}
        </p>
      )}

      {post.source_url && (
        <div className="mt-5 rounded-md border border-line bg-ground-raised p-5 font-sans">
          <h3 className="t-kicker text-ink-faint">{s.detail_original}</h3>
          <p className="mt-2 text-[1.0625rem] font-semibold text-ink">{post.source}</p>
          {author && (
            <p className="mt-0.5 text-small text-ink-faint">
              {s.detail_byline}: {author}
            </p>
          )}
          <a
            href={post.source_url}
            target="_blank"
            rel="noopener noreferrer"
            className="btn-quiet mt-4 no-underline"
          >
            {s.detail_read_original}
            <ArrowUpRight className="h-4 w-4" aria-hidden />
            <span className="sr-only"> ({s.new_tab})</span>
          </a>
        </div>
      )}

      {others.length > 0 && (
        <div className="mt-6">
          <h3 className={H3}>{s.detail_coverage}</h3>
          <ul className="mt-2 divide-y divide-line border-y border-line font-sans text-[0.9375rem]">
            {others.map((o) => (
              <li key={o.url} className="py-2.5">
                <a href={o.url} target="_blank" rel="noopener noreferrer" className="font-semibold">
                  {o.source}
                  <span className="sr-only"> ({s.new_tab})</span>
                </a>
                {o.title && <span className="text-ink-faint"> — {o.title}</span>}
                {o.otherLanguage && <span className="text-ink-faint"> — {s.coverage_language[o.otherLanguage]}</span>}
              </li>
            ))}
          </ul>
        </div>
      )}
    </section>
  );
}

function NotAvailableInLocale({ lang, post }: { lang: Locale; post: LocalizedThreatPost }) {
  const s = strings(lang);
  const other = post.available_locales[0];
  return (
    <div className="page py-section">
      <div className="panel mx-auto max-w-2xl px-6 py-12 text-center sm:px-10">
        <h1 className="t-title text-ink">{s.detail_not_available_in_locale}</h1>
        <p className="mt-4 text-ink-muted">{s.detail_not_available_hint}</p>
        <div className="mt-8 flex flex-wrap justify-center gap-3">
          {other && (
            <Link href={`/${other}/threat/${post.id}`} prefetch={false} className="btn-primary">
              {other === "ua" ? "Українською" : "In English"}
            </Link>
          )}
          <Link href={`/${lang}`} prefetch={false} className="btn-quiet">
            {s.detail_back_home}
          </Link>
        </div>
      </div>
    </div>
  );
}
