import type {
  ActionabilityLevel,
  Audience,
  CampaignStatus,
  Category,
  CompromiseStatus,
  ExploitationStatus,
  Locale,
  SourceTier,
  ThreatLevel,
  UnknownCode,
} from "./types";
import type { TopicSlug } from "./topics";

/**
 * Interface copy for both editions.
 *
 * Two locales, one table each. The Ukrainian table is written for Ukrainian
 * readers, not translated line by line from the English one, following
 * docs/editorial/UKRAINIAN_STYLE_GUIDE.md (sentence case, «» quotes,
 * apostrophe ʼ, no calques). Every counted Ukrainian string goes through
 * `plural3`.
 */

type TopicCopy = {
  /** Page title (h1) and footer label. */
  name: string;
  /** Short label for the header navigation. */
  nav: string;
  /** One sentence under the h1 and the meta description. */
  description: string;
};

type StringTable = {
  brand: string;
  skip_to_content: string;

  // Navigation
  nav_label: string;
  nav_latest: string;
  menu_open: string;
  menu_close: string;
  nav_menu_open: string;
  nav_menu_close: string;
  language_label: string;
  telegram: string;

  // Masthead (home)
  edition_title: string;
  edition_standfirst: string;
  edition_latest: string;
  edition_count: (n: number) => string;

  // Lead story
  lead_read: string;
  lead_original: (source: string) => string;
  /** Other outlets that reported the same event (front page). */
  lead_also_reported: string;
  /** Kicker for industry, hiring and policy news (not a threat). */
  kicker_industry: string;
  /** Distinct outlets in the current edition. */
  edition_sources: (n: number) => string;
  severity_reason: (level: string) => string;

  // Overview (home)
  overview_heading: string;
  overview_total: (n: number) => string;
  overview_by_severity: string;
  overview_exploited: string;
  overview_by_topic: string;
  overview_show: (label: string, n: number) => string;

  // Sections
  section_priority: string;
  section_feed: string;
  feed_count: (shown: number, total: number) => string;

  // Filters
  filters_title: string;
  filters_button: string;
  filters_apply: (n: number) => string;
  filters_reset: string;
  filters_active: (n: number) => string;
  filter_search: string;
  filter_search_placeholder: string;
  filter_severity: string;
  filter_category: string;
  filter_platform: string;
  filter_audience: string;
  filter_actionability: string;
  preset_label: string;
  preset_all: string;
  preset_critical: string;
  preset_exploited: string;
  preset_everyday: string;
  preset_it: string;
  preset_developers: string;
  preset_mobile: string;

  // Field marks
  mark_severity: string;
  mark_status: string;
  mark_exploited: string;
  mark_affects: string;
  mark_for: string;
  mark_source: string;
  mark_published: string;
  mark_reading: string;
  mark_more_outlets: (n: number) => string;
  mark_trust: Record<SourceTier, string>;

  // Method (home)
  method_heading: string;
  method_body: string;
  method_sources: string;
  method_sources_value: (n: number) => string;
  method_editions: string;
  method_cadence: string;
  method_cadence_value: string;
  method_outlets_heading: string;

  // Footer
  footer_sections: string;
  footer_editions: string;
  footer_follow: string;
  footer_contact: string;
  footer_note: string;
  footer_rights: string;

  // Follow (header, menu, footer, homepage band)
  follow_short: Record<"telegram" | "threads" | "rss", string>;
  follow_name: Record<"telegram" | "threads" | "rss", string>;
  new_tab: string;
  follow_band_heading: string;
  follow_band_body: string;
  /** The follow prompt at the end of every article (placement `article`). */
  article_follow_heading: string;
  article_follow_body: string;
  follow_other_edition: string;
  /** Visible labels of the homepage follow band (no handles, no URLs). */
  follow_band_labels: Record<"telegram" | "threads" | "rss", string>;
  /**
   * The one visible name of each follow channel wherever it is listed with an
   * icon: the mobile menu and the footer's Follow column. Platform names only,
   * never an account handle, a t.me address or a feed path; the hrefs carry those.
   */
  follow_labels: Record<"telegram" | "threads" | "rss", string>;
  edition_names: Record<Locale, string>;

  // Home v2
  lead_kicker: string;
  home_topics_heading: string;
  topic_week: (n: number) => string;
  priority_all: string;

  // Article v2
  detail_glance: string;
  detail_contents: string;
  detail_technical: string;
  detail_cves: string;
  cve_unpublished: string;
  /** A coverage link whose article is in another language (its headline is not shown). */
  coverage_language: Record<Locale, string>;
  detail_advisories: string;
  detail_read_original: string;

  // Article
  breadcrumb_label: string;
  detail_what_happened: string;
  detail_why: string;
  detail_affected: string;
  detail_who_affected: string;
  detail_checks_hint: string;
  detail_what_to_do: string;
  detail_avoid: string;
  detail_already: string;
  detail_key_facts: string;
  detail_sources: string;
  detail_original: string;
  detail_coverage: string;
  detail_references: string;
  detail_related: string;
  detail_jump_actions: string;
  detail_provenance: (source: string) => string;
  detail_not_available_in_locale: string;
  detail_not_available_hint: string;
  detail_not_found_title: string;
  detail_not_found_hint: string;
  detail_back_home: string;
  /** Labelled link to the same story in another edition (missing-locale 404). */
  detail_read_in: Record<Locale, string>;
  /** Language switcher: tooltip on an edition this story has no page in. */
  language_unavailable: Record<Locale, string>;
  page_not_found_title: string;
  page_not_found_hint: string;

  context_heading: string;
  context_how_it_works: string;
  context_who_is_affected: string;
  context_attacker_motivation: string;
  context_realistic_impact: string;

  // Share + feedback
  share_label: string;
  share_copy: string;
  share_copied: string;
  share_native: string;
  feedback_prompt: string;
  feedback_yes: string;
  feedback_no: string;
  feedback_thanks: string;
  feedback_follow_up: string;
  feedback_thanks_reason: string;
  feedback_reason_too_vague: string;
  feedback_reason_too_technical: string;
  feedback_reason_incorrect: string;
  feedback_reason_not_relevant: string;

  // Empty / error states
  empty_feed: string;
  empty_filter_hint: string;
  empty_backend_updating: string;
  empty_no_data_hint: string;
  empty_locale_unavailable: string;

  // Labels
  level: Record<ThreatLevel, string>;
  actionability: Record<ActionabilityLevel, string>;
  category: Record<Category, string>;
  audience: Record<Audience, string>;
  topic: Record<TopicSlug, TopicCopy>;

  // Time
  published_relative: (iso: string) => string;
  published_absolute: (iso: string) => string;
  edition_date: (date: Date) => string;
  reading_time: (seconds: number) => string;

  // Metadata
  meta_title: string;
  meta_description: string;
  mark_campaign: string;
  status_exploitation: Record<ExploitationStatus, string>;
  status_campaign: Record<Exclude<CampaignStatus, "">, string>;
  status_end_of_support: string;
  status_compromise: Record<Exclude<CompromiseStatus, "">, string>;
  detail_unknowns: string;
  detail_unknowns_hint: string;
  unknown: Record<UnknownCode, string>;
  detail_byline: string;
  detail_sponsored: (sponsor: string) => string;
  report_prompt: string;
  report_factual: string;
  report_outdated: string;
  report_translation: string;
  report_thanks: string;
};

