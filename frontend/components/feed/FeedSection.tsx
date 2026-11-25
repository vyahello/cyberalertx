"use client";

import { useEffect, useMemo, useState } from "react";
import { SlidersHorizontal } from "lucide-react";
import { cn } from "@/lib/cn";
import { strings } from "@/lib/i18n";
import {
  applyFilters,
  countActiveFilters,
  dayKey,
  dayLabel,
} from "@/lib/filters";
import {
  EMPTY_FILTERS,
  type Audience,
  type Category,
  type FilterState,
  type Locale,
  type LocalizedThreatPost,
  type ThreatLevel,
} from "@/lib/types";
import { FilterPanel, PresetChips, SearchField, type FilterOptions } from "./FilterPanel";
import { FilterSheet } from "./FilterSheet";
import { StoryCard } from "./StoryCard";

interface Props {
  /** Posts already restricted to this locale, newest first. */
  posts: LocalizedThreatPost[];
  lang: Locale;
  heading: string;
  /** Rendered as the section's h2 unless the page supplies its own h1. */
  headingLevel?: 1 | 2;
  /** Optional sentence under the heading (topic pages). */
  description?: string;
  /** Optional element before the heading (topic pages: the topic mark). */
  kicker?: React.ReactNode;
  className?: string;
}

const AUDIENCE_ORDER: Audience[] = [
  "normal_users",
  "mobile_users",
  "crypto_users",
  "developers",
  "sysadmins",
  "enterprise",
];

