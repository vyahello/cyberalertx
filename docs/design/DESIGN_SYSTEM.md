# CyberAlertX design system — Product UI v2, "intelligence desk"

Source of truth for values: `frontend/tailwind.config.ts` (Tailwind tokens) and
`frontend/app/globals.css` (CSS custom properties, components, motion). This
document explains them. If the two disagree, the code wins and this file is
stale.

---

## 1. Idea

CyberAlertX reads as a premium security intelligence publication. It does not
look like a news feed or an admin dashboard. Three ideas hold it together:

- **Severity is the spine.** Every story carries the same severity badge (word,
  1–4 segment mark, colour) and, when there is one, its evidence status
  ("Exploitation confirmed"). The masthead shows the week by severity, and the
  feed gives critical and confirmed-exploitation stories more room.
- **Each story has its own picture.** The V4.1 editorial illustration
  (`cax-editorial-4`) leads the homepage, sits beside every card and opens
  every article. It is the same canonical asset that Telegram and Threads
  attach.
- **Kinds are recognisable.** Each of the four topic families has an icon and
  a quiet hue. These are used the same way in the navigation, the topic doors,
  the card kickers and the topic pages.

What it refuses: KPI dashboards, chips stacked on every card, glows,
decorative gradients, stock imagery, shadows on surfaces at rest, colour as
the only signal.

## 2. Colour

Dark only (a brand commitment). Panels are one tone step up from the page
with a 1px hairline, so they read on any screen.

| Token | Value | Use |
|---|---|---|
| `ground` | `#0B0E13` | page |
| `ground-raised` | `#12161D` | panels, cards, inputs |
| `ground-high` | `#1A2029` | hover on raised, chips |
| `ground-sunk` | `#07090C` | footer, code blocks, dialog backdrop |
| `line` / `line-strong` | `#232A34` / `#323B48` | hairlines; hover hairline |
| `ink` | `#ECEEF1` | headlines and running text (16.6:1) |
| `ink-muted` | `#A9B1BD` | standfirsts, summaries (8.9:1) |
| `ink-faint` | `#8C95A3` | metadata floor (6.4:1 on ground, 5.4:1 on `ground-high`) |
| `signal` / `signal-hover` | `#06B6D4` / `#22D3EE` | primary action, links, focus ring, brand ping |
| `sev-critical` | `#FF5C6C` | severity, confirmed exploitation |
| `sev-high` | `#FF9F43` | severity, attacks observed |
| `sev-medium` | `#EDE58A` | severity, suspected activity |
| `sev-low` | `#8C95A3` | severity (neutral by intent) |
| `sev-*-tint` | 10–12% of the level | behind severity badges |
| `topic-vulnerabilities` | `#7DD3FC` | topic mark |
| `topic-malware` | `#C4B5FD` | topic mark |
| `topic-breaches` | `#6EE7B7` | topic mark |
| `topic-phishing` | `#F0ABFC` | topic mark |

Every text colour clears 4.5:1 on every ground step; the lowest pair is a severity word on its own tint (Low 5.1:1, Critical 5.3:1). Severity is **never colour alone**: the word and a 1–4 segment mark are always
present. Topic hues always come with the topic's icon and name.

## 3. Type

| Role | Face | Notes |
|---|---|---|
| Editorial headlines: homepage title, lead story, article and topic titles, section headings | **Literata** (variable, optical size axis) | Gives the publication its editorial voice. Latin + Cyrillic. |
| Everything else: reading text, cards, navigation, metadata, buttons, controls | **Inter** (variable, optical size axis) | Latin + Cyrillic, so both editions use the same faces. |
| Logotype only | Space Grotesk 600 | The lowercase "cyberalertx" lockup. |
| CVE ids, code, commands, indicators | JetBrains Mono 400 | Not preloaded. |

Branded social cards (`lib/media/card.tsx`) and the V4.1 illustrations keep
their own typography; this system does not change them.

| Step | Size | Use |
|---|---|---|
| `micro` | 12px, uppercase, +0.06em | kickers and group labels only, never sentences |
| `small` | 14px | metadata, controls |
| `body` | 16–17px | interface text |
| `read` | 17–19px, leading 1.7 | article prose |
| `lead` | 18–21px | standfirsts, topic descriptions |
| `card` | 17–20px | card headlines |
| `title` | 22–30px | alert-card headlines, panel titles |
| `head` | 32–52px | article h1, topic h1 |
| `display` | 36–64px | homepage h1 only |

Tabular figures are opt-in (`.tnum`) for counts and dates.

## 4. Frame

- Content max width 86rem (1376px), centred. Outer margins `--margin` are
  16→40px; the gutter `--gutter` is 16→32px.
- Homepage: a 12-column grid. The lead story takes 8 columns and the
  significant-stories rail 4.
- Feed: a 16.5rem filter rail plus the stream (from `lg`). On phones and
  tablets the stream is full width, with a sticky search and filter bar.