// ---------------------------------------------------------------- helpers

/** Ukrainian has three plural forms; 11–14 always take the many-form. */
function plural3(n: number, one: string, few: string, many: string): string {
  const mod100 = Math.abs(n) % 100;
  if (mod100 >= 11 && mod100 <= 14) return many;
  switch (Math.abs(n) % 10) {
    case 1:
      return one;
    case 2:
    case 3:
    case 4:
      return few;
    default:
      return many;
  }
}

/** Kyiv time for the Ukrainian edition, UTC for the English one: one
 *  explicit zone per edition so server and client render the same date. */
const ZONE: Record<Locale, string> = { en: "UTC", ua: "Europe/Kyiv" };

/**
 * Today / yesterday read relative ("2 h ago"); anything older shows the
 * date, so a reader can judge staleness without arithmetic.
 */
function formatRelative(iso: string, lang: Locale): string {
  const then = new Date(iso);
  if (!Number.isFinite(then.getTime())) return "";
  const diffMs = Math.max(0, Date.now() - then.getTime());
  const min = Math.floor(diffMs / 60_000);
  const hours = diffMs / 3_600_000;
  if (lang === "ua") {
    if (min < 1) return "щойно";
    if (min < 60) return `${min} хв тому`;
    if (hours < 24) return `${Math.round(hours)} год тому`;
    if (hours < 48) return "учора";
    return new Intl.DateTimeFormat("uk-UA", {
      day: "numeric",
      month: "long",
      timeZone: ZONE.ua,
    }).format(then);
  }
  if (min < 1) return "just now";
  if (min < 60) return `${min} min ago`;
  if (hours < 24) return `${Math.round(hours)} h ago`;
  if (hours < 48) return "yesterday";
  return new Intl.DateTimeFormat("en-GB", {
    day: "numeric",
    month: "short",
    timeZone: ZONE.en,
  }).format(then);
}