export function FeedSection({
  posts,
  lang,
  heading,
  headingLevel = 2,
  description,
  kicker,
  className,
}: Props) {
  const s = strings(lang);
  const [filters, setFilters] = useState<FilterState>(EMPTY_FILTERS);
  const [sheetOpen, setSheetOpen] = useState(false);

  // Deep links from the overview and elsewhere: ?level=Critical,
  // ?exploited=1, ?q=ivanti. Read after hydration so the server-rendered
  // feed (what crawlers and no-JS readers get) stays the full list.
  useEffect(() => {
    const params = new URLSearchParams(window.location.search);
    const levels = params
      .getAll("level")
      .flatMap((v) => v.split(","))
      .filter((v): v is ThreatLevel => ["Critical", "High", "Medium", "Low"].includes(v));
    const exploited = params.get("exploited") === "1";
    const q = params.get("q")?.slice(0, 80) ?? "";
    if (levels.length || exploited || q) {
      setFilters({ ...EMPTY_FILTERS, threat_levels: levels, exploited_only: exploited, query: q });
    }
  }, []);

  const options: FilterOptions = useMemo(() => {
    const cats = new Set<Category>();
    const plats = new Map<string, number>();
    const auds = new Set<Audience>();
    for (const p of posts) {
      cats.add(p.category);
      p.affected_platforms.forEach((x) => plats.set(x, (plats.get(x) ?? 0) + 1));
      p.audience_targets.forEach((x) => auds.add(x));
    }
    return {
      categories: Array.from(cats).filter((c) => c !== "other"),
      // Most-covered platforms first; a long tail of one-off names is noise.
      platforms: Array.from(plats.entries())
        .sort((a, b) => b[1] - a[1] || a[0].localeCompare(b[0]))
        .slice(0, 10)
        .map(([p]) => p),
      audiences: AUDIENCE_ORDER.filter((a) => auds.has(a)),
    };
  }, [posts]);

  const filtered = useMemo(() => applyFilters(posts, filters, lang), [posts, filters, lang]);
  const active = countActiveFilters(filters);

  const groups = useMemo(() => {
    const out: { key: string; posts: LocalizedThreatPost[] }[] = [];
    for (const p of filtered) {
      const key = dayKey(p.published_at, lang);
      const last = out[out.length - 1];
      if (last && last.key === key) last.posts.push(p);
      else out.push({ key, posts: [p] });
    }
    return out;
  }, [filtered, lang]);

  const Heading = headingLevel === 1 ? "h1" : "h2";
  // Keep the outline unbroken: day headings sit one level under the
  // section heading, story headlines one level under the day.
  const DayHeading = headingLevel === 1 ? "h2" : "h3";
  const rowLevel = headingLevel === 1 ? 3 : 4;

  return (
    <section
      id="feed"
      aria-labelledby="feed-heading"
      className={cn("page scroll-mt-20", className)}
    >
      <header className={cn(headingLevel === 1 ? "max-w-3xl" : "section-head")}>
        <div className="min-w-0">
          {kicker}
          <Heading
            id="feed-heading"
            className={cn("text-ink", headingLevel === 1 ? "t-head mt-3" : "t-section")}
          >
            {heading}
          </Heading>
          {description && <p className="mt-4 text-lead text-ink-muted max-w-measure">{description}</p>}
        </div>
      </header>

      <div className="mt-6 grid gap-x-10 lg:mt-8 lg:grid-cols-[16.5rem_minmax(0,1fr)] xl:gap-x-14">
        <aside className="hidden lg:block" aria-label={s.filters_title}>
          {/* Not sticky: the rail is taller than most viewports, and a capped
              sticky panel hid its last groups. It scrolls with the page. */}
          <FilterPanel state={filters} onChange={setFilters} lang={lang} options={options} />
        </aside>

        <div className="min-w-0">
          {/* Phones and tablets: search and the filter button stay in reach
              under the header; the quick views are one tap away. */}
          <div
            className="lg:hidden sticky top-[calc(var(--header-h)+env(safe-area-inset-top))] z-20 -mx-margin
                       border-b border-line bg-ground/95 px-margin pb-3 pt-3 backdrop-blur-md supports-[backdrop-filter]:bg-ground/80"
          >
            <div className="flex gap-2">
              <div className="min-w-0 flex-1">
                <SearchField
                  value={filters.query}
                  placeholder={s.filter_search_placeholder}
                  label={s.filter_search}
                  onChange={(query) => setFilters({ ...filters, query })}
                />
              </div>
              <button
                type="button"
                onClick={() => setSheetOpen(true)}
                className="btn-quiet shrink-0 px-3.5"
                aria-haspopup="dialog"
              >
                <SlidersHorizontal className="h-4 w-4" aria-hidden />
                <span>{s.filters_button}</span>
                {active > 0 && (
                  <span className="tnum inline-flex h-5 min-w-5 items-center justify-center rounded-full bg-signal px-1.5 text-[0.75rem] text-signal-ink">
                    {active}
                  </span>
                )}
              </button>
            </div>
            <PresetChips
              state={filters}
              onChange={setFilters}
              lang={lang}
              className="no-scrollbar -mx-margin mt-3 flex gap-2 overflow-x-auto px-margin"
            />
          </div>

          <div className="flex flex-wrap items-center justify-between gap-x-4 gap-y-1 pt-4 lg:pt-0">
            <p className="t-small text-ink-faint tnum" aria-live="polite">
              {s.feed_count(filtered.length, posts.length)}
              {active > 0 && <span className="text-signal-hover"> · {s.filters_active(active)}</span>}
            </p>
            {active > 0 && (
              <button
                type="button"
                onClick={() => setFilters({ ...EMPTY_FILTERS })}
                className="link min-h-[44px] text-small font-semibold"
              >
                {s.filters_reset}
              </button>
            )}
          </div>

          {filtered.length === 0 ? (
            <div role="status" className="panel mt-4 px-6 py-12 text-center">
              <p className="text-lead font-semibold text-ink">
                {posts.length === 0 ? s.empty_backend_updating : s.empty_feed}
              </p>
              <p className="mt-2 text-ink-muted">
                {posts.length === 0 ? s.empty_no_data_hint : s.empty_filter_hint}
              </p>
            </div>
          ) : (
            groups.map((g, i) => (
              <div key={g.key} className="enter">
                <DayHeading
                  id={`day-${g.key}`}
                  className={cn(
                    "flex items-center gap-3 pb-1 font-sans text-small font-semibold text-ink",
                    i === 0 ? "pt-4" : "pt-10",
                  )}
                  suppressHydrationWarning
                >
                  <span suppressHydrationWarning>{dayLabel(g.key, lang)}</span>
                  <span aria-hidden className="h-px flex-1 bg-line" />
                  <span aria-hidden className="tnum font-normal text-ink-faint">{g.posts.length}</span>
                </DayHeading>
                <ol aria-labelledby={`day-${g.key}`}>
                  {g.posts.map((post) => (
                    <li key={post.id}>
                      <StoryCard post={post} lang={lang} level={rowLevel} />
                    </li>
                  ))}
                </ol>
              </div>
            ))
          )}
        </div>
      </div>

      <FilterSheet
        open={sheetOpen}
        onClose={() => setSheetOpen(false)}
        state={filters}
        onChange={setFilters}
        lang={lang}
        options={options}
        resultCount={filtered.length}
      />
    </section>
  );
}
