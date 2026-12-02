/**
 * Frontend domain types.
 *
 * Mirrors the backend's `LocalizedThreatPost` shape (see
 * `cyberalertx/api/app.py:_PostService.render`). The cardinal rule:
 *
 *   * **Shared** metadata lives at the top level — `threat_level`,
 *     `category`, `source`, `platforms`, etc. Same regardless of locale.
 *   * **Text** content lives inside `translations[locale]` — title,
 *     summary, the do/don't lists, etc.
 *
 * Locale switching = pick a different key out of `translations`. We
 * never show an item in a locale it doesn't have content for, so
 * "mixed-language" cards are structurally impossible.
 */

export type ThreatLevel = "Critical" | "High" | "Medium" | "Low";

export type ActionabilityLevel =
  | "urgent_action"
  | "recommended_action"
  | "informational";

export type SourceTier = "trusted" | "verified" | "unverified";

export type Locale = "en" | "ua";

export const SUPPORTED_LOCALES: readonly Locale[] = ["en", "ua"] as const;

export const DEFAULT_LOCALE: Locale = "en";

/**
 * Locale → BCP-47 language subtag for the `lang` attribute.
 *
 * Our URL segment for Ukrainian is `ua`, which is a *country* code. The
 * language subtag is `uk`. Emitting `lang="ua"` means assistive technology
 * cannot identify the language: a screen reader falls back to the page
 * default and reads Ukrainian text with an English pronunciation engine —
 * on the locale this product exists to serve.
 *
 * The URL stays `/ua` (that's the audience's own shorthand and changing it
 * would break every existing link); only the markup attribute is corrected.
 * The OG tags already do this properly with `uk_UA`.
 */
export const HTML_LANG: Record<Locale, string> = {
  en: "en",
  ua: "uk",
};

export type Category =
  | "phishing"
  | "ransomware"
  | "vulnerability"
  | "breach"
  | "data leak"
  | "exploit"
  | "zero-day"
  | "malware"
  | "spyware"
  | "scam"
  | "botnet"
  | "social engineering"
  | "other";

export type Audience =
  | "normal_users"
  | "developers"
  | "sysadmins"
  | "enterprise"
  | "mobile_users"
  | "crypto_users";

/** All locale-dependent fields. One of these per available locale per post.
 *
 * Card-tier fields (always present): title, short_summary, why_it_matters,
 * affected_users, what_to_do, what_not_to_do, quick_facts, reading_time.
 *
 * Detail-tier fields (optional): detail_body, references.
 */
/** External reference attached to a threat post (CVE, advisory, etc.).
 *  Rendered only on the detail page, never on feed cards. */
export interface ThreatReference {
  /** "cve" | "advisory" | "vendor" | "cert" | "news" — drives the icon. */
  type: string;
  /** Display label (e.g. "CVE-2026-1234", "CISA AA26-001A"). */
  label: string;
  /** Absolute URL. */
  url: string;
}

export interface LocalizedContent {
  title: string;
  short_summary: string;
  /** Everyday-language one-liner ("what this means for you") for
   *  non-technical readers. Leads the card and detail page. Optional —
   *  empty on posts generated before this field existed, in which case the
   *  UI falls back to `short_summary`. */
  plain_summary?: string;
  why_it_matters: string;
  affected_users: string[];
  what_to_do: string[];
  what_not_to_do: string[];
  quick_facts: string[];
  reading_time_seconds: number;
  /** Multi-paragraph operational analysis for the detail page. Empty
   *  when no expanded body was generated (rule-based path or older
   *  cached posts). */
  detail_body?: string;
  /** External references — CVEs, advisories, vendor blogs, CERT bulletins. */
  references?: ThreatReference[];
  /** 2-3 checks the reader runs THEMSELVES to find out whether this touches
   *  them ("Open Chrome menu > Help > About. Below 126 is affected."). This
   *  is the question a non-expert opens the page to answer. */
  am_i_affected?: string[];
  /** Recovery steps for someone past the point of prevention — they already
   *  clicked the link or installed the package. */
  if_already_affected?: string[];
  /** One plain sentence explaining why the severity badge says what it
   *  says. Without it the badge is an unexplained assertion. */
  severity_reason?: string;
}

/** Hand-written, per-category background. Never LLM-generated, so it's safe
 *  on every post — it explains how this FAMILY of attack works and never
 *  claims incident-specific facts. Carries the explanatory weight for the
 *  ~27% of posts whose item-specific copy came from the rule-based
 *  fallback. Detail page only. */
