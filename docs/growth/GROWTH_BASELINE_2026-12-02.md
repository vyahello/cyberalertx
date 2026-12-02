# CyberAlertX Growth Baseline Report (2 Dec 2026)

*Original report, as delivered on 2 Dec 2026 (analysis only, nothing changed). Kept unedited; the dated update follows it.*

**In short:** the site's real human audience is much smaller than its raw numbers suggest, and three of the five growth goals currently can't be measured:
- **Returning visitors:** the analytics salt visitor IDs daily by design.
- **Telegram-driven traffic:** links carry no UTM tags and Telegram rarely sends a referrer.
- **Follow clicks:** they go straight to `t.me` and `threads.com`, so the server never sees them.

The biggest problem that's fixable right now: Google has almost stopped crawling articles. The likeliest cause is that the sitemap sometimes drops all its articles.

**Labels:**
- **[M]** counted from the site's own nginx-log analytics (local SQLite store, no third-party trackers).
- **[P]** reported by the platform (Telegram Bot API, Threads Insights API).
- **[E]** my estimate or inference.

Everything was read-only. Nothing was published, changed or deployed, and no repository files were modified.

## 1. Current audience baseline
| Metric | 7 days (25 Nov–1 Dec) | 28 days (4 Nov–1 Dec) | Notes |
|---|---|---|---|
| Pageviews [M] | 2,558 | 10,922 | After the tool's automation filter, which removed 29% of 28-day pageviews. Without it, the 7-day figure is 3,790. |
| Sessions [M] | 2,223 | 5,324 | Weekly: 1,835 → 3,132 → 2,564 → 2,223 |
| Visitors [M] | about 300 a day | 5,239 | Daily-salted hashes, so a person counts again each day |
| Bounce / median time | 97% / 48 s | 96% / 27 s | Bounce is an upper bound |
| Engaged sessions [M] | 57 | 211 | |
| New vs returning | not measurable | not measurable | By design (daily salt) |

**Data quality [E]:** most of the counted "human" traffic is probably undetected automation.
- **Location and language:** 30% of 28-day sessions come from Singapore, and many browsers report Chinese.
- **No daily rhythm:** sessions are flat around the clock, with one spike at 22:00.
- **Little interaction:** only 418 of 9,352 visitor-days viewed two or more pages, and only 42 used in-site navigation, which requires a real browser.

A realistic count of engaged human readers is a few dozen a week, not about 300 a day.

**Daily trend:** flat at about 280–330 sessions a day. Pageview spikes (5, 7, 23 and 29 Nov) are single-agent bursts, not reader growth.

## 2. EN vs UA
- **Site pageviews [M]:** EN 68%, UA 32% over 28 days (74% / 26% over 7 days).
- **Who reads UA [M]:** browsers set to Ukrainian sent 3 sessions in 28 days, and 116 sessions (2.2%) came from Ukraine. VPNs hide some Ukrainian readers.
- **Telegram members [P]:** EN 8, UA 4.
- **Threads, since 19 Nov [P]:**
  - **EN (@cyberalertx):** 855 profile views, 498 views across its 25 posts (median 17), 5 link clicks, 0 followers.
  - **UA (@cyberalertx_ua):** 1,355 profile views, 914 views across its 25 posts (median 16), 18 link clicks, 0 followers.

  UA outperforms EN on Threads, with 3.6× the link clicks from the same number of posts.
- **Unique UA content:** 516 stories are UA-only, from Ukrainian sources; 4 are EN-only (pending translation); 2,339 exist in both languages.

## 3. Traffic acquisition (28 days) [M]
| Source | Sessions | Notes |
|---|---|---|
| Direct / unattributed | 2,514 (95%) | Includes in-app browsers, stripped referrers and bots |
| Facebook (www/m/l) | 74 | Probably Meta's automated link checking [E]: all US/English, single-page, within 10 minutes of each post |
| Google | 24 | |
| DuckDuckGo | 10 | |
| Bing | 1 | |
| Threads (`l.threads.com`) | 16 sessions (about 20 pageviews) | Best-quality traffic: 10 of 16 multi-page, several from Ukraine; matches the 23 clicks Threads reports |
| Telegram | 0 measured | Not measurable: no UTM, and Telegram rarely sends a referrer |