- Article: the header is up to 56rem wide. Below it sit the illustration and
  prose (42rem reading measure) on the left, and "At a glance" with the page
  contents on the right (sticky from `lg`).
- Section rhythm `section`: 56→104px.
- Radius: 4px for chips and code, 6–8px for media and inputs, 12px for panels.
  Pills (`rounded-full`) are used for severity badges, filter chips and the
  language switch.

## 5. Components

| Component | File | Notes |
|---|---|---|
| Header | `components/layout/Header.tsx` | wordmark · sections · Follow (Telegram, Threads, RSS) · EN/UA; sticky, translucent; menu below `lg` |
| SiteNav | `components/layout/SiteNav.tsx` | `bar` (short labels, cyan rule under the current section) and `menu` (full names with topic icons) |
| MobileMenu | `components/layout/MobileMenu.tsx` | sheet under the header: sections, then the Follow group; focus trap, Escape, scroll lock |
| LanguageSwitcher | `components/layout/LanguageSwitcher.tsx` | two-segment control; keeps the reader on the same page |
| FollowLinks | `components/layout/FollowLinks.tsx` | the edition's Telegram, Threads and RSS as `icons`, `list` or `buttons` |
| ChannelIcon | `components/brand/SocialIcons.tsx` | official Telegram and Threads glyphs (Simple Icons, CC0), RSS symbol |
| SiteFooter | `components/layout/SiteFooter.tsx` | sections, editions, Follow (this edition), contact; the other edition's Telegram and Threads |
| SeverityMark | `components/marks/SeverityMark.tsx` | `badge` (tinted pill) or `plain`; screen readers hear "Severity: Critical" |
| StatusMarks / StoryMeta | `components/marks/FieldMarks.tsx` | severity + one evidence status; time · outlet · +N outlets |
| CategoryKicker | `components/marks/CategoryKicker.tsx` | topic icon + category label in the topic hue |
| StoryCard | `components/feed/StoryCard.tsx` | `feed` (treatment by story), `tile`, `compact`; one stretched link per card |
| FeedSection / FilterPanel / FilterSheet | `components/feed/*` | search, quick views, severity, topic, audience, platform and action filters; deep links `?level=`, `?exploited=1`, `?q=`; native `<dialog>` sheet on phones |
| LeadStory / SeverityStrip / PriorityList | `components/home/*` | masthead, week by severity, lead story, significant-stories rail |
| TopicGrid / FollowBand / MethodSection | `components/home/*` | topic doors, where to follow, how the publication works |
| ThreatDetail / ArticleMarks | `components/threat/ThreatDetail.tsx`, `components/article/ArticleMarks.tsx` | article and "At a glance" |
| RelatedThreats | `components/threat/RelatedThreats.tsx` | four illustrated tiles |

### Story treatments (`lib/presentation.ts`)

| Treatment | When | Looks like |
|---|---|---|
| `alert` | Critical, or exploitation confirmed | raised card, severity rule on the left edge, larger illustration, 3-line summary |
| `standard` | High, Medium | headline, 2-line summary, thumbnail |
| `brief` | Low, or Medium with no action needed | compact row: small thumbnail (the story's validated illustration, or a neutral category mark when it has none), one-line summary |

### Article order

Kicker and status → headline → standfirst → reporter, date and reading time
(with a "What to do" jump) → illustration → What happened → Why it matters →
Who is affected (and how to check) → What to do (numbered steps; "if already
affected"; what to avoid) → Key details → Technical details (CVE chips,
advisories) → What is not yet known → Sources (provenance, original report,
other coverage) → share, usefulness, problem report → related stories.

## 6. Follow channels

| Edition | Telegram | Threads | RSS |
|---|---|---|---|
| EN | `https://t.me/cyberalertx_en` | `https://www.threads.com/@cyberalertx` | `/en/feed.xml` |
| UA | `https://t.me/cyberalertx_ua` | `https://www.threads.com/@cyberalertx_ua` | `/ua/feed.xml` |

Defined once in `frontend/lib/site.ts`. They must match the accounts the
publishers post to. These are links only: the site never embeds a feed.

## 7. Motion

- The lead headline and the article h1 reveal with a clip-path mask (800ms,
  strong ease-out). The masthead and lead parts rise in sequence.
- Below the fold, sections enter with a scroll-driven animation where
  supported. Elsewhere they are simply visible, and nothing is hidden by
  default.
- The live dot next to the edition date pings. The mobile menu drops in and
  the filter sheet slides up.
- `prefers-reduced-motion: reduce` collapses all of it to the final state.

## 8. Accessibility rules in force

- WCAG 2.2 AA contrast for every text token.
- A visible 2px focus ring with offset on every control.
- One tab stop per card.
- 44px minimum targets on phones.
- `lang="uk"` on the Ukrainian edition.
- A heading outline without gaps.
- Landmarks: banner, nav, main, complementary ("At a glance") and
  contentinfo.
- An `aria-live` result count when filters change.
- A native `<dialog>` for the filter sheet, and a skip link.
- External links say that they open in a new tab.
- No information carried by colour alone.
