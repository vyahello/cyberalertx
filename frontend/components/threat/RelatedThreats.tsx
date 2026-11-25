import { StoryCard } from "@/components/feed/StoryCard";
import { strings } from "@/lib/i18n";
import { topicForCategory } from "@/lib/topics";
import type { Locale, LocalizedThreatPost } from "@/lib/types";

interface Props {
  pool: LocalizedThreatPost[];
  current: LocalizedThreatPost;
  lang: Locale;
}

/**
 * "More on this topic": up to four entries that share the category, a
 * platform or an audience with the current story, closest first, as
 * illustrated tiles with the same marks as the feed cards.
 */
export function RelatedThreats({ pool, current, lang }: Props) {
  const s = strings(lang);
  const related = pool
    .filter((p) => p.id !== current.id)
    .map((p) => ({
      post: p,
      score:
        (p.category === current.category ? 3 : 0) +
        Math.min(2, p.affected_platforms.filter((x) => current.affected_platforms.includes(x)).length) +
        Math.min(2, p.audience_targets.filter((a) => current.audience_targets.includes(a)).length),
    }))
    .map((x) => ({
      ...x,
      score:
        x.score +
        (topicForCategory(x.post.category) &&
        topicForCategory(x.post.category) === topicForCategory(current.category)
          ? 2
          : 0),
    }))
    .sort(
      (a, b) =>
        b.score - a.score ||
        new Date(b.post.published_at).getTime() - new Date(a.post.published_at).getTime(),
    )
    .slice(0, 4)
    .map((x) => x.post);

  if (related.length === 0) return null;

  return (
    <section aria-labelledby="related-heading" className="page mt-section enter">
      <div className="section-head">
        <h2 id="related-heading" className="t-section text-ink">
          {s.detail_related}
        </h2>
      </div>
      <ol className="mt-6 grid gap-x-gutter gap-y-10 sm:grid-cols-2 xl:grid-cols-4">
        {related.map((post) => (
          <li key={post.id}>
            <StoryCard post={post} lang={lang} level={3} layout="tile" />
          </li>
        ))}
      </ol>
    </section>
  );
}
