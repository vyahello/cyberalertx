import { FollowLinks } from "@/components/layout/FollowLinks";
import { strings } from "@/lib/i18n";
import type { Locale } from "@/lib/types";

/**
 * The follow prompt at the end of an article, just after its sources: a reader
 * who arrived from a search or a shared link and read to the end is asked to
 * follow this edition's Telegram channel or Threads profile.
 *
 * The links go through `/go` with placement `article` and the article's id
 * (`followHref`), so the aggregate counter shows which stories bring
 * followers (docs/growth/MEASUREMENT.md). Telegram and Threads only: the RSS
 * feed stays in the footer and the homepage band.
 */
export function ArticleFollow({ lang, postId }: { lang: Locale; postId: string }) {
  const s = strings(lang);
  return (
    <section aria-labelledby="article-follow-heading" data-testid="article-follow" className="panel p-5 sm:p-6">
      <h2 id="article-follow-heading" className="text-[1.0625rem] font-semibold leading-snug text-ink">
        {s.article_follow_heading}
      </h2>
      <p className="mt-2 text-[0.9375rem] leading-relaxed text-ink-muted">{s.article_follow_body}</p>
      <FollowLinks
        lang={lang}
        variant="buttons"
        placement="article"
        story={postId}
        channels={["telegram", "threads"]}
        className="mt-4 grid gap-3 sm:grid-cols-2"
      />
    </section>
  );
}
