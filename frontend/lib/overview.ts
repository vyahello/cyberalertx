/**
 * The week in numbers, for the homepage: briefs by severity, how many have
 * confirmed exploitation, and how many fall in each topic. Pure, server-side;
 * counts only what the pool really contains.
 */
import { exploitationConfirmed } from "./evidence";
import { TOPIC_CATEGORIES, TOPIC_SLUGS, type TopicSlug } from "./topics";
import type { LocalizedThreatPost, ThreatLevel } from "./types";

export interface OverviewCounts {
  total: number;
  byLevel: Record<ThreatLevel, number>;
  exploited: number;
  byTopic: Record<TopicSlug, number>;
}

/** Counts over the last `days` days of the pool. Pure, server-side. */
export function countOverview(
  posts: LocalizedThreatPost[],
  now: number,
  days = 7,
): OverviewCounts {
  const since = now - days * 86_400_000;
  const recent = posts.filter((p) => new Date(p.published_at).getTime() >= since);
  const byLevel = { Critical: 0, High: 0, Medium: 0, Low: 0 } as Record<ThreatLevel, number>;
  const byTopic = Object.fromEntries(TOPIC_SLUGS.map((t) => [t, 0])) as Record<TopicSlug, number>;
  let exploited = 0;
  for (const p of recent) {
    byLevel[p.threat_level] += 1;
    if (exploitationConfirmed(p)) exploited += 1;          // the same status the badges and the filter use
    for (const t of TOPIC_SLUGS) {
      if ((TOPIC_CATEGORIES[t] as readonly string[]).includes(p.category)) byTopic[t] += 1;
    }
  }
  return { total: recent.length, byLevel, exploited, byTopic };
}