export interface DetailContext {
  how_it_works?: string;
  who_is_affected?: string;
  attacker_motivation?: string;
  realistic_impact?: string;
}

/** Threat signal bundle (intelligence-layer enrichment, computed at render
 *  time on the backend). Booleans describing the *shape* of the threat —
 *  used by the UI to surface concise indicators ("active exploitation",
 *  "email account risk") and by future personalization to filter without
 *  the user having to think in categories.
 *
 *  Field names match the backend's `ThreatSignals` dataclass byte-for-byte.
 *  All optional so legacy API responses (or test fixtures) that predate
 *  this enrichment still hydrate cleanly. */
export interface ThreatSignals {
  active_exploitation?: boolean;
  credential_theft_risk?: boolean;
  financial_risk?: boolean;
  enterprise_risk?: boolean;
  consumer_risk?: boolean;
  requires_immediate_action?: boolean;
  affects_email_accounts?: boolean;
  steals_sessions?: boolean;
  data_exposure_risk?: boolean;
  malware_delivery?: boolean;
}

/** A threat post with translations for one or more locales. */
/** What the SOURCE establishes (backend `pipeline/evidence.py`), kept apart
 *  from severity (potential impact) and action priority. Codes only; the UI
 *  localizes them, so both editions always state the same facts. */
export type ExploitationStatus = "confirmed" | "attacks_observed" | "suspected" | "not_reported";
export type CampaignStatus = "active" | "declined" | "disrupted" | "unknown" | "";
export type CompromiseStatus = "confirmed" | "not_confirmed" | "";
export type UnknownCode =
  | "exposure_unconfirmed"
  | "exploitation_unconfirmed"
  | "scope_undisclosed"
  | "timeline_undisclosed"
  | "attribution_unconfirmed"
  | "campaign_end_unconfirmed";

export interface ThreatEvidence {
  exploitation: ExploitationStatus;
  campaign: CampaignStatus;
  compromise: CompromiseStatus;
  sponsored: boolean;
  sponsor: string;
  unknowns: UnknownCode[];
  /** The vendor no longer fixes the product (absent on older API builds). */
  lifecycle?: "end_of_support" | "";
}

/** Another article in the same feed response about the same event (API `event_peers`). */
export interface EventPeer {
  id: string;
  source: string;
  published_at: string;
}