function formatAbsolute(iso: string, lang: Locale): string {
  const then = new Date(iso);
  if (!Number.isFinite(then.getTime())) return "";
  if (lang === "ua") {
    return new Intl.DateTimeFormat("uk-UA", {
      day: "numeric",
      month: "long",
      year: "numeric",
      hour: "2-digit",
      minute: "2-digit",
      timeZone: ZONE.ua,
    }).format(then);
  }
  return (
    new Intl.DateTimeFormat("en-GB", {
      day: "numeric",
      month: "long",
      year: "numeric",
      hour: "2-digit",
      minute: "2-digit",
      timeZone: ZONE.en,
    }).format(then) + " UTC"
  );
}

function formatEditionDate(date: Date, lang: Locale): string {
  return new Intl.DateTimeFormat(lang === "ua" ? "uk-UA" : "en-GB", {
    weekday: "long",
    day: "numeric",
    month: "long",
    year: "numeric",
    timeZone: ZONE[lang],
  }).format(date);
}

function formatReadingTime(total: number, lang: Locale): string {
  const minutes = Math.max(1, Math.round(total / 60));
  return lang === "ua" ? `${minutes} хв читання` : `${minutes} min read`;
}

// ---------------------------------------------------------------- English

const EN: StringTable = {
  brand: "CyberAlertX",
  skip_to_content: "Skip to content",

  nav_label: "Sections",
  nav_latest: "Latest",
  menu_open: "Menu",
  menu_close: "Close",
  nav_menu_open: "Open navigation menu",
  nav_menu_close: "Close navigation menu",
  language_label: "Language",
  telegram: "Telegram",

  edition_title: "Cyber threat briefing",
  edition_standfirst: "Cyberattacks, vulnerabilities, malware and data breaches — what happened, who is affected and what to do.",
  edition_latest: "Latest brief",
  edition_count: (n) => (n === 1 ? "1 brief in this edition" : `${n} briefs in this edition`),
  edition_sources: (n) => (n === 1 ? "1 source" : `${n} sources`),

  lead_read: "Read the brief",
  lead_original: (source) => `Original report: ${source}`,
  lead_also_reported: "Also reported by",
  kicker_industry: "Industry & policy",
  severity_reason: (level) => `Why ${level.toLowerCase()}`,

  overview_heading: "Published in the last 7 days",
  overview_total: (n) => (n === 1 ? "1 brief" : `${n} briefs`),
  overview_by_severity: "By severity",
  overview_exploited: "Exploitation confirmed",
  overview_by_topic: "By topic",
  overview_show: (label, n) => `Show ${n} ${label.toLowerCase()} ${n === 1 ? "brief" : "briefs"}`,

  section_priority: "Other significant stories",
  section_feed: "Every brief, newest first",
  feed_count: (shown, total) => (shown === total ? `${total} briefs` : `${shown} of ${total} briefs`),

  filters_title: "Narrow the feed",
  filters_button: "Filter",
  filters_apply: (n) => (n === 1 ? "Show 1 brief" : `Show ${n} briefs`),
  filters_reset: "Clear all",
  filters_active: (n) => (n === 1 ? "1 filter on" : `${n} filters on`),
  filter_search: "Search briefs",
  filter_search_placeholder: "Product, CVE, company…",
  filter_severity: "Severity",
  filter_category: "Topic",
  filter_platform: "Platform",
  filter_audience: "Who it's for",
  filter_actionability: "Action needed",
  preset_label: "Quick views",
  preset_all: "Everything",
  preset_critical: "Critical and high",
  preset_exploited: "Exploitation confirmed",
  preset_everyday: "Private users",
  preset_it: "IT and security teams",
  preset_developers: "Developers",
  preset_mobile: "Phones",

  mark_severity: "Severity",
  mark_status: "Evidence",
  mark_exploited: "Exploitation confirmed",
  mark_affects: "Affects",
  mark_for: "Who should care",
  mark_source: "Reported by",
  mark_published: "Published",
  mark_reading: "Length",
  mark_more_outlets: (n) => (n === 1 ? "+1 outlet" : `+${n} outlets`),
  mark_trust: {
    trusted: "trusted outlet",
    verified: "verified outlet",
    unverified: "unverified outlet",
  },

  method_heading: "How CyberAlertX works",
  method_body: "We monitor specialist security media and official cybersecurity notices, match reports about the same event and rate the threat level against the same criteria every time. Each brief explains what happened and who it affects, keeps confirmed facts apart from claims and notes what is still unknown. Every brief links to its sources.",
  method_sources: "Sources in this edition",
  method_sources_value: (n) => `${n}`,
  method_editions: "Languages",
  method_cadence: "Update frequency",
  method_cadence_value: "Sources every 30 min, briefs hourly",
  method_outlets_heading: "Reporting in this edition",

  footer_sections: "Sections",
  footer_editions: "Editions",
  footer_follow: "Follow",
  footer_contact: "Contact",
  footer_note: "CyberAlertX tracks cyberattacks, vulnerabilities, malware and data breaches. Every brief links to the reporting behind it.",
  footer_rights: "© 2026 CyberAlertX",

  follow_short: { telegram: "Telegram", threads: "Threads", rss: "RSS" },
  follow_name: {
    telegram: "CyberAlertX on Telegram",
    threads: "CyberAlertX on Threads",
    rss: "RSS feed",
  },
  new_tab: "opens in a new tab",
  follow_band_heading: "Follow CyberAlertX",
  follow_band_body: "Daily briefings on Telegram and Threads. The RSS feed includes every article.",
  article_follow_heading: "Don't miss the next threat",
  article_follow_body: "We post the threats that matter on Telegram and Threads, each with a link to its source.",
  follow_band_labels: { telegram: "Telegram", threads: "Threads", rss: "RSS feed" },
  follow_labels: { telegram: "Telegram", threads: "Threads", rss: "RSS feed" },
  follow_other_edition: "Ukrainian edition",
  edition_names: { en: "English", ua: "Українська" },

  lead_kicker: "Top story",
  home_topics_heading: "Browse by topic",
  topic_week: (n) => (n === 1 ? "1 brief in 7 days" : `${n} briefs in 7 days`),
  priority_all: "All briefs",

  detail_glance: "At a glance",
  detail_contents: "On this page",
  detail_technical: "Technical details",
  detail_cves: "CVE identifiers",
  cve_unpublished: "No public CVE record has been published for an unlinked identifier yet.",
  coverage_language: { en: "in English", ua: "in Ukrainian" },
  detail_advisories: "Advisories and links",
  detail_read_original: "Read the original report",

  breadcrumb_label: "Breadcrumb",
  detail_what_happened: "What happened",
  detail_why: "Why it matters",
  detail_affected: "Who is affected",
  detail_who_affected: "Affected groups",
  detail_checks_hint: "How to check",
  detail_what_to_do: "What to do",
  detail_avoid: "What to avoid",
  detail_already: "If you're already affected",
  detail_key_facts: "Key details",
  detail_sources: "Sources",
  detail_original: "Original report",
  detail_coverage: "Also covered by",
  detail_references: "Advisories and identifiers",
  detail_related: "More on this topic",
  detail_jump_actions: "What to do",
  detail_provenance: (source) => `Source: ${source}. Read the original report for full context.`,
  detail_not_available_in_locale: "This brief isn't available in English.",
  detail_not_available_hint:
    "Stories from Ukrainian outlets are published in the Ukrainian edition only. You can read it there.",
  detail_not_found_title: "Brief not found",
  detail_not_found_hint: "It may have been merged into another story or removed.",
  detail_back_home: "Back to the briefing",
  detail_read_in: { en: "Read it in English", ua: "Read it in Ukrainian" },
  language_unavailable: { en: "Not available in English", ua: "Not available in Ukrainian" },
  page_not_found_title: "Page not found",
  page_not_found_hint: "The address may be mistyped, or the page has moved.",
  context_heading: "Background: this kind of attack",
  context_how_it_works: "How it works",
  context_who_is_affected: "Who is usually affected",
  context_attacker_motivation: "Why attackers do it",
  context_realistic_impact: "What actually happens",

  share_label: "Share",
  share_copy: "Copy link",
  share_copied: "Link copied",
  share_native: "More options",
  feedback_prompt: "Was this brief useful?",
  feedback_yes: "Yes",
  feedback_no: "No",
  feedback_thanks: "Thanks for telling us.",
  feedback_follow_up: "Thanks. What was wrong with it?",
  feedback_thanks_reason: "Thanks, that helps us fix it.",
  feedback_reason_too_vague: "Too vague",
  feedback_reason_too_technical: "Too technical",
  feedback_reason_incorrect: "Something is wrong",
  feedback_reason_not_relevant: "Not relevant to me",

  empty_feed: "No briefs match these filters.",
  empty_filter_hint: "Try another quick view or clear the filters.",
  empty_backend_updating: "The brief is updating.",
  empty_no_data_hint: "New stories appear here within the hour. Refresh in a moment.",
  empty_locale_unavailable: "This story isn't available in this edition yet.",

  level: { Critical: "Critical", High: "High", Medium: "Medium", Low: "Low" },
  actionability: {
    urgent_action: "Act now",
    recommended_action: "Action recommended",
    informational: "For awareness",
  },
  category: {
    phishing: "Phishing",
    ransomware: "Ransomware",
    vulnerability: "Vulnerability",
    breach: "Data breach",
    "data leak": "Data leak",
    exploit: "Exploited vulnerability",
    "zero-day": "Zero-day",
    malware: "Malware",
    spyware: "Spyware",
    scam: "Scam",
    botnet: "Botnet",
    "social engineering": "Social engineering",
    other: "Other",
  },
  audience: {
    normal_users: "Private users",
    developers: "Developers",
    sysadmins: "System administrators",
    enterprise: "Organisations and IT teams",
    mobile_users: "Phone users",
    crypto_users: "Crypto holders",
  },
  topic: {
    vulnerabilities: {
      name: "Vulnerabilities",
      nav: "Vulnerabilities",
      description:
        "Security flaws in software and devices, which ones attackers are already exploiting, and the patches that close them.",
    },
    malware: {
      name: "Malware and ransomware",
      nav: "Malware",
      description:
        "Ransomware, spyware, botnets and other malicious software: who is behind them, how they spread and how to recover.",
    },
    breaches: {
      name: "Data breaches",
      nav: "Breaches",
      description:
        "Break-ins and leaks that exposed personal or company data, what was taken and what the people affected should do.",
    },
    phishing: {
      name: "Phishing and scams",
      nav: "Scams",
      description:
        "Fake messages, lookalike sites and social-engineering schemes, and how to recognise them before you click.",
    },
  },

  published_relative: (iso) => formatRelative(iso, "en"),
  published_absolute: (iso) => formatAbsolute(iso, "en"),
  edition_date: (d) => formatEditionDate(d, "en"),
  reading_time: (s) => formatReadingTime(s, "en"),

  meta_title: "CyberAlertX — Cyber threat brief",
  meta_description:
    "Which vulnerabilities are being exploited, which breaches matter and what to do about them. Short, sourced cybersecurity briefs, updated hourly.",
  mark_campaign: "Campaign",
  status_exploitation: {
    confirmed: "Exploitation confirmed",
    attacks_observed: "Attacks observed",
    suspected: "Suspicious activity reported",
    not_reported: "No exploitation reported",
  },
  status_campaign: {
    active: "Campaign active",
    declined: "Activity appears to have declined",
    disrupted: "Attack infrastructure taken down",
    unknown: "Campaign status unknown",
  },
  status_end_of_support: "End of support",
  status_compromise: {
    confirmed: "Data exposure confirmed",
    not_confirmed: "Data exposure not confirmed",
  },
  detail_unknowns: "What is not yet known",
  detail_unknowns_hint: "Not established by the reporting this brief is based on.",
  unknown: {
    exposure_unconfirmed: "Whether any data was exposed has not been confirmed.",
    exploitation_unconfirmed: "The reporting does not say whether the flaw is being exploited.",
    scope_undisclosed: "The affected systems and the scope of the incident have not been disclosed.",
    timeline_undisclosed: "When the activity took place has not been disclosed.",
    attribution_unconfirmed: "No group has been publicly identified as responsible.",
    campaign_end_unconfirmed:
      "Activity has slowed or infrastructure was taken down, but that does not confirm the campaign has ended.",
  },
  detail_byline: "Author",
  detail_sponsored: (sponsor) =>
    sponsor
      ? `Sponsored content: the original article was written and paid for by ${sponsor}, whose research it reports.`
      : "Sponsored content: the original article was paid for by the company whose research it reports.",
  report_prompt: "Report a problem with this brief",
  report_factual: "Factual error",
  report_outdated: "Outdated information",
  report_translation: "Translation problem",
  report_thanks: "Thank you. We will check it.",
};

