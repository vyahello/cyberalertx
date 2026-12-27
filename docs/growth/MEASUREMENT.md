# Growth measurement: what is measured, how, and what is kept

Three first-party measurements, added in Growth Phase 1 (2 Dec 2026): campaign tags,
follow clicks and a daily channel snapshot. They work without scripts or cookies.

The site also has two older sources, which this page does not change:

- **Visitor statistics** from the nginx log, `server.analytics`
  ([server/README.md](../../server/README.md#visitor-analytics)).
- **Umami Cloud**, a cookieless page counter loaded from `cloud.umami.is` since May
  2026. It is the site's only third-party script, and it is present only when
  `NEXT_PUBLIC_UMAMI_WEBSITE_ID` is set at build time.

Every number below carries one of these labels:

- **[P] platform-reported:** returned by Telegram's or Threads' own API.
- **[M] site-measured:** counted by our own server.
- **[E] estimate:** an inference, not a count.
- **unavailable:** the source did not answer. It is stored as such, never as 0.

## 1. Campaign tags on new Telegram and Threads posts (C1)

The article link in each new post carries `utm_*` tags. The nightly
nginx-log analytics (`server/analytics`) reads them from the first page view of
a visit.

| Platform | Where the link is | Tags |
|---|---|---|
| Telegram | the "Read the full analysis" button (the post text has no link) | `utm_source=telegram&utm_medium=social&utm_campaign=<en\|ua>` |
| Threads | the last line of the post | `utm_source=threads&utm_medium=social&utm_campaign=<en\|ua>` |

`utm_campaign` is the edition, which is also the account that posted it.

Examples:

```
https://cyberalertx.com/en/threat/7818bac7e14a612a?utm_source=telegram&utm_medium=social&utm_campaign=en
https://cyberalertx.com/ua/threat/2c67222b1baf0312?utm_source=threads&utm_medium=social&utm_campaign=ua
```

- **Destination.** The link points straight at the article in the post's own
  edition. There is no shortener and no redirect.
- **Canonical URL.** The article's canonical never carries the parameters.
  Next.js builds it from the route, so a tagged visit cannot create a second
  indexable URL.
- **Threads length limit (500).** Threads posts are written, checked and
  length-budgeted with the plain URL, exactly as before. Only then is the URL
  swapped for the longest tagged variant that still fits:
  1. all three tags;
  2. source and medium only;
  3. the plain URL.

  The words of a post never change. On 34 stored drafts, the full tags fit
  about 80% and source plus medium about 94% (estimate [E]).
- **Old posts.** Posts published before this release are never edited. The
  operator caption-correction tool (`tools.publish edit-caption`) keeps the
  buttons a post was sent with.
- **Code.** `cyberalertx/publish/links.py`, `render_buttons()` in
  `publish/format.py`, and `with_tracked_link()` in `threads/format.py`.

## 2. Follow clicks through `/go` (C2)

Every Telegram and Threads follow link on the site points at a first-party
redirect, `/go/<platform>?ed=<en|ua>&from=<placement>`. The link labels are
unchanged. RSS links stay direct.

| Placement | Where |
|---|---|
| `header` | desktop header icons |
| `menu` | mobile menu rows |
| `footer` | footer follow column and the other edition's line (`ed` is then the other edition) |
| `homepage` | the homepage follow band |
| `article` | the follow prompt at the end of every article, with the article's id (`story`) |
| `profile` | the links in our own Threads bios, pinned posts and Telegram channel descriptions ([CHANNEL_PROFILES.md](CHANNEL_PROFILES.md)) |

How a click is handled:

- **Allowlist only.** The platform must be `telegram` or `threads`. The
  destination always comes from the site's configuration (`lib/site.ts`), so no
  request parameter can choose where the redirect goes. Anything else returns
  404.
- **The redirect.** `302` with `Cache-Control: no-store`, so every click
  reaches the counter. `robots.txt` disallows `/go/`. nginx sends exactly
  one `Referrer-Policy: no-referrer` on `/go/` (the rest of the site keeps
  `strict-origin-when-cross-origin`), so the destination receives no
  referrer at all (OPEN_ISSUES O87, fixed 2 Dec 2026).
- **What is recorded.** The click is reported server to server, on the loopback
  interface, to the API's `/internal/follow-click`. nginx does not route
  `/internal`, and the API also refuses non-loopback peers. The API adds 1 to
  an hourly counter, in Kyiv local time:

  ```
  bucket x platform x edition x placement x optional story id
    -> requests, likely_human, unverified, crawler, prefetch
  ```

- **Classes.** Each click falls into one class:
  - `crawler`: a known bot or link-preview fetcher, or no user agent;
  - `prefetch`: a speculative browser fetch;
  - `likely_human`: a top-level navigation the user started (`Sec-Fetch-User: ?1`, or navigate + document);
  - `unverified`: none of the above.

  The headers that decide the class are read once and dropped. `likely_human`
  is an estimate [E], not a verified person.
- **What is not counted.** HEAD requests, and requests with an unknown `ed` or
  `from`. Those still redirect.

Stored in `$APP_HOME/data/metrics/follow_clicks.json`. Read it with:

```
cd "$APP_HOME" && venv/bin/python -c "
from pathlib import Path; from cyberalertx.config import DATA_DIR
from cyberalertx.metrics.follow import FollowStore
import json; print(json.dumps(FollowStore(Path(DATA_DIR)/'metrics').summary(), indent=1))"
```

## 3. Daily channel snapshot (C3)

There is one record per account per Kyiv calendar date. It is taken by the
existing daily Threads token-maintenance timer
(`cyberalertx-threads-tokens.timer`, 04:40 Kyiv, plus up to 15 minutes of
random delay). The timer itself is unchanged; the snapshot runs at the end of
`python -m cyberalertx.tools.threads maintain`.

| Account | Metrics [P] | Source |
|---|---|---|
| Telegram `@cyberalertx_en`, `@cyberalertx_ua` | `members` | Bot API `getChatMemberCount` |
| Threads `@cyberalertx`, `@cyberalertx_ua` | `followers`: current total | Threads Insights `followers_count` |
| | `views`, `likes`, `replies`, `reposts`, `quotes`, `clicks`: for the previous Kyiv day, a complete day | Threads Insights, account level |

- **Idempotent.** A date with a successful record is never fetched again. A
  failed or partial record may be retried, at most once an hour. Telegram post
  views are not available from the Bot API, so they are not recorded.
- **Failures.** A failure is stored with a short category: `auth`,
  `rate_limit`, `network`, `permission`, `unavailable`, `invalid_response` or
  `not_configured`. It is never stored as 0.
  - When the whole account fails, the record is `status: error` with no
    metrics and the category under `errors.all`.
  - When only some Threads metrics fail, the record is `status: partial`; each
    failed metric is `null`, with its category under `errors.<metric>`.

  A snapshot failure never changes the maintenance timer's result.
- **Credentials.** It uses the existing credentials: the Telegram bot token,
  and the Threads account tokens from the encrypted account store. Tokens are
  never printed, logged or stored, and error texts are scrubbed.
- **Read only.** Nothing is posted, edited or reconfigured.

Stored in `$APP_HOME/data/metrics/channel_snapshots.json`. Commands:

```
venv/bin/python -m cyberalertx.tools.channel_snapshot --show --days 14   # read the records
venv/bin/python -m cyberalertx.tools.channel_snapshot                    # take today's (idempotent)
```

Run them from `$APP_ROOT/current`, with the environment loaded through
`ops/release/loadenv.sh`.

## 4. Privacy (C4)

- **No advertising or cross-site tracking.** No Google Analytics, no pixels, no
  cookies, no fingerprinting. The one third-party service is Umami Cloud (above), which
  receives page views without cookies.
- **The `/go` counter** stores counts only. It stores no IP address, user
  agent, cookie, referrer or identifier of any kind. The optional `story` is
  an article id, which identifies content, not a reader.
- **The snapshot** stores account-level totals published by the platforms.
- **Diagnostics** contain metric names, counts and error categories, never
  secrets. The sitemap diagnostics (`data/seo/last_attempt.json`) contain
  counts and reasons. Archive errors replace any database URL with
  `<database url>`.
- **nginx access logs** record every request, including `/go`, as they always
  have. This release does not change them, or the analytics ingest that reads
  them (`server/README.md`; visitors there are daily-salted hashes).

### Retention

| Data | Kept for |
|---|---|
| Follow-click buckets (`follow_clicks.json`) | 400 days, rolling; older hourly buckets are deleted on the next write |
| Channel snapshots (`channel_snapshots.json`) | 730 days, rolling |
| Sitemap store (`data/seo/`) | one current copy plus the last attempt's diagnostics |

All three live in the persistent data directory and are included in the
nightly data backup.

## 5. Reading the numbers honestly

- **Site sessions are not people.** The 28-day baseline of 5,324 sessions and
  10,922 pageviews [M] is a count after an automation filter. It is not a
  verified count of human readers. The baseline analysis estimates a few dozen
  engaged readers a week [E].
- **Tagged visits.** A UTM-tagged visit shows that a request arrived with the
  tag. In-app browsers and link previews also send tagged requests. The
  analytics bot filter applies to them as to any other visit.
- **`/go` counts.** `likely_human` is the closest figure to "a person tapped
  follow". It still is not a follow: Telegram and Threads report whether
  anyone actually joined, in the next day's snapshot.
