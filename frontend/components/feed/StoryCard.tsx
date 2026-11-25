import Link from "next/link";
import { CategoryKicker } from "@/components/marks/CategoryKicker";
import { StatusMarks, StoryMeta } from "@/components/marks/FieldMarks";
import { StoryVisual } from "@/components/media/StoryVisual";
import { cn } from "@/lib/cn";
import { SEV_RULE, treatmentOf, type Treatment } from "@/lib/presentation";
import { HTML_LANG, contentFor, type Locale, type LocalizedThreatPost } from "@/lib/types";

type Layout = "feed" | "tile" | "compact";

interface Props {
  post: LocalizedThreatPost;
  lang: Locale;
  /** Heading level for the headline: 3 under a section h2, 4 under a day h3. */
  level?: 3 | 4;
  /**
   * feed    — the stream: the story's own treatment (alert / standard /
   *           brief, lib/presentation.ts) decides how much room it gets.
   * tile    — image on top, for grids (related stories).
   * compact — small thumbnail and headline, for the "other significant" rail.
   */
  layout?: Layout;
  /** Force a treatment (feed layout only). */
  treatment?: Treatment;
  className?: string;
}

/**
 * One story. The headline is the card's single link, stretched over the
 * whole card: one tab stop, no nested interactive elements, the focus ring
 * follows the card. Thumbnails are decorative here (the headline is the
 * link text); the illustration's alt text is read on the article page.
 */
export function StoryCard({ post, lang, level = 4, layout = "feed", treatment, className }: Props) {
  const c = contentFor(post, lang);
  const title = c?.title?.trim();
  if (!c || !title) return null;
  const summary = c.plain_summary?.trim() || c.short_summary?.trim() || "";
  const Heading = level === 3 ? "h3" : "h4";
  const href = `/${lang}/threat/${post.id}`;
  const kind = treatment ?? treatmentOf(post);

  const headline = (cls: string) => (
    <Heading className={cn("font-sans font-semibold text-ink break-words", cls)}>
      <Link
        href={href}
        prefetch={false}
        className="stretched decoration-signal/70 decoration-[1.5px] underline-offset-[5px] group-hover:underline"
      >
        {title}
      </Link>
    </Heading>
  );

  if (layout === "compact") {
    return (
      <article
        lang={HTML_LANG[lang]}
        data-treatment="compact"
        className={cn("card-link group grid grid-cols-[minmax(0,1fr)_5.5rem] gap-4 py-4 sm:grid-cols-[minmax(0,1fr)_6.5rem]", className)}
      >
        <div className="min-w-0">
          <div className="flex flex-wrap items-center gap-x-2.5 gap-y-1">
            <StatusMarks post={post} lang={lang} />
          </div>
          {headline("mt-2 text-[1rem] leading-snug tracking-[-0.01em]")}
          <StoryMeta post={post} lang={lang} className="mt-1.5" />
        </div>
        <div aria-hidden className="media-frame self-start">
          <StoryVisual post={post} lang={lang} variant="preview" />
        </div>
      </article>
    );
  }

  if (layout === "tile") {
    return (
      <article lang={HTML_LANG[lang]} data-treatment="tile" className={cn("card-link group flex flex-col", className)}>
        <div aria-hidden className="media-frame">
          <StoryVisual post={post} lang={lang} variant="preview" />
        </div>
        <div className="mt-4 flex flex-wrap items-center gap-x-3 gap-y-1.5">
          <CategoryKicker post={post} lang={lang} />
        </div>
        {headline("mt-2 text-card")}
        <div className="mt-3 flex flex-wrap items-center gap-x-3 gap-y-1.5">
          <StatusMarks post={post} lang={lang} />
        </div>
        <StoryMeta post={post} lang={lang} className="mt-2" />
      </article>
    );
  }

  if (kind === "alert") {
    return (
      <article
        lang={HTML_LANG[lang]}
        data-treatment="alert"
        className={cn(
          "card-link group my-3 grid gap-x-6 gap-y-4 overflow-hidden rounded-lg border border-line border-l-[3px] bg-ground-raised p-4",
          "sm:grid-cols-[minmax(0,1fr)_minmax(0,15rem)] sm:p-5 lg:grid-cols-[minmax(0,1fr)_minmax(0,19rem)]",
          "hover:border-line-strong",
          SEV_RULE[post.threat_level],
          className,
        )}
      >
        <div aria-hidden className="media-frame sm:order-2 sm:self-start">
          <StoryVisual post={post} lang={lang} variant="preview" />
        </div>
        <div className="min-w-0 sm:order-1">
          <CategoryKicker post={post} lang={lang} />
          {headline("mt-2.5 text-title tracking-[-0.02em]")}
          {summary && <p className="mt-2.5 line-clamp-3 text-[0.9375rem] leading-relaxed text-ink-muted">{summary}</p>}
          <div className="mt-4 flex flex-wrap items-center gap-x-3 gap-y-2">
            <StatusMarks post={post} lang={lang} />
            <StoryMeta post={post} lang={lang} />
          </div>
        </div>
      </article>
    );
  }

  if (kind === "brief") {
    // Lower priority, lighter row: a small thumbnail when the story has its
    // validated illustration (a neutral category mark otherwise), one line of
    // summary. Never a text-only row that hides an image the story has.
    return (
      <article
        lang={HTML_LANG[lang]}
        data-treatment="brief"
        className={cn(
          "card-link group grid grid-cols-[minmax(0,1fr)_5rem] gap-x-4 border-b border-line py-4",
          "sm:grid-cols-[minmax(0,1fr)_7.5rem] sm:gap-x-5",
          className,
        )}
      >
        <div className="min-w-0">
          <div className="flex flex-wrap items-center gap-x-3 gap-y-1.5">
            <CategoryKicker post={post} lang={lang} />
            <StatusMarks post={post} lang={lang} />
          </div>
          {headline("mt-2 text-[1.0625rem] leading-snug tracking-[-0.01em]")}
          {summary && <p className="mt-1.5 line-clamp-2 text-[0.875rem] leading-relaxed text-ink-muted sm:line-clamp-1">{summary}</p>}
          <StoryMeta post={post} lang={lang} className="mt-1.5" />
        </div>
        <div aria-hidden className="media-frame self-start">
          <StoryVisual post={post} lang={lang} variant="preview" />
        </div>
      </article>
    );
  }

  return (
    <article
      lang={HTML_LANG[lang]}
      data-treatment="standard"
      className={cn(
        "card-link group grid grid-cols-[minmax(0,1fr)_6rem] gap-x-4 border-b border-line py-5",
        "sm:grid-cols-[minmax(0,1fr)_11rem] sm:gap-x-6 lg:grid-cols-[minmax(0,1fr)_13rem]",
        className,
      )}
    >
      <div className="min-w-0">
        <CategoryKicker post={post} lang={lang} />
        {headline("mt-2 text-card")}
        {summary && <p className="mt-2 line-clamp-2 text-[0.9375rem] leading-relaxed text-ink-muted">{summary}</p>}
        <div className="mt-3 flex flex-wrap items-center gap-x-3 gap-y-2">
          <StatusMarks post={post} lang={lang} />
          <StoryMeta post={post} lang={lang} />
        </div>
      </div>
      <div aria-hidden className="media-frame self-start">
        <StoryVisual post={post} lang={lang} variant="preview" />
      </div>
    </article>
  );
}