- **Outbound follow clicks to Telegram and Threads:** not measured. The links go straight to `t.me` and `threads.com`, so the server never sees the click.
- **RSS:** `/en/feed.xml` is polled about 48 times a day by one unidentified agent; 127 direct browser fetches in 28 days. No reader reports subscriber counts.
- **Link shares [M]:** 2,503 link-preview fetches in 28 days. These are preview requests, not visits: 92% from Meta's preview crawler (mostly triggered by our own posts) and 99 from ChatGPT-User.

## 4. SEO findings (live checks against production)
1. **Googlebot has almost stopped crawling articles [M].** Article fetches went from 253 in September to 146 in October, 30 in November and 0 so far in December. Bing went from 495 to 871 over the same period. Googlebot fetched `robots.txt` 169 times in 28 days but never the sitemap. Search Console isn't connected, so the cause can't be confirmed.
2. **The sitemap sometimes contains no articles [M].** It is supposed to list 200 posts per locale. Today at 15:06 both API calls (3–4 s, 1.2–1.5 MB each) hit the 8 s timeout, and the sitemap was regenerated with only the 10 home and topic URLs, then cached for an hour. Response sizes show this has happened intermittently since 22 Nov. Even a complete sitemap covers only the latest 200 stories per locale, out of about 2,850.
3. **"Not available in this language" pages act as soft 404s [M].** For example, `/ua/threat/<EN-only id>` returns 200, titled "BleepingComputer — CyberAlertX", with its canonical pointing to `/ua` and no noindex. The language switcher links to these pages (516 UA-only stories). They took 7% of search-crawler article fetches (143 of 1,934), and one took 6.9 s to load.
4. **These are fine:**
   - canonical tags;
   - hreflang EN↔UA on bilingual stories (none on single-language ones, which is correct);
   - `NewsArticle` structured data, breadcrumbs, ItemList;
   - Open Graph and Twitter cards with per-story OG images;
   - alt text on every image sampled (0 missing);
   - `html lang`, per-edition RSS, topic pages with hreflang;
   - `robots.txt` (search allowed, AI training blocked).
5. **Core Web Vitals:** no field data. Server timing [M]: p50 31 ms, p90 1.0 s, p99 6.8 s; feed pages sometimes miss the 5 s API budget (journal).
6. **No Search Console or Bing Webmaster data** is connected. I make no ranking claims.

## 5. Conversion findings
- **Routing:** each edition links its own Telegram and Threads accounts in the header and footer; the footer also lists the other edition. Correct.
- **Article pages have no in-body follow CTA**, only header icons, the footer and a share bar. That is exactly where social and search visitors land. The homepage has a follow band.
- **Telegram landing problem [M]:** from this server, `t.me/cyberalertx_en` shows a generic "Send Message" contact page with no channel name, photo, description or subscriber count. A known channel shows "View in Telegram" from the same server, and the Bot API confirms ours is a public channel with a title and photo. Desktop visitors without the app may be landing on a page that doesn't look like a channel. This needs checking from an ordinary connection.
- **Share links:** they have no UTM tags; the URL is filled in client-side, which works.
- **Volume vs audience:** Telegram gets about 15 posts a day for 12 members combined; Threads gets 2–3 posts per account per day for 0 followers. The constraint is discoverability, not output.

## 6. Editorial distribution findings
Samples are small: 50 Threads posts and 90 externally referred landings.
- **Topics:** vulnerability stories lead in both data sets.
  - Site landings [M]: UA 27, EN 21, out of 90.
  - Threads [P]: 30 of 50 posts; median views EN 22, UA 16.
  - Breach stories underperform on EN Threads (median 7 views).
- **Top posts:**
  - **UA:** ASUS console takeover (190 views), RabbitMQ admin bypass (163, 4 clicks), React2Keys (110).
  - **EN:** Drupal under attack, CISA (82, 2 likes, 2 clicks).

  These are concrete "you may be exposed" headlines naming a product.
