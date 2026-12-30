# CyberAlertX architecture

How a story travels from an RSS feed to the website, Telegram and Threads, what
each component owns, and what happens when a part fails. State of the system on
27 December 2026.

For commands and procedures see [operations/OPERATIONS.md](operations/OPERATIONS.md).
For the reasons behind the design see [HISTORY.md](HISTORY.md).

1. [The system on one page](#1-the-system-on-one-page)
2. [Services and timers](#2-services-and-timers)
3. [The life of a story](#3-the-life-of-a-story)
4. [Ingest](#4-ingest)
5. [Writing and checking briefs](#5-writing-and-checking-briefs)
6. [Illustrations](#6-illustrations)
7. [Publishing](#7-publishing)
8. [Storage](#8-storage)
9. [The website](#9-the-website)
10. [Admin, measurement and alerts](#10-admin-measurement-and-alerts)
11. [Security boundaries](#11-security-boundaries)
12. [What happens when something fails](#12-what-happens-when-something-fails)
13. [Deployment](#13-deployment)

---

## 1. The system on one page

```mermaid
flowchart TB
  RSS["9 RSS sources"]
  NVD["NVD and CVE.org"]
  CLI["Claude CLI"]
  TG["Telegram Bot API"]
  TH["Threads API"]
  CF["Cloudflare"]
  R(("Readers"))

  subgraph HOST["One server"]
    RUN["<b>cyberalertx-run</b><br/>ingest every 30 min"]
    GEN["<b>cyberalertx-generate</b><br/>hourly at :00"]
    PUB["<b>cyberalertx-telegram</b><br/>10 runs a day"]
    SM["<b>cyberalertx-sitemap</b><br/>hourly at :20"]
    API["<b>cyberalertx-api</b><br/>FastAPI, 127.0.0.1:8000"]
    WEB["<b>cyberalertx-frontend</b><br/>Next.js, 127.0.0.1:3000"]
    NGX["nginx"]
    JSON[("<b>data/</b><br/>JSON, SVG, SQLite")]
    PG[("<b>PostgreSQL 17</b><br/>container, 127.0.0.1:5442")]
  end

  RSS --> RUN
  RUN <--> NVD
  RUN --> JSON
  RUN -. mirror .-> PG
  JSON --> GEN --> JSON
  GEN <--> CLI
  GEN -. mirror .-> PG
  JSON --> PUB
  PUB <--> CLI
  PUB --> TG --> R
  PUB --> TH --> R
  JSON --> SM
  PG --> SM --> JSON
  JSON --> API
  PG -- archive --> API
  API --> WEB --> NGX --> CF --> R
  API --> NGX
```

Four rules explain most of the design:

1. **JSON is the source of truth.** PostgreSQL is a mirror for current stories
   and the only store of older ones.
2. **AI is called from two places only:** `generate` (the briefs) and the
   publishing run (the Threads posts). Everything else reads what they stored.
3. **Nothing is published twice.** Every post is a job with a fixed id, and the
   ledger of sent posts is read again before each send.
4. **No claim without evidence.** Severity, evidence and confidence are separate
   values, from the first text pass to the picture on the card.

## 2. Services and timers

| Unit | When | What it does | Calls AI |
|---|---|---|---|
| `cyberalertx-run` | always on, one cycle every 30 min | Ingest: fetch, filter, enrich, group into stories, store, check CVE records | no |
| `cyberalertx-generate` | hourly at :00 | Writes the EN and UA brief of one story, then draws missing illustrations | **yes** |
| `cyberalertx-telegram` | 10 a day, at :15 past 00, 06, 08 … 22 | The publication queue, for Telegram **and Threads** | **yes**, for Threads posts |
| `cyberalertx-api` | always on | Posts, archive, sitemap, feedback, `/admin`, operator alerts | no |
| `cyberalertx-frontend` | always on | The website, RSS feeds, image conversion | no |
| `cyberalertx-sitemap` | hourly at :20 | Rebuilds and validates the sitemap | no |
| `cyberalertx-analytics` | daily at 03:00 | Visitor statistics from the nginx log | no |
| `cyberalertx-threads-tokens` | daily at 04:40 | Checks and refreshes Threads tokens, then records the size of every channel | no |

Times are the server's local time (Europe/Kyiv), and each timer adds a small
random delay. A backup of the data and the database runs from cron at 03:00.
PostgreSQL runs in Docker and starts with it.

All units run code from `$APP_ROOT/current`, the active release (§13).

## 3. The life of a story

```mermaid
sequenceDiagram
  participant S as Source
  participant R as run
  participant D as data/ and PostgreSQL
  participant G as generate
  participant W as Website
  participant P as publishing run
  S->>R: article in the RSS feed
  R->>D: item with category, evidence, scores and story key
  Note over D: stored, visible nowhere yet
  D->>G: most important story without a brief
  G->>D: EN and UA brief, scorecard
  G->>D: one illustration per edition
  D->>W: brief appears on the next page refresh
  D->>P: job per channel, once brief and image are ready
  P->>P: Telegram caption, or a Threads post written from the source
  P->>D: ledger entry, never sent again
```

A typical story reaches the website within one to two hours of the outlet's
publication, and the channels at one of the next runs. Two delays are deliberate:
the hourly pace keeps AI use and memory low, and the queue spreads posts over the
day.

**Which editions exist.** An English-language source produces an EN and a UA
edition. A Ukrainian-language source produces a UA edition only; it is never
translated into English.

## 4. Ingest

`cyberalertx/pipeline/orchestrator.py`. The feeds are fetched in parallel, and
each stage is a plain function over the list of new items.

| # | Stage | Result |
|---|---|---|
| 1 | Drop known items | An article is identified by a hash of its URL |
| 2 | Normalize | Clean text, detected language |
| 3 | Filter | Security relevance by weighted keywords |
| 4 | Scope | `in_scope`, `needs_review` or `out_of_scope`, with a reason. An editor can override it |
| 5 | Category and platforms | Vulnerability, malware, phishing, breach and others; Windows, Android, network devices and others |
| 6 | Audience | Ordinary users, administrators, developers, phone users and others |
| 7 | Actionability | `urgent_action`, `recommended_action` or `informational` |
| 8 | Credibility | Source tier and score, with a bonus when others confirm the story |
| 9 | Rank | A threat score for ordering |
| 10 | Story clustering | Joins coverage of the same event, across outlets and languages |
| 11 | Store | `items.json` (the newest 200), mirrored to PostgreSQL |
| 12 | CVE records | Asks NVD, then CVE.org, whether each CVE id exists |

**Evidence** (`pipeline/evidence.py`) answers separate questions from the source
text only: is it exploited, was something compromised, is there a campaign, who is
said to be behind it, what is unknown. A label needs a stated claim. Hedged,
negated, hypothetical and statistical wording does not count.

**Failing feeds** back off on their own: 30 minutes, doubling, up to 24 hours for
a refusal and 6 hours for a temporary error. A feed is never disguised as a
browser. CISA refuses requests from this server, and `/admin/sources` shows it as
failing.

An optional AI classifier for borderline relevance exists
(`CYBERALERTX_AI_RELEVANCE`). It is off, so ingest is fully deterministic.

Stories, sources and relevance in detail:
[intel/STORIES_AND_EVIDENCE.md](intel/STORIES_AND_EVIDENCE.md).

## 5. Writing and checking briefs

`cyberalertx/ai/`. One run writes the missing editions of **one** story.

**Which story goes first.** Stories that can still be published (younger than
48 hours), then the highest threat, then actionability, then the newest.
Out-of-scope stories, duplicates and weak signals are skipped. An edition that
failed waits 6, 12 and then 24 hours before another try, so it cannot hold the
queue.

```mermaid
flowchart LR
  I["item and<br/>source text"] --> P["Claude CLI<br/>one JSON object"]
  P --> V{"schema, language,<br/>clichés"}
  V -- pass --> F{"identifiers<br/>in the source?"}
  F -- yes --> S["scorecard<br/>EN and UA compared"]
  S --> C[("stored brief")]
  S -. "doubtful" .-> Q["review queue"]
  V -- fail --> B["not stored<br/>retried later"]
  F -- no --> B
```

| Check | Effect |
|---|---|
| Wrong structure, empty fields, clichés, wrong language | rejected |
| CVE id, CVSS score, file hash or public IP address that the source does not contain | rejected |
| Number, date, version or name that cannot be matched | recorded, lowers the score |
| EN and UA disagree on a CVE id, score or date | flagged for review |
| Score below the threshold | flagged for review |

**Review mode.** Production runs `flag`: a doubtful brief stays visible and is
listed at `/admin/review`. `hold` would keep it off the site until approved. See
[editorial/EDITORIAL_REVIEW_PROCESS.md](editorial/EDITORIAL_REVIEW_PROCESS.md).

**The model call.** `claude -p`, with the operator's subscription login. The API
key is removed from the call's environment, so usage is never billed per token by
accident. Model (`claude-opus-5-5`) and effort (`high`) are pinned in code,
because the CLI would otherwise follow the operator's personal settings. A call
may take 120 seconds. Setting `CYBERALERTX_AI_PROVIDER=anthropic` uses the metered
API instead.

**Without AI** a rule-based writer produces a plain template. Such a page can be
opened by its address, but it is marked `noindex`, stays out of the feed, sitemap
and channels, and is replaced when the real brief arrives.

## 6. Illustrations

`cyberalertx/media/`. Runs directly after `generate`.

```mermaid
flowchart LR
  F["verified facts<br/>of the story"] --> B["visual brief<br/>subject, event, status"]
  B --> S{"evidence supports<br/>a scene?"}
  S -- yes --> SC["one of 43 scenes"]
  S -- no --> DO["cover with the story's<br/>own identifiers"]
  SC --> X["check SVG"]
  DO --> X
  X --> ST[("stored by<br/>content hash")]
  ST --> W["website, share cards,<br/>Telegram, Threads"]
```

- The renderer (`cax-editorial-4`, also called V4.1) is deterministic: the same
  facts give the same picture. There is no image model and no network call.
- Each edition has its own image, and every story gets both. A scene that
  cannot be drawn in Ukrainian becomes the Ukrainian cover of the same story,
  so a Ukrainian page never shows English labels and is never left empty.
- All text in an image is drawn as outlines, so no fonts are needed to display it.
- One stored SVG serves every size. The site converts it to AVIF, WebP or PNG at
  `/media/{asset}/{article,og,preview,telegram}.*`.
- A new image replaces an old one only after it passes validation.

Rules and scenes: [media/VISUAL_SYSTEM_V4.md](media/VISUAL_SYSTEM_V4.md). Editions:
[media/LOCALIZED_ILLUSTRATIONS.md](media/LOCALIZED_ILLUSTRATIONS.md).

## 7. Publishing

`cyberalertx/publish/` and `cyberalertx/threads/`. One queue serves six
destinations: the website, Telegram and Threads, each in EN and UA.

```mermaid
stateDiagram-v2
  [*] --> scheduled: planned, within 48 h
  scheduled --> processing: a run claims it
  processing --> published
  processing --> retrying: temporary error
  retrying --> processing
  processing --> failed: refused, or out of attempts
  processing --> outcome_unknown: no clear answer
  scheduled --> cancelled: expired, duplicate or by an editor
  outcome_unknown --> published: an operator confirms
  published --> [*]
```

A job whose brief or image is not ready stays `scheduled` and spends no attempt.

**Every run**

1. Plans one job per story, edition and destination. The id is fixed, so planning
   again changes nothing.
2. Orders the jobs: breaking news, then the day's top stories, then the rest. A
   top story whose 48 hours are about to end moves up.
3. Sends at most one post to each channel.

**Rules for all channels**

- A post goes out only with the story's own illustration. A story that is not
  ready gives its turn to the next one.
- Articles older than the activation of a channel are never sent, so there is
  never a backlog.
- When the answer to a send is unclear, the job becomes `outcome_unknown` and is
  not sent again until an operator has looked.

| | Telegram | Threads |
|---|---|---|
| Accounts | `@cyberalertx_en`, `@cyberalertx_ua` | `@cyberalertx`, `@cyberalertx_ua` |
| Lowest severity | `Medium` in production, or an urgent action | `High`, or an urgent action |
| Pace | 1 per channel per run | 1 per account per run, 3 per 24 h |
| Text | formatted from the stored brief | written from the source article by Claude, both languages at once |
| Checks | quality gate, photo tested before sending | every fact quotes the source, EN and UA agree, 500 characters |
| Same event again | one post per story | one post per event, unless something substantial changed |

If Claude is not available, Threads jobs wait and Telegram continues.

**Emergency stop.** Removing one marker file stops all channel posting:
[operations §7](operations/OPERATIONS.md#7-telegram-and-threads). Details:
[publish/PUBLICATION_ENGINE.md](publish/PUBLICATION_ENGINE.md),
[threads/THREADS_SETUP.md](threads/THREADS_SETUP.md).

## 8. Storage

| Store | Holds | Written by |
|---|---|---|
| `data/items.json` | the newest 200 items | run |
| `data/threat_posts.json` | all briefs, with score and review state | generate, admin |
| `data/publish_jobs.json`, `data/telegram_published.jsonl` | publication queue and ledger | publishing run |
| `data/threads_editorial.json`, `data/threads_accounts.json` | Threads drafts, account state (no tokens) | publishing run, token timer |
| `data/media/` | illustration records and SVG files | generate |
| `data/seo/` | the current sitemap and the last build result | sitemap timer, API |
| `data/metrics/`, `data/feedback.jsonl` | follow clicks, channel sizes, reader votes | API, token timer |
| `data/analytics.sqlite3` | visitor statistics | analytics timer |
| `data/source_health.json` and other state files | feed health, retry state, counters | run, generate |
| PostgreSQL `news_items` | **every** story since 20 March 2026 | run |
| PostgreSQL `threat_posts` | a copy of every brief | generate, admin |

**Two records per story.** A `NewsItem` is what we know about an article; a
`ThreatPost` is what a reader sees. One item has up to two posts, one per language.

**Two modes.** `CYBERALERTX_STORAGE_BACKEND=json` uses files only. `dual`, used in
production, also writes to PostgreSQL. A failed database write is logged and does
not stop the pipeline. Editorial decisions are stricter: the editor sees an error
if either store fails.

**How reads work in `dual` mode**

- Current stories come from JSON. A lookup that misses is answered from an
  in-memory list of the keys PostgreSQL holds, refreshed in the background, so a
  feed request makes no database query.
- Older articles and the sitemap read the archive in PostgreSQL.
- An unreadable JSON file is an error, never a silent switch to older data.

**Why the database is on the same host.** The application re-reads the archive all
day. Over a network that came to about a gigabyte of traffic a day; on the same
machine it costs nothing. Setup, sync and the way back:
[operations §5](operations/OPERATIONS.md#5-storage-and-consistency).

The schema is a set of plain SQL migrations in
`cyberalertx/storage/pg/migrations/`, applied by hand with `tools.pg_migrate`.

## 9. The website

`frontend/`, Next.js App Router. Pages are rendered on the server and refreshed in
the background.

| Page | Refresh |
|---|---|
| Home, `/en` and `/ua` | 60 s |
| Article, `/{locale}/threat/{id}` | 5 min |
| Section, `/{locale}/topic/{slug}` | 5 min |
| RSS, `/{locale}/feed.xml` | 15 min |
| Images, `/media/…` | cached by content |

- **A failed refresh keeps the last good page.** An API error or a 5-second
  timeout never replaces a page with an empty one. The other side of this: a page
  can stay old without looking broken.
- **Missing editions are real 404s**, with a link to the edition that exists.
- **The sitemap** covers the whole archive. A build is published only if it is
  complete and valid and did not lose more than 20% of its articles.

Structure, tests and conventions: [../frontend/README.md](../frontend/README.md).
Visual design: [design/DESIGN_SYSTEM.md](design/DESIGN_SYSTEM.md).

## 10. Admin, measurement and alerts

**`/admin`** is a password-protected control room rendered by the API without
JavaScript: what is running, what needs attention, the review queue, publications,
sources, AI use and system health. See
[admin/ADMIN_DASHBOARD.md](admin/ADMIN_DASHBOARD.md).

**Measurement** uses four sources:

| Source | Answers |
|---|---|
| `server.analytics`, from the nginx log | visits, countries, referrers, with bots removed |
| `/go/…` links | how many readers tap a follow link |
| Daily channel snapshot | members and followers, as the platforms report them |
| Umami Cloud | page views, from a cookieless script in the browser |

The first three are first-party. Umami is the site's only third-party script. See
[growth/MEASUREMENT.md](growth/MEASUREMENT.md).

**Alerts.** With `CYBERALERTX_ALERT_CHAT_ID` set, the API sends each red item of
the admin overview to that Telegram chat: when it appears, once more after 24
hours, and when it is resolved.

## 11. Security boundaries

- **Network.** The API, the site and PostgreSQL listen on loopback only. nginx is
  the single entry. It routes `/posts`, `/healthz`, `/feedback` and `/admin` to the
  API and the rest to Next.js. `/seo/*` and `/internal/*` are not reachable from
  outside.
- **Admin.** One password of at least 24 characters, checked before anything else,
  with a lockout after repeated failures and a strict content security policy.
- **Secrets** live in `$APP_HOME/.env` (mode 600), outside Git and outside every
  release. Threads tokens are entered through hidden input and never logged.
- **Root** runs release tools only from a root-owned copy that verifies itself.
- **Images.** Every SVG passes an allowlist that rejects scripts, links and
  external references.
- **Reader data.** Visitor ids are hashes with a daily salt. The follow counter
  stores counts only.

## 12. What happens when something fails

| Failure | Readers see | What to do |
|---|---|---|
| A feed is down | nothing; other sources continue | usually nothing; it recovers alone |
| Claude is not available | no new briefs or Threads posts; Telegram sends what is ready | check the CLI login and limits |
| PostgreSQL is down | old articles answer 503; home and recent articles work | restart the container, then sync |
| The API is slow or down | the last good pages | check `cyberalertx-api`; compare the home page with the newest article |
| An image cannot be drawn | the page without its picture; the channel post waits | `tools.media status` |
| A send has no clear answer | nothing is sent twice | `tools.publish unknown`, then `reconcile` |
| A new release is unhealthy | possible short outage | switch back with the printed command |

Procedures: [operations §9](operations/OPERATIONS.md#9-recovery).

## 13. Deployment

```
$APP_HOME/                        Git checkout, .env and data/
$APP_ROOT/releases/<id>/          one commit, its Python environment and frontend build
        └── data -> $APP_HOME/data
$APP_ROOT/current -> releases/<id>
```

A release is built from a commit that passed CI, verified file by file, and never
changed again. Switching replaces one symlink, restarts the API, the website and
ingest, and checks their health. Going back is the same operation with an earlier
id. Building, switching, migrating the database and turning on publishing are four
separate operations: [operations/OPERATIONS.md](operations/OPERATIONS.md).
