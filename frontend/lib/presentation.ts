/**
 * Presentation rules shared by every story surface (lead, cards, rows,
 * related stories, article header). Pure; every input is a field the
 * pipeline really produces.
 */
import { evidenceOf } from "./evidence";
import { topicForCategory, type TopicSlug } from "./topics";
import type { LocalizedThreatPost, ThreatLevel } from "./types";

/**
 * How much room a story gets in a list:
 *
 *   alert    — critical, or exploitation confirmed: the large card with the
 *              illustration, a severity rule and the evidence status.
 *   standard — high and medium: headline, summary and a thumbnail.
 *   brief    — low, or a story that asks for no action: a compact row with a
 *              small thumbnail (a neutral category mark when there is no image).
 *
 * Severity decides first; a confirmed attack lifts any level to `alert`.
 */
export type Treatment = "alert" | "standard" | "brief";

/** Industry, hiring or policy news rather than a threat: the relevance stage
 *  found only a weak security signal. Labelled as such, never hidden. */
export function isIndustryNews(post: Pick<LocalizedThreatPost, "relevance_status">): boolean {
  return post.relevance_status === "needs_review";
}

export function treatmentOf(post: LocalizedThreatPost): Treatment {
  const confirmed = evidenceOf(post).exploitation === "confirmed";
  if (post.threat_level === "Critical" || confirmed) return "alert";
  if (post.threat_level === "Low") return "brief";
  if (post.threat_level === "Medium" && post.actionability_level === "informational") return "brief";
  return "standard";
}

export const SEV_TEXT: Record<ThreatLevel, string> = {
  Critical: "text-sev-critical",
  High: "text-sev-high",
  Medium: "text-sev-medium",
  Low: "text-ink-muted",
};

export const SEV_FILL: Record<ThreatLevel, string> = {
  Critical: "bg-sev-critical",
  High: "bg-sev-high",
  Medium: "bg-sev-medium",
  Low: "bg-sev-low",
};

export const SEV_TINT: Record<ThreatLevel, string> = {
  Critical: "bg-sev-critical-tint",
  High: "bg-sev-high-tint",
  Medium: "bg-sev-medium-tint",
  Low: "bg-sev-low-tint",
};

export const SEV_BORDER: Record<ThreatLevel, string> = {
  Critical: "border-sev-critical",
  High: "border-sev-high",
  Medium: "border-sev-medium",
  Low: "border-sev-low",
};

/** The left rule of an alert card: severity colour on one edge only. */
export const SEV_RULE: Record<ThreatLevel, string> = {
  Critical: "border-l-sev-critical",
  High: "border-l-sev-high",
  Medium: "border-l-sev-medium",
  Low: "border-l-sev-low",
};

export const TOPIC_TEXT: Record<TopicSlug, string> = {
  vulnerabilities: "text-topic-vulnerabilities",
  malware: "text-topic-malware",
  breaches: "text-topic-breaches",
  phishing: "text-topic-phishing",
};

export const TOPIC_BG: Record<TopicSlug, string> = {
  vulnerabilities: "bg-topic-vulnerabilities",
  malware: "bg-topic-malware",
  breaches: "bg-topic-breaches",
  phishing: "bg-topic-phishing",
};

export function topicOf(post: Pick<LocalizedThreatPost, "category">): TopicSlug | null {
  return topicForCategory(post.category);
}

/** CVE identifiers a story names, in order, without duplicates. */
export function cveIds(post: LocalizedThreatPost, lang: "en" | "ua"): string[] {
  const c = post.translations[lang];
  const out: string[] = [];
  for (const r of c?.references ?? []) {
    const m = /\bCVE-\d{4}-\d{4,7}\b/i.exec(r.label || "");
    if (m && !out.includes(m[0].toUpperCase())) out.push(m[0].toUpperCase());
  }
  return out;
}