- **Timing:** UA posts published 00:00–06:00 Kyiv reached a median of 163 views (n=3). That's too few to act on. Social clicks arrive within 2 hours of a post and then stop; there's no long tail.
- **Technical vs general news:** the data can't separate them yet, since the categories are threat types, not depth.

## 7. Three highest-priority experiments
**A. Restore organic discovery (EN and UA)**
- **Hypothesis:** a reliably complete sitemap, plus noindex on "not available" pages, will bring Googlebot back to article pages.
- **Audience:** search users in both languages, including Ukrainian-language queries for the 516 UA-only stories.
- **Change:**
  - build the sitemap from a lightweight ID/date endpoint, and keep the last good version when a fetch fails;
  - cover the whole archive;
  - set noindex and drop the canonical on missing-locale pages, and hide the switcher there;
  - submit to Google Search Console and Bing Webmaster.
- **Expected behaviour:** crawlers fetch the sitemap and more article pages; more visits arrive from search.
- **KPI:** Googlebot article fetches per week [M] (baseline about 7). Secondary: search-referred sessions (baseline 35 per 28 days) and Search Console impressions once connected.
- **Duration:** 6–8 weeks.
- **Success / failure:** success is at least 60 Googlebot article fetches a week by week 4 and at least 2× search sessions by week 8. Failure is no crawl change after 4 weeks, which would point to a site-quality signal and calls for a Search Console review.
- **Cost / risk:** low, frontend only. Search Console needs your login.

**B. Article-end follow CTA, measured first-party**
- **Hypothesis:** a story-specific, edition-matched prompt at the end of an article converts better than header icons. For example: "Alerts like this one, on Telegram — @cyberalertx_ua".
- **Audience:** Threads and search arrivals, who are mostly single-article readers.
- **Change:**
  - add the CTA;
  - route all follow links through a logged first-party redirect such as `/go/telegram?ed=ua&from=article`, with no tracker;
  - record daily Telegram member counts and Threads follower counts as snapshots.
- **Expected behaviour:** readers who finish an article tap the follow link.
- **KPI:** follow clicks per article session, then member and follower change per week.
- **Duration / sample:** CTA on alternating weeks for 4 weeks. At about 30–50 real article sessions a week it will only detect large effects (≥3×), so pair it with A.
- **Success / failure:** success is a click rate at least 3× the header icons' and a net gain in members. Failure is no difference.
- **Cost / risk:** low; low risk, nothing intrusive.

**C. Threads post format test, UA first**
- **Hypothesis:** with 0 followers, reach depends on Threads' algorithm, which (by Meta's own guidance) tends to favour self-contained posts. A post carrying the actionable sentence with the link in a reply gets more views and follows than the current link card.
- **Change:** alternate formats by day; keep the same stories and the same volume.
- **KPI:** views per post [P], measured at 48 h. Secondary: link clicks [P] and followers [P].
- **Duration / sample:** 3 weeks, about 30 posts per format per account.
- **Success / failure:** success is median views at least 1.5× with clicks not falling, and the first followers arriving. Failure is no difference, or clicks falling by half or more.
- **Cost / risk:** a small change to the publisher's format; no change to volume or thresholds; publishing frequency is untouched.

**Also considered (lower priority):**
- **D.** A Telegram daily digest plus critical-only alerts, instead of about 15 posts a day, for a 12-member audience. KPI: member churn, from daily count snapshots.
- **E.** A UA-edition landing page for Ukrainian-sourced stories, aimed at Ukrainian search.

## 8. Data gaps
1. **Returning visitors and retention:** not computable (daily salt, by design).
2. **Telegram traffic and follow clicks:** invisible; there are no UTM tags and no redirect counting.
3. **Telegram post views and member history:** not available from the Bot API.
4. **No Search Console or Bing Webmaster data:** no rankings, impressions or queries.
5. **Unfiltered automation:**
   - Singapore and zh-language traffic, plus Facebook referrals that look automated, inflate visitors and sessions;
   - the automation filter needs 10 or more days of history, so 7-day reports are unfiltered;
   - device mix flips between windows (mobile 40% vs 4%).
6. **No Core Web Vitals field data.**
7. **RSS readership is unknown;** the one heavy poller is unidentified.
8. **Threads shows 0 followers on both accounts [P].** Worth confirming in the app.