// ---------------------------------------------------------------- Ukrainian

const UK: StringTable = {
  brand: "CyberAlertX",
  skip_to_content: "Перейти до основного вмісту",

  nav_label: "Розділи",
  nav_latest: "Головне",
  menu_open: "Меню",
  menu_close: "Закрити",
  nav_menu_open: "Відкрити меню навігації",
  nav_menu_close: "Закрити меню навігації",
  language_label: "Мова",
  telegram: "Telegram",

  edition_title: "Огляд кіберзагроз",
  edition_standfirst: "Кібератаки, вразливості, шкідливе ПЗ та витоки даних: що сталося, кого це стосується і як діяти.",
  edition_latest: "Останній матеріал",
  edition_count: (n) =>
    `${n} ${plural3(n, "матеріал", "матеріали", "матеріалів")} у цьому випуску`,
  edition_sources: (n) => `${n} ${plural3(n, "джерело", "джерела", "джерел")}`,

  lead_read: "Читати матеріал",
  lead_original: (source) => `Першоджерело: ${source}`,
  lead_also_reported: "Також писали",
  kicker_industry: "Галузь і політика",
  severity_reason: (level) => `Чому рівень «${level.toLowerCase()}»`,

  overview_heading: "Опубліковано за 7 днів",
  overview_total: (n) => `${n} ${plural3(n, "матеріал", "матеріали", "матеріалів")}`,
  overview_by_severity: "За рівнем загрози",
  overview_exploited: "Експлуатацію підтверджено",
  overview_by_topic: "За темою",
  overview_show: (label, n) =>
    `Показати ${n} ${plural3(n, "матеріал", "матеріали", "матеріалів")} рівня «${label.toLowerCase()}»`,

  section_priority: "Інші важливі кіберподії",
  section_feed: "Усі матеріали, від найновіших",
  feed_count: (shown, total) =>
    shown === total
      ? `${total} ${plural3(total, "матеріал", "матеріали", "матеріалів")}`
      : `${shown} з ${total}`,

  filters_title: "Звузити стрічку",
  filters_button: "Фільтри",
  filters_apply: (n) => `Показати ${n} ${plural3(n, "матеріал", "матеріали", "матеріалів")}`,
  filters_reset: "Скинути все",
  filters_active: (n) => `${n} ${plural3(n, "фільтр", "фільтри", "фільтрів")}`,
  filter_search: "Пошук",
  filter_search_placeholder: "Продукт, CVE, компанія…",
  filter_severity: "Рівень загрози",
  filter_category: "Тема",
  filter_platform: "Платформа",
  filter_audience: "Для кого",
  filter_actionability: "Чи потрібні дії",
  preset_label: "Швидкі добірки",
  preset_all: "Усе",
  preset_critical: "Критичні й високі",
  preset_exploited: "Експлуатацію підтверджено",
  preset_everyday: "Приватним користувачам",
  preset_it: "ІТ та безпековим командам",
  preset_developers: "Розробникам",
  preset_mobile: "Смартфони",

  mark_severity: "Рівень загрози",
  mark_status: "Що відомо",
  mark_exploited: "Експлуатацію підтверджено",
  mark_affects: "Зачіпає",
  mark_for: "Кого стосується",
  mark_source: "Повідомляє",
  mark_published: "Опубліковано",
  mark_reading: "Обсяг",
  mark_more_outlets: (n) => `+${n} ${plural3(n, "видання", "видання", "видань")}`,
  mark_trust: {
    trusted: "надійне видання",
    verified: "перевірене видання",
    unverified: "неперевірене видання",
  },

  method_heading: "Як працює CyberAlertX",
  method_body: "Ми відстежуємо профільні медіа та офіційні повідомлення з кібербезпеки, зіставляємо публікації про одну подію й оцінюємо рівень загрози за єдиними критеріями. У кожному матеріалі пояснюємо, що сталося й кого це стосується, відокремлюємо підтверджені факти від заяв та позначаємо, що ще залишається невідомим. Усі матеріали містять посилання на джерела.",
  method_sources: "Джерел у випуску",
  method_sources_value: (n) => `${n}`,
  method_editions: "Мови",
  method_cadence: "Частота оновлення",
  method_cadence_value: "Джерела щопівгодини, матеріали щогодини",
  method_outlets_heading: "Звідки новини в цьому випуску",

  footer_sections: "Розділи",
  footer_editions: "Редакції",
  footer_follow: "Стежити",
  footer_contact: "Звʼязок",
  footer_note: "CyberAlertX відстежує кібератаки, вразливості, шкідливе ПЗ та витоки даних. Кожен матеріал містить посилання на джерела, на яких він ґрунтується.",
  footer_rights: "© 2026 CyberAlertX",

  follow_short: { telegram: "Telegram", threads: "Threads", rss: "RSS" },
  follow_name: {
    telegram: "CyberAlertX у Telegram",
    threads: "CyberAlertX у Threads",
    rss: "RSS-стрічка",
  },
  new_tab: "відкриється в новій вкладці",
  follow_band_heading: "Стежте за CyberAlertX",
  follow_band_body: "Щоденні добірки публікуємо в Telegram і Threads. У RSS доступні всі матеріали.",
  article_follow_heading: "Не пропустіть наступну загрозу",
  article_follow_body: "Важливі загрози публікуємо в Telegram і Threads, кожну з посиланням на джерело.",
  follow_band_labels: { telegram: "Telegram-канал", threads: "Threads", rss: "RSS-стрічка" },
  follow_labels: { telegram: "Telegram", threads: "Threads", rss: "RSS-стрічка" },
  follow_other_edition: "Англійська редакція",
  edition_names: { en: "English", ua: "Українська" },

  lead_kicker: "Головна подія",
  home_topics_heading: "Розділи",
  topic_week: (n) => `${n} ${plural3(n, "матеріал", "матеріали", "матеріалів")} за 7 днів`,
  priority_all: "Усі матеріали",

  detail_glance: "Коротко",
  detail_contents: "На цій сторінці",
  detail_technical: "Технічні деталі",
  detail_cves: "Ідентифікатори CVE",
  cve_unpublished: "Для ідентифікатора без посилання публічний запис CVE ще не опубліковано.",
  coverage_language: { en: "англійською", ua: "українською" },
  detail_advisories: "Бюлетені й посилання",
  detail_read_original: "Читати першоджерело",

  breadcrumb_label: "Навігаційний ланцюжок",
  detail_what_happened: "Що сталося",
  detail_why: "Чому це важливо",
  detail_affected: "Кого це стосується",
  detail_who_affected: "Під загрозою",
  detail_checks_hint: "Як перевірити",
  detail_what_to_do: "Що робити",
  detail_avoid: "Чого не робити",
  detail_already: "Якщо ви вже постраждали",
  detail_key_facts: "Ключові деталі",
  detail_sources: "Джерела",
  detail_original: "Першоджерело",
  detail_coverage: "Також писали",
  detail_references: "Бюлетені та ідентифікатори",
  detail_related: "Більше на цю тему",
  detail_jump_actions: "Що робити",
  detail_provenance: (source) => `Джерело: ${source}. В оригінальній публікації — повний контекст і подробиці.`,
  detail_not_available_in_locale: "Цей матеріал недоступний українською.",
  detail_not_available_hint:
    "Ми не публікуємо частково перекладених матеріалів. Його можна прочитати англійською.",
  detail_not_found_title: "Матеріал не знайдено",
  detail_not_found_hint: "Можливо, його обʼєднали з іншою новиною або вилучили.",
  detail_back_home: "До огляду кіберзагроз",
  detail_read_in: { en: "Читати англійською", ua: "Читати українською" },
  language_unavailable: { en: "Недоступно англійською", ua: "Недоступно українською" },
  page_not_found_title: "Сторінку не знайдено",
  page_not_found_hint: "Можливо, адресу введено з помилкою або сторінку перенесено.",
  context_heading: "Контекст: такі атаки загалом",
  context_how_it_works: "Як це працює",
  context_who_is_affected: "Кого зачіпає найчастіше",
  context_attacker_motivation: "Навіщо це зловмисникам",
  context_realistic_impact: "Що відбувається насправді",

  share_label: "Поділитися",
  share_copy: "Скопіювати посилання",
  share_copied: "Посилання скопійовано",
  share_native: "Інші способи",
  feedback_prompt: "Чи був цей матеріал корисним?",
  feedback_yes: "Так",
  feedback_no: "Ні",
  feedback_thanks: "Дякуємо за відгук.",
  feedback_follow_up: "Дякуємо. Що з ним не так?",
  feedback_thanks_reason: "Дякуємо, це допоможе нам виправити матеріал.",
  feedback_reason_too_vague: "Надто загально",
  feedback_reason_too_technical: "Надто технічно",
  feedback_reason_incorrect: "Є помилка",
  feedback_reason_not_relevant: "Мене не стосується",

  empty_feed: "Немає матеріалів за цими фільтрами.",
  empty_filter_hint: "Спробуйте іншу добірку або скиньте фільтри.",
  empty_backend_updating: "Огляд оновлюється.",
  empty_no_data_hint: "Нові матеріали зʼявляться тут протягом години. Оновіть сторінку трохи згодом.",
  empty_locale_unavailable: "Цього матеріалу ще немає в цій редакції.",

  level: { Critical: "Критичний", High: "Високий", Medium: "Середній", Low: "Низький" },
  actionability: {
    urgent_action: "Діяти негайно",
    recommended_action: "Варто вжити заходів",
    informational: "До відома",
  },
  category: {
    phishing: "Фішинг",
    ransomware: "Програма-вимагач",
    vulnerability: "Вразливість",
    breach: "Злам і витік даних",
    "data leak": "Витік даних",
    exploit: "Атаки через вразливість",
    "zero-day": "Уразливість нульового дня",
    malware: "Шкідливе ПЗ",
    spyware: "Шпигунське ПЗ",
    scam: "Шахрайство",
    botnet: "Ботнет",
    "social engineering": "Соціальна інженерія",
    other: "Інше",
  },
  audience: {
    normal_users: "Приватні користувачі",
    developers: "Розробники",
    sysadmins: "Системні адміністратори",
    enterprise: "Організації та ІТ-команди",
    mobile_users: "Власники смартфонів",
    crypto_users: "Власники криптовалют",
  },
  topic: {
    vulnerabilities: {
      name: "Вразливості",
      nav: "Вразливості",
      description:
        "Вразливості в програмах і пристроях: які з них уже використовують в атаках і які оновлення їх усувають.",
    },
    malware: {
      name: "Шкідливе ПЗ і вимагачі",
      nav: "Шкідливе ПЗ",
      description:
        "Програми-вимагачі, шпигунське ПЗ, ботнети та інше шкідливе ПЗ: хто за ними стоїть, як вони поширюються й як відновитися після атаки.",
    },
    breaches: {
      name: "Витоки даних",
      nav: "Витоки",
      description:
        "Злами й витоки особистих і корпоративних даних: що саме викрали й що робити постраждалим.",
    },
    phishing: {
      name: "Фішинг і шахрайство",
      nav: "Шахрайство",
      description:
        "Підроблені повідомлення, сайти-двійники та схеми соціальної інженерії: як розпізнати їх, перш ніж натиснути посилання.",
    },
  },

  published_relative: (iso) => formatRelative(iso, "ua"),
  published_absolute: (iso) => formatAbsolute(iso, "ua"),
  edition_date: (d) => formatEditionDate(d, "ua"),
  reading_time: (s) => formatReadingTime(s, "ua"),

  meta_title: "CyberAlertX — Огляд кіберзагроз",
  meta_description:
    "Які вразливості вже використовують в атаках, які витоки важливі й що з цим робити. Стислі матеріали з посиланнями на джерела, оновлення щогодини.",
  mark_campaign: "Кампанія",
  status_exploitation: {
    confirmed: "Експлуатацію підтверджено",
    attacks_observed: "Атаки зафіксовано",
    suspected: "Повідомлено про підозрілу активність",
    not_reported: "Про експлуатацію не повідомлялося",
  },
  status_campaign: {
    active: "Кампанія триває",
    declined: "Активність, схоже, спала",
    disrupted: "Інфраструктуру зловмисників заблоковано",
    unknown: "Стан кампанії невідомий",
  },
  status_end_of_support: "Підтримку припинено",
  status_compromise: {
    confirmed: "Витік даних підтверджено",
    not_confirmed: "Витік даних не підтверджено",
  },
  detail_unknowns: "Чого ще не відомо",
  detail_unknowns_hint: "Цього не встановлено в публікаціях, на яких ґрунтується матеріал.",
  unknown: {
    exposure_unconfirmed: "Чи стався витік даних, не підтверджено.",
    exploitation_unconfirmed: "У джерелі не сказано, чи вразливість уже використовують в атаках.",
    scope_undisclosed: "Які системи постраждали й наскільки масштабний інцидент, не розголошують.",
    timeline_undisclosed: "Коли відбувалася ця активність, не повідомляють.",
    attribution_unconfirmed: "Публічно не названо, хто за цим стоїть.",
    campaign_end_unconfirmed:
      "Активність спала або інфраструктуру заблоковано, але це ще не означає, що кампанію завершено.",
  },
  detail_byline: "Автор",
  detail_sponsored: (sponsor) =>
    sponsor
      ? `Спонсорований матеріал: оригінальну статтю написала й оплатила компанія ${sponsor}, чиє дослідження в ній описано.`
      : "Спонсорований матеріал: оригінальну статтю оплатила компанія, чиє дослідження в ній описано.",
  report_prompt: "Повідомити про проблему в матеріалі",
  report_factual: "Помилка у фактах",
  report_outdated: "Застаріла інформація",
  report_translation: "Проблема з перекладом",
  report_thanks: "Дякуємо. Ми перевіримо.",
};

const TABLES: Record<Locale, StringTable> = { en: EN, ua: UK };

export function strings(lang: Locale): StringTable {
  return TABLES[lang] ?? EN;
}