export interface LocalizedThreatPost {
  id: string;
  /** {CVE ID: record page} for the CVE ids this post may link (named in the
   *  source and verified to have a public record). Others are shown unlinked. */
  cve_links?: Record<string, string>;
  source: string;
  source_url: string;
  source_tier: SourceTier;
  source_credibility_score: number;
  published_at: string; // ISO 8601
  threat_level: ThreatLevel;
  category: Category;
  affected_platforms: string[];
  audience_targets: Audience[];
  actionability_level: ActionabilityLevel;
  actionability_score: number;
  emotional_weight: number;
  /** Language of the original article body — the canonical "which audience
   *  does this item belong to" signal. The metadata layer (why_it_matters,
   *  what_to_do, etc.) can be rendered in either locale via the rule-based
   *  generator, but the title/summary stay in the source language. Feeds
   *  filter on this so each locale page presents a single-language reading
   *  experience. */
  source_language: Locale;
  /** Locales this post has content for. With locale-aware rule-based
   *  rendering, this is currently always both `en` and `uk`. Kept on the
   *  shape because deep-link routes (`/uk/threat/{id}`) still consult it
   *  to fall back to the "not available in this locale" state. */
  available_locales: Locale[];
  /** Locale → text content. Partial because not every post is multilingual. */
  translations: Partial<Record<Locale, LocalizedContent>>;
  /** Single-article answer only (`/posts/{id}`): per served edition, whether
   *  it is a reviewed AI render (indexable, in the sitemap) or the
   *  rule-based template shown until the AI render exists. OPEN_ISSUES O88. */
  editions?: Partial<Record<Locale, { generated_by: string; indexable: boolean; reason: string }>>;
  /** Single-article answer only: hash of the whole answer. The article page
   *  writes it into its head and its body (lib/article.ts, O89). */
  revision?: string;
  // ----- intelligence-layer enrichment (optional for back-compat) -----
  /** Boolean signals describing the threat's shape — see `ThreatSignals`. */
  signals?: ThreatSignals;
  /** Evidence status from the source reporting (absent on older API builds). */
  evidence?: ThreatEvidence;
  /** The feed's author line: a reporter, or "Sponsored by …". */
  source_byline?: string;
  /** One-line "does this affect me?" label, per locale. */
  who_should_care?: Partial<Record<Locale, string>>;
  /** Ranked list of realistic-impact labels ("Account takeover",
   *  "Credential compromise"), per locale, capped at ~3 entries. */
  potential_impact?: Partial<Record<Locale, string[]>>;
  /** Names of OTHER trusted sources reporting the same story.
   *  Empty for single-source items. */
  corroborating_sources?: string[];
  /** How many outlets covered this story, counting the one being shown.
   *  1 means single-source. Produced by the backend's story clustering
   *  (see `cyberalertx/pipeline/dedup.py`), which collapses the same news
   *  from different outlets into one post instead of several. */
  story_source_count?: number;
  /** Other articles in the same feed response that report the same event
   *  (separate stories the clustering kept apart, e.g. two outlets on one
   *  Drupal flaw). The front page shows the event once; cards count them
   *  as further outlets. Feed responses only. */
  event_peers?: EventPeer[];
  /** Relevance verdict: "needs_review" marks a weak security signal (industry,
   *  hiring, policy news), labelled "Industry & policy" in lists. */
  relevance_status?: string;
  /** The other articles in this story's cluster — original reporting from
   *  each outlet that covered it. Detail pages only; the feed never
   *  carries this. */
  story_coverage?: StoryCoverage[];
  /** Per-category background paragraphs, keyed by locale. */
  detail_context?: Partial<Record<Locale, DetailContext>>;
  /** Media Engine assets (cyberalertx/media). Present only when an editorial
   *  illustration exists and is validated; branded cards need no field. */
  media?: {
    /** The English (or shared) illustration, for readers of a single image. */
    illustration?: Illustration;
    /** Each edition's own image: UA labels on the UA image; `null` = this
     *  edition has none yet (never another edition's words). Read with
     *  `editionIllustration` (lib/illustration.ts). */
    illustrations?: Partial<Record<Locale, Illustration | null>>;
  };
}

/** A validated editorial illustration (cyberalertx/media). */
export interface Illustration {
  asset_id: string;
  width: number;
  height: number;
  alt: Partial<Record<Locale, string>>;
  generated: true;
  /** Credit line of a verified library photograph (media/v4/library). */
  credit?: Partial<Record<Locale, string>>;
}

/** One outlet's original article about a story we've collapsed. */
export interface StoryCoverage {
  source: string;
  url: string;
  title: string;
  /** The article's language ("en" | "ua"); the edition shows headlines only in its own. */
  language?: Locale;
  published_at: string;
}

/** Filter state. All arrays act as "any of" filters. */
export interface FilterState {
  threat_levels: ThreatLevel[];
  categories: Category[];
  platforms: string[];
  audiences: Audience[];
  actionability: ActionabilityLevel[];
  /** Only stories the pipeline flagged as exploited in attacks. */
  exploited_only: boolean;
  query: string;
}

export const EMPTY_FILTERS: FilterState = {
  threat_levels: [],
  categories: [],
  platforms: [],
  audiences: [],
  actionability: [],
  exploited_only: false,
  query: "",
};

// ----------------------- helpers --------------------------------------

/** Type guard for locale strings (used to validate URL params). */
export function isLocale(x: string | undefined): x is Locale {
  return x === "en" || x === "ua";
}

/** Pick a post's content for a locale, or return null if absent. */
export function contentFor(
  post: LocalizedThreatPost,
  locale: Locale,
): LocalizedContent | null {
  return post.translations[locale] ?? null;
}

/** Posts the user can actually see in the active locale.
 *
 *  Defensive: tolerates malformed items (`available_locales` undefined or
 *  not an array) by treating them as "not available in this locale" rather
 *  than crashing the page render. The backend contract guarantees the
 *  field, but a build that races a backend restart can momentarily ship
 *  stale shapes — we'd rather degrade gracefully. */
export function postsAvailableIn(
  posts: LocalizedThreatPost[],
  locale: Locale,
): LocalizedThreatPost[] {
  return posts.filter(
    (p) => Array.isArray(p?.available_locales) && p.available_locales.includes(locale),
  );
}