## 9. Recommended next implementation
1. **Sitemap and soft-404 fix (Experiment A):** highest leverage, low risk, and measurable today from the crawl logs.
2. **Measurement plumbing, before any conversion work:**
   - UTM tags on Telegram and Threads post links;
   - a logged first-party `/go/` redirect for follow links;
   - a daily snapshot job recording Telegram member counts and Threads follower counts and views.
3. **Search Console and Bing Webmaster verification:** you'd need to do this.
4. **Then run Experiments B and C.**

For the record, the only external calls were read-only:
- Telegram `getChat` and `getChatMemberCount`;
- Threads Insights GETs through the app's account store;
- public page fetches.

No tokens were printed or stored. The working files were temporary and were not kept.


---

# Measurement update: 2 Dec 2026, Growth Phase 1

What changed after the baseline, and what can now be measured. The same labels
apply: **[P]** platform-reported, **[M]** site-measured, **[E]** estimate, and
**unavailable** where a source gave no answer.

**The baseline numbers are not verified human counts.** 5,324 sessions and
10,922 pageviews (28 days) [M] are counts after an automation filter. The
baseline itself estimates a few dozen engaged readers a week [E].

## What was fixed (baseline §4, items 1–3)

| Baseline finding | Change | Effect |
|---|---|---|
| The sitemap sometimes had no articles | Built by the API from a full inventory, validated, stored, and served as last known good | Never partial: either the last valid copy or a 503 |
| The sitemap covered 200 stories per edition out of about 2,850 | The inventory covers the archive (`items.json` + Postgres) | In production: 5,211 URLs, made of 10 static pages, 2,344 EN and 2,857 UA article URLs, from 2,861 stories [M] |
| Articles older than about 2 weeks answered "not found" | `/posts/<id>` reads the Postgres archive | In production, a 13 May 2026 story answers 200 again |
| "Not available in this language" pages were soft 404s | Real 404, noindex, no canonical; links to the edition that exists; the switch no longer links to them | 517 UA-only stories no longer produce a crawlable EN page |

## What is now measurable (baseline §8, gaps 2–3)

| Gap | Now | Where |
|---|---|---|
| Telegram-driven traffic | New posts tag the article button `utm_source=telegram&utm_medium=social&utm_campaign=<edition>` | Site analytics [M], from the first post after the deploy |
| Threads-driven traffic | New posts tag the article link `utm_source=threads&utm_medium=social[&utm_campaign=<edition>]`, if it fits the 500-character limit | Site analytics [M]; Threads Insights `clicks` [P] |
| Follow clicks | Header, menu, footer and homepage follow links go through `/go/<platform>`; hourly aggregate counts split into likely-human, unverified, crawler and prefetch | `data/metrics/follow_clicks.json` [M]; `likely_human` is an estimate [E] |
| Member and follower history | Daily snapshot per account and Kyiv date | `data/metrics/channel_snapshots.json` [P] |

Still not measurable:

- returning visitors (daily salt, by design);
- Telegram post views (not in the Bot API);
- Search Console and Bing data (needs the owner's verification, see [SEARCH_CONSOLES.md](SEARCH_CONSOLES.md));
- Core Web Vitals field data;
- RSS subscribers.

## First readings (2 Dec 2026, before the deploy)

Read-only, through the snapshot code against the live APIs, written to a
scratch store:

| Account | Members / followers [P] | Previous Kyiv day (1 Dec) [P] |
|---|---|---|
| Telegram `@cyberalertx_en` | 8 members | Post views not available from the Bot API |
| Telegram `@cyberalertx_ua` | 4 members | Post views not available from the Bot API |
| Threads `@cyberalertx` | 0 followers | 81 views, 0 likes, 0 replies, 0 reposts, 0 quotes, 0 link clicks |
| Threads `@cyberalertx_ua` | 0 followers | 456 views, 1 like, 1 reply, 0 reposts, 0 quotes, 8 link clicks |

Threads reports 0 followers for both accounts, today and in the baseline. That
is the platform's own answer, not a failed request.

## Production status (2 Dec 2026, release `20261202-1724-35409d4`)

Deployed at 17:29:36 Kyiv from commit `35409d4`, after CI passed. The checks
below were made on production after the deploy.

### Sitemap [M]

`https://cyberalertx.com/sitemap.xml` answers 200 `application/xml`. It was
built at 17:29:40 Kyiv in 2.0 s and is 1.83 MB.

| | URLs |
|---|---|
| Edition homes and topic pages | 10 |
| EN article editions | 2,344 |
| UA article editions | 2,857 |
| **Total** | **5,211** |

- **Stories.** 2,861 stories: 2,340 in both editions, 517 UA only, 4 EN only.
  The oldest is from 13 May 2026.
- **Structure.** No duplicate, query-string or foreign URL. hreflang links
  appear only where both editions exist.
- **Against the full archive.** The archive has 3,316 stories (200 live plus
  Postgres). Every edition with a published AI render is listed. Two kinds
  are not:
  - EN editions of Ukrainian-source stories (574), which the EN edition never
    carries;
  - editions with no AI render (EN 398, UA 459).
- **Sample.** 30 of 30 sampled URLs, including the four oldest, answer 200
  with their own canonical.
- **Fallback.** The sitemap keeps its last good copy:
  - A database timeout, an incomplete inventory, a 96% drop and an empty
    inventory were each refused. The previous copy kept serving unchanged.
    This was tested in an isolated store on production data.
  - Only when no copy exists does `/sitemap.xml` answer 503 (no-store,
    Retry-After).
  - One remaining case answers 500 instead (OPEN_ISSUES O86).
- **Pages left out.** Live stories without an AI render yet are served with
  the rule-based fallback, but are not in the sitemap (O88).

### Missing editions [M]

- **Missing edition.** The EN URL of a UA-only story, and the UA URL of an
  EN-only story, answer a real HTTP 404:
  - `noindex`, no canonical, no alternates;
  - the page links to the edition that exists.
- **Bad addresses.** Unknown ids, malformed ids and unknown topics also
  answer 404.
- **Existing editions.** These answer 200 with their own canonical.
- **Tests.** The browser tests passed 18 of 18 against production, on
  desktop and mobile.

### Follow clicks through `/go` [M]

- **Destinations.** Each answers 302 with `Cache-Control: no-store` and
  `X-Robots-Tag: noindex, nofollow`:

  | Link | Goes to |
  |---|---|
  | `/go/telegram?ed=en` | `https://t.me/cyberalertx_en` |
  | `/go/telegram?ed=ua` | `https://t.me/cyberalertx_ua` |
  | `/go/threads?ed=en` | `https://www.threads.com/@cyberalertx` |
  | `/go/threads?ed=ua` | `https://www.threads.com/@cyberalertx_ua` |

- **Safety.**
  - An unknown platform answers 404, and `to=` or `url=` parameters are
    ignored.
  - HEAD requests redirect but are not counted.
  - The click endpoint `/internal/follow-click` answers 404 from outside.
- **What is stored.** Hourly counters only, with no IP address, user agent,
  cookie or referrer.

First counts (17:00–18:00 Kyiv, 2 Dec):

| Placement | likely_human [E] | crawler |
|---|---|---|
| Threads EN, header | 1 | 1 |
| Telegram EN, header | 0 | 2 |
| Telegram UA, menu | 0 | 1 |
| Threads EN, footer | 0 | 1 |
| Threads UA, homepage | 0 | 1 |

The six crawler requests are the verification requests themselves, made with
`curl`. The one likely-human click is the first real one.

### Campaign tags on new posts

The tags were checked with the deployed code on real stories and on stored
drafts, without publishing anything:

- **Telegram.** Every new button carries the tags, for example
  `https://cyberalertx.com/ua/threat/03939c1340568b5b?utm_source=telegram&utm_medium=social&utm_campaign=ua`.
  Corrections to old posts keep the plain link.
- **Threads.** The 34 stored drafts gave 67 posts across both editions. A 68th, one UA draft, was already over the limit and is never published. The 67 got:

  | Tags | EN | UA |
  |---|---|---|
  | All three tags | 28 | 26 |
  | Source and medium only | 6 | 5 |
  | Plain URL | 0 | 2 |

  The post's words never change, and every result stays within 500
  characters.
- **Landing.** A tagged visit lands on the article with the plain URL as its
  canonical.

The first scheduled publishing run after the deploy (18:16 Kyiv) posted one
story, `03939c1340568b5b`, to all four accounts. The Threads post texts were
read back through the Threads API without changing anything:

| Account | Length | Link in the post |
|---|---|---|
| Threads `@cyberalertx` | 489 | `https://cyberalertx.com/en/threat/03939c1340568b5b?utm_source=threads&utm_medium=social&utm_campaign=en` |
| Threads `@cyberalertx_ua` | 494 | `https://cyberalertx.com/ua/threat/03939c1340568b5b?utm_source=threads&utm_medium=social` (campaign tag left out to stay within 500) |

- **Telegram.** The EN and UA posts were sent by the same deployed code,
  which tags the button. The Bot API cannot read a sent message back, and the
  channels have no public web preview, so the button itself could not be
  inspected.
- **Old posts.** Threads posts from before the deploy still end with their
  plain links.

### Daily channel snapshot [P]

The first production snapshot was taken at 17:38 Kyiv, 2 Dec 2026. It is
stored in `data/metrics/channel_snapshots.json`.

| Account | Members / followers | Previous Kyiv day (1 Dec) |
|---|---|---|
| Telegram `@cyberalertx_en` | 8 members | Post views not available from the Bot API |
| Telegram `@cyberalertx_ua` | 4 members | Post views not available from the Bot API |
| Threads `@cyberalertx` | 0 followers | 81 views, 0 likes, 0 replies, 0 reposts, 0 quotes, 0 link clicks |
| Threads `@cyberalertx_ua` | 0 followers | 456 views, 1 like, 1 reply, 0 reposts, 0 quotes, 8 link clicks |

- **Duplicates.** A second run the same day kept all four records without
  fetching again.
- **Failures.** An isolated run with a broken token, a network failure and
  an unconfigured account stored `status: error` with the category, and no
  metric. Nothing was stored as 0, and no token text was written.
- **Retries.** A failed record is retried at most once an hour.
- **Schedule.** From 3 Dec, the snapshot is taken by the existing
  token-maintenance timer at 04:40 Kyiv.

### Data integrity

The deploy changed no publishing state:

- **Jobs.** At the switch there were 1,672 jobs. None was created, changed
  or published until the first scheduled run at 18:16. That run planned 8 new
  jobs and published 7, at the normal pace and limits:
  - 3 website entries;
  - Telegram EN and UA;
  - Threads EN and UA.

  There are now 1,680 jobs.
- **Ledgers.** `publish_jobs.json`, `telegram_published.jsonl` (3,361
  entries), `threads_accounts.json` and `threads_editorial.json` were last
  written before it.
- **Settings and schedules.** `.env` dates from 26 Nov. The publish,
  generation and token timers and their unit files are unchanged.
- **Waiting jobs.** The five Telegram jobs that were waiting before the
  deploy were not touched by it.
- **No changes to old posts.** No post was edited, retried or cancelled.

### Still open after this release

- **Search consoles.** Google Search Console and Bing Webmaster Tools need the
  owner's accounts and a DNS record. See [SEARCH_CONSOLES.md](SEARCH_CONSOLES.md).
- **Release register, O86–O89.**
  - O86: a sitemap body cut mid-transfer gives 500.
  - O87: `/go` sends two Referrer-Policy headers.
  - O88: fallback-render pages are indexable but not in the sitemap.
  - O89: a new edition's first regenerated page can carry the not-found head
    for a few minutes.
- **Followers.** Threads reports 0 followers for both accounts.
- **Unavailable.** Telegram post views (not in the Bot API).

## Next experiment

The baseline's Experiment B, an article-end follow CTA, now has its
instrument: `from=article` on `/go` is reserved for it. It is not part of this
release. Run it after two weeks of `/go` header, menu, footer and homepage
counts and daily snapshots, so the CTA has a baseline to beat. Experiment A
(organic discovery) starts now and is read from Googlebot article fetches
[M], plus Search Console once verified.
