# Server: host configuration and reference

Files in this folder are installed on the production host (systemd units,
nginx, logrotate, the backup script) or run there (`server.analytics`). This file
is the reference for units, logs, visitor analytics, maintenance commands and
troubleshooting.

**Everyday checks, releases, rollback, backups and recovery** are in
[docs/operations/OPERATIONS.md](../docs/operations/OPERATIONS.md). How the parts
fit together is in [docs/architecture.md](../docs/architecture.md).

| Section | |
|---|---|
| [What runs on the server](#what-runs-on-the-server) | units, timers, which of them call the AI |
| [Writing briefs](#writing-briefs) | the hourly run, manual runs, deleting a post |
| [Telegram publishing](#telegram-publishing) | setup, control, inspection |
| [Social previews](#social-previews-open-graph) | share cards and their three caches |
| [Service control](#service-control) and [Logs](#logs) | daily commands |
| [Visitor analytics](#visitor-analytics) | reports, log format, bot filtering |
| [Troubleshooting](#troubleshooting) | symptoms and fixes |
| [Admin access](#admin-access) | how `/admin` is protected |

```
server/
├── README.md                              this file
├── systemd/                               source of truth for /etc/systemd/system
│   ├── cyberalertx-api.service            FastAPI on 127.0.0.1:8000
│   ├── cyberalertx-run.service            ingest loop (every 30 min)
│   ├── cyberalertx-frontend.service       Next.js on 127.0.0.1:3000
│   ├── cyberalertx-generate.service       AI render one-shot, then the media run (illustrations)
│   ├── cyberalertx-generate.timer         hourly (:00, up to 3 min random delay)
│   ├── cyberalertx-telegram.service       publication queue one-shot: Telegram and Threads
│   ├── cyberalertx-telegram.service.d/
│   │   └── stage-c-hold.conf              ConditionPathExists=…/STAGE_D_AUTHORIZED (emergency switch)
│   ├── cyberalertx-telegram.timer         10×/day at :15 (00, 06, 08 … 22, server time)
│   ├── cyberalertx-sitemap.service        sitemap build one-shot
│   ├── cyberalertx-sitemap.timer          hourly at :20
│   ├── cyberalertx-threads-tokens.service Threads token check and refresh, then the channel snapshot
│   ├── cyberalertx-threads-tokens.timer   daily 04:40
│   ├── cyberalertx-analytics.service      visitor-stats ingest one-shot
│   └── cyberalertx-analytics.timer        daily 03:00
├── nginx/
│   ├── cyberalertx.conf                   reverse proxy + SSL
│   └── analytics-log-format.conf          http-level JSON log_format (goes in conf.d/)
├── logrotate/
│   └── cyberalertx-access                 365-day rotation for the dedicated log
├── analytics/                             visitor analytics package (python -m server.analytics)
├── scripts/
│   └── refresh_feed.py                    old reset script: deletes the archive, do not run (see below)
├── setup.sh                               one-time bootstrap of a FRESH host (run as root)
└── backup.sh                              daily data/ archive and database dump (installed as /usr/local/bin/cax-backup)
```

Release tooling (switch, idle-wait, timers, the `.env` loader) is in
[`ops/release/`](../ops/release/), and the database container in
[`ops/postgres/`](../ops/postgres/). Commands below that need the production
environment run from the active release and load `.env` with
`ops/release/loadenv.sh` — never `source .env` (an unquoted value breaks the
shell parse and silently drops later variables). The old `server/deploy.sh` (git pull + build
in the checkout + restart) was removed on 5 Nov 2026: production runs from
immutable releases, and that script would have bypassed them (O33).

---

## What runs on the server

Every unit except analytics loads `$APP_HOME/.env`. All of them run code
from the active release, `$APP_ROOT/current`. Data lives in `$APP_HOME/data`
(each release's `data` is a symlink to it). PostgreSQL 17 runs in the Docker
container `cyberalertx-postgres` on `127.0.0.1:5442`. Times are the server's local
time, Europe/Kyiv.

| Unit | Type | Cadence | What it does | Calls the AI? |
|---|---|---|---|---|
| `cyberalertx-api` | simple | always on | FastAPI on `127.0.0.1:8000`: `/posts`, `/healthz`, `/feedback`, `/admin`, the sitemap and operator alerts. Reads JSON first; older articles come from Postgres. | No |
| `cyberalertx-run` | simple | every 30 min | Ingest cycle: RSS fetch → relevance → categories/audience/evidence → dedup → upsert (JSON + Postgres). Failing feeds back off (`last_error` on `/admin/sources`). | No |
| `cyberalertx-frontend` | simple | always on | Next.js production server on `127.0.0.1:3000` (SSR + ISR). | No |
| `cyberalertx-generate.service` | oneshot | hourly timer | `generate --limit 1 --use-llm`: writes the missing editions of the most important waiting story and scores them (review mode `flag`). Then `tools.media run --max-calls 25` draws missing story illustrations (SVG, no AI, no network). | **Yes** |
| `cyberalertx-telegram.service` | oneshot | 10×/day timer | `tools.publish cycle --send --limit 1`: at most one post per channel per run, on Telegram and Threads, with the story illustration. Runs only while the `STAGE_D_AUTHORIZED` marker exists. | **Yes**, for Threads posts |
| `cyberalertx-sitemap.service` | oneshot | hourly at :20 | `tools.sitemap build`: rebuilds and validates the sitemap from the whole archive. | No |
| `cyberalertx-threads-tokens.service` | oneshot | daily 04:40 | Checks and renews the Threads tokens, then records the size of every channel. Never posts. | No |
| `cyberalertx-analytics.service` | oneshot | daily 03:00 | Pulls new nginx log lines into `data/analytics.sqlite3` (idempotent). | No |

The host has 2 CPU cores and 3.8 GB of memory. Watch it with `systemd-cgtop`. The
frontend is the largest service: up to about 900 MB, which includes the files it
caches. The API uses about 230 MB. Do not run `next dev` or a second build here
while a release is being built.

---

## Fresh host bootstrap (not for the production host)

`setup.sh` (as root, on a new Ubuntu 24.04 box) creates the app user, hardens
SSH, sets up the firewall, installs Python, Node 20, nginx and git, and clones
the repository to `/home/<user>/cax`. It does not build or start anything.
Then follow [docs/operations/OPERATIONS.md](../docs/operations/OPERATIONS.md):
`.env` (mode 600), build the first release, migrations from that release,
install `server/systemd/*` (with the Telegram drop-in), nginx, the Cloudflare
origin certificate and the backup cron (`0 3 * * * cax /usr/local/bin/cax-backup`).

---

## Updating production

Never `git pull` and restart in the checkout. Build a new immutable release
from a reviewed commit and switch to it:
[docs/operations/OPERATIONS.md](../docs/operations/OPERATIONS.md) §3–§4.

---

## Writing briefs

Two processes call Claude, and no other does:

| Process | Writes | When |
|---|---|---|
| `cyberalertx-generate` | the EN and UA briefs | hourly, one story per run |
| `cyberalertx-telegram` | the Threads posts | during a publishing run, when a Threads post is due |

Both use the Claude CLI with the app user's subscription login. Model and effort are
pinned in code (`claude-opus-5-5`, `high`) and can be changed with
`CYBERALERTX_CLAUDE_CLI_MODEL` and `CYBERALERTX_CLAUDE_CLI_EFFORT`. A call may take
120 seconds. There is no charge per brief, but the subscription's usage limits apply;
`/admin/usage` shows every call. With `CYBERALERTX_AI_PROVIDER=anthropic` the same
work is billed to `ANTHROPIC_API_KEY` instead.

### The hourly run

`generate --limit 1 --use-llm`. If no story needs a brief, nothing is called. How the
story is chosen, and how a failing edition backs off, is described in
[OPERATIONS.md §8](../docs/operations/OPERATIONS.md#8-services).

```bash
systemctl list-timers --no-pager | grep generate                       # last and next run
sudo journalctl -u cyberalertx-generate.service --since "24h ago"      # what each run did
sudo systemctl start cyberalertx-generate.service                      # run now
sudo systemctl disable --now cyberalertx-generate.timer                # pause
sudo systemctl enable --now  cyberalertx-generate.timer                # resume
```

Changing the cadence or batch size is a unit change: edit
`server/systemd/cyberalertx-generate.{timer,service}` in the repository, review,
install the file, then `sudo systemctl daemon-reload && sudo systemctl restart
cyberalertx-generate.timer`.

### A manual run

```bash
cd $APP_ROOT/current && source venv/bin/activate && . ops/release/loadenv.sh && loadenv $APP_HOME/.env

python -m cyberalertx.main generate --limit 5 --use-llm --dry-run   # what would be written; no AI call
python -m cyberalertx.main generate --limit 5 --use-llm             # write it
```

Existing briefs keep their text after a prompt change. To rewrite them, use
`generate --refresh --limit N --use-llm`, with `--dry-run` first. It replaces one
brief at a time, so the site never empties.

### Delete a post — `delete_post`

Sometimes a non-security item slips through the relevance filter and
shows up in the feed. Remove it from every store with one command:

```bash
ssh <user>@<your-domain>
cd $APP_ROOT/current && source venv/bin/activate && . ops/release/loadenv.sh && loadenv $APP_HOME/.env

# By URL (paste from browser)
python -m cyberalertx.tools.delete_post https://<your-domain>/ua/threat/<fingerprint>

# By fingerprint (16 hex chars)
python -m cyberalertx.tools.delete_post <fingerprint>

# Multiple at once
python -m cyberalertx.tools.delete_post <fingerprint> <fingerprint2>

# Preview first (no writes)
python -m cyberalertx.tools.delete_post --dry-run https://<your-domain>/ua/threat/<fingerprint>
```

The tool removes the fingerprint from `items.json`, `threat_posts.json`,
PG `news_items`, and PG `threat_posts`. Idempotent — running twice is
safe.

The home page refreshes within about a minute and the article page within five.
Cloudflare might serve a cached copy a few minutes longer; purge it in the dashboard
if it must disappear at once. Posts already sent to Telegram or Threads stay there.

### Do not run `refresh_feed.py`

> **This script deletes the article archive.** It keeps the newest 20 stories and
> removes every other row from PostgreSQL `news_items`, then empties `threat_posts` in
> both stores. It was written in May, when the site held 20 stories and the database
> was only a copy. Today PostgreSQL is the only store of older stories. After a prompt
> change, use `generate --refresh` (above).

---

## Telegram publishing

The publication engine (`cyberalertx/publish/`,
[PUBLICATION_ENGINE.md](../docs/publish/PUBLICATION_ENGINE.md)) posts
already-rendered stories to the EN and UA channels. Like AI rendering, it is a
**timer-fired one-shot**. Telegram posts are formatted from the stored brief, with no
AI call; the same run also serves Threads, whose posts are written by Claude
([THREADS_SETUP.md](../docs/threads/THREADS_SETUP.md)). Runs are idempotent:
deterministic job ids plus the ledger `data/telegram_published.jsonl` mean
re-runs and reboot catch-ups never double-post.

### What gets published

A story gets a Telegram job per channel when **all** of these hold:
- it was published within the last 48 h;
- `source_tier ∈ {trusted, verified}`;
- the language gate passes (EN channel: English sources; UA channel: English
  sources in UA translation plus Ukrainian sources);
- `threat_level ≥ CYBERALERTX_TELEGRAM_MIN_LEVEL` or the action is urgent;
- it is not already in the ledger.

It is sent when its edition is rendered and approved **and** its illustration
exists. The post is a photo (`/media/{asset}/telegram.png`) with the caption.

### Setup (once)

1. In Telegram, create the bot with **@BotFather** and add it as an
   **administrator** of each channel.
2. In `.env` (mode 600), set `CYBERALERTX_TELEGRAM_BOT_TOKEN`,
   `CYBERALERTX_TELEGRAM_CHANNEL_EN` and `CYBERALERTX_TELEGRAM_CHANNEL_UA`.
   Optional: `CYBERALERTX_TELEGRAM_MIN_LEVEL` (default `High`; production uses
   `Medium`).
3. Check it without sending anything:
   ```bash
   cd $APP_ROOT/current && . ops/release/loadenv.sh && loadenv $APP_HOME/.env
   venv/bin/python -m cyberalertx.tools.publish check-telegram   # bot identity, rights per channel
   venv/bin/python -m cyberalertx.tools.publish cycle            # preview: no --send = nothing sent
   ```
4. Activate: `sudo bash $OPS_TOOLS/telegram_activate.sh activate` (the root-owned
   installed copy, `$OPS_TOOLS=/usr/local/lib/cyberalertx/stagec-tools`).
   It installs the unit, cancels the backlog, creates the marker and enables
   the timer ([OPERATIONS.md §7](../docs/operations/OPERATIONS.md#7-telegram-and-threads)).

### Control and inspection

| Action | Command |
|---|---|
| Status | `sudo bash $OPS_TOOLS/telegram_activate.sh check` |
| **Emergency stop** | `sudo bash $OPS_TOOLS/telegram_activate.sh deactivate` |
| Next run | `systemctl list-timers --no-pager \| grep telegram` |
| Last runs | `sudo journalctl -u cyberalertx-telegram.service --since "24h ago"` |
| Jobs | `venv/bin/python -m cyberalertx.tools.publish status \| pending \| failed \| unknown` |
| What has been sent | `tail $APP_HOME/data/telegram_published.jsonl` |

Re-sending a post is deliberate: `tools.publish retry JOB` for a failed or
cancelled job. Never edit the ledger to force a resend.

---

## Social previews (Open Graph)

The link card that Telegram / X / Slack / LinkedIn show when someone shares a
page comes from the page's `og:*` meta tags. These are **baked at build /
render time**, and three independent caches sit in front of them — so a change
isn't visible until all three are busted. Skipping a step is the usual reason
"I fixed it but it still shows the old card".

### What controls the card

| Page | Card source |
|---|---|
| `/{locale}` (home) | `app/[locale]/layout.tsx` → `generateMetadata` (per-locale image + tagline) |
| `/{locale}/threat/{id}` | `app/[locale]/threat/[id]/page.tsx` → `generateMetadata` (article title + summary + locale image) |

Per-locale images live at `frontend/public/brand/og-image.png` (EN) and
`og-image-ua.png` (UA), generated from the SVG masters by `npm run brand:png`.

### Prerequisite — `NEXT_PUBLIC_SITE_URL`

OG image URLs must be **absolute** for crawlers to fetch them. Next.js builds
them from `metadataBase`, which reads `NEXT_PUBLIC_SITE_URL`. If it's unset the
base falls back to `http://localhost:3000` and every preview image 404s for the
outside world.

```bash
# Must print the production URL:
grep NEXT_PUBLIC_SITE_URL <app-dir>/.env <app-dir>/frontend/.env* 2>/dev/null
# If missing, add it where the frontend service reads env, then rebuild:
#   NEXT_PUBLIC_SITE_URL=https://<your-domain>
```

### Deploy an OG / metadata change (bust all three caches)

```bash
# 1. Ship it as a new release — OG tags are emitted at build/render time.
#    docs/operations/OPERATIONS.md §3–§4 (build, verify, switch).

# 2. Confirm the origin emits the right tags (bypasses every cache):
curl -s https://<your-domain>/ua/threat/<fingerprint> \
  | grep -iE 'og:(title|description|image|locale)'
#   expect: UA title + summary, og:image …/og-image-ua.png, og:locale uk_UA

# 3. Purge Cloudflare — it caches the HTML (with the old tags).
#    Dashboard → Caching → Configuration → Purge Everything (or single URL).

# 4. Refresh the messenger's OWN preview cache — the step people miss.
#    Telegram caches previews per-URL, basically forever. To force a re-fetch:
#      • Telegram: DM @WebpageBot the exact URL → it re-crawls + clears the cache
#      • X:        https://cards-dev.twitter.com/validator
#      • Facebook/LinkedIn: their post/link inspectors re-scrape on demand
```

If `curl` (step 2) shows the correct tags but the share preview is still old,
the origin is fine — it's purely a messenger/CDN cache (steps 3–4).

---

## Service control

Long-lived services:

| Action | Command |
|---|---|
| Status (all) | `systemctl status cyberalertx-api cyberalertx-run cyberalertx-frontend` |
| Start | `sudo systemctl start cyberalertx-api` |
| Stop | `sudo systemctl stop cyberalertx-api` |
| Restart | `sudo systemctl restart cyberalertx-api` |
| Enable at boot | `sudo systemctl enable cyberalertx-api` |
| Disable at boot | `sudo systemctl disable cyberalertx-api` |
| nginx reload | `sudo nginx -t && sudo systemctl reload nginx` |

AI generate timer:

| Action | Command |
|---|---|
| Show next fire | `systemctl list-timers --no-pager \| grep generate` |
| Timer status | `systemctl status cyberalertx-generate.timer` |
| Last fire result | `systemctl status cyberalertx-generate.service` |
| Trigger fire now | `sudo systemctl start cyberalertx-generate.service` |
| Pause auto-render | `sudo systemctl disable --now cyberalertx-generate.timer` |
| Resume auto-render | `sudo systemctl enable --now cyberalertx-generate.timer` |
| Adjust cadence | edit `/etc/systemd/system/cyberalertx-generate.timer` then `daemon-reload + restart cyberalertx-generate.timer` |

---

## Logs

```bash
# Live tail (Ctrl+C to exit)
sudo journalctl -u cyberalertx-api -f
sudo journalctl -u cyberalertx-run -f
sudo journalctl -u cyberalertx-frontend -f
sudo journalctl -u cyberalertx-generate.service -f    # AI render fires
sudo journalctl -u nginx -f

# Last N lines
sudo journalctl -u cyberalertx-api -n 100 --no-pager

# Since a time
sudo journalctl -u cyberalertx-run --since "1 hour ago"
sudo journalctl -u cyberalertx-run --since "YYYY-MM-DD HH:MM"

# Errors only
sudo journalctl -u cyberalertx-api -p err --no-pager

# Ingest cycles (2 per hour)
sudo journalctl -u cyberalertx-run --since "1 hour ago" | grep -c "cycle complete"

# Generate runs (24 per day)
sudo journalctl -u cyberalertx-generate.service --since "24 hours ago" | grep -c "Starting"

# nginx access / error logs
# This site has its own access log, one JSON object per line. The other sites on
# the host still use access.log.
sudo tail -f /var/log/nginx/cyberalertx-access.jsonl
sudo tail -f /var/log/nginx/error.log
```

---

## Visitor analytics

Self-hosted audience stats, read straight from the nginx access log by
`python -m server.analytics`. This tool needs no script in the page and no cookies,
and its data stays on the server. (The site separately loads Umami Cloud, a cookieless
page counter; see [MEASUREMENT.md](../docs/growth/MEASUREMENT.md).) Log lines are
parsed, classified and appended to a local SQLite store (`data/analytics.sqlite3`),
which answers questions about any period; the log files themselves are deleted after
365 days. A daily timer at 03:00 does the ingest; you just read reports.

**What it measures:** pageviews and their EN/UA split, top articles and entry
pages, acquisition channel (Telegram, search, social, direct), browser / OS /
device type, country, time-of-day and day-of-week patterns, 404s and 5xx,
latency percentiles, and a full accounting of bot and scanner traffic —
including scrapers that wear a browser User-Agent and are only detectable
across requests (see "The behavioural automation filter" below).

**What it cannot measure**, by design or by physics — the report says so itself
rather than guessing:

| Not measured | Why |
|---|---|
| Individual people | Visitors are salted daily hashes. The salt rotates at 04:00, so cross-day identity is not computable — "returning visitors" and retention curves are never printed. |
| Anything on legacy logs needing a client IP | Before the nginx change below, every request shows a *Cloudflare edge* IP, not a visitor. Unique-visitor counts are **suppressed, never estimated**, for those days. |
| Time on the last page of a visit | Nothing marks its end. Reported as "measured span", never "time on site". |
| Cached locale switches | Next.js App Router serves back/forward from its Router Cache and emits no request. No correction multiplier is applied — that would be inventing data. |
| iPhone / iPad models | Never exposed server-side. Brave counts as Chrome; iPads count as macOS. |

**Scoping — this touches one vhost only.** Other sites share this nginx
instance and this box. The change below
is confined to the cyberalertx `server` block: the http-level `access_log` is
untouched, so those three keep writing to `/var/log/nginx/access.log` with
byte-identical behaviour, and `/etc/logrotate.d/nginx` is never modified. The
tool reads only cyberalertx's own log, never signals or restarts a service, and
never writes to, truncates or rotates a log file.

### One-time: enable the extended log (nginx)

Everything the tool needs beyond the legacy format comes from one `log_format`
plus three directives in the vhost. Every failure mode here is a parse-time
`emerg` that `nginx -t` catches **before** the reload, and a failed reload
leaves the running config untouched — there is no window where any of the four
sites is down.

```bash
# 0. Snapshot to diff against afterwards.
sudo nginx -t
sudo nginx -T > /root/nginx-dump-before.txt

# 1. Back up the vhost. NOT into conf.d/ or sites-enabled/ — both are globbed
#    and a stray backup file would be loaded as config.
sudo cp -a /etc/nginx/sites-available/cyberalertx \
           /root/cyberalertx.vhost.bak.$(date +%F-%H%M%S)

# 2. Pre-create the log 0640 www-data:adm. Do NOT skip: nginx's master runs as
#    root and would otherwise create it root:root 0644 — world-readable, and it
#    now holds real visitor IPs — until the first nightly rotate fixes it.
sudo install -o www-data -g adm -m 0640 /dev/null \
     /var/log/nginx/cyberalertx-access.jsonl

# 3. Install the log_format, then test with nothing referencing it yet.
#    Defining a format is inert, so this step cannot affect any vhost.
sudo cp <app-dir>/server/nginx/analytics-log-format.conf \
        /etc/nginx/conf.d/cyberalertx-log.conf
sudo nginx -t

# 4. Install the vhost, then test. THIS IS THE GATE — a failure changes nothing.
sudo cp <app-dir>/server/nginx/cyberalertx.conf /etc/nginx/sites-available/cyberalertx
sudo nginx -t

# 5. Reload — NOT restart. restart drops in-flight connections on all four sites.
sudo systemctl reload nginx

# 6. Install the rotate config and dry-run it (-d changes nothing).
sudo cp <app-dir>/server/logrotate/cyberalertx-access /etc/logrotate.d/cyberalertx-access
sudo logrotate -d /etc/logrotate.d/cyberalertx-access
sudo logrotate -d /etc/logrotate.d/nginx 2>&1 | grep -i cyberalertx   # expect NO match

# 7. Verify the new log, through Cloudflare (not the origin).
curl -sI https://<your-domain>/en > /dev/null
sudo tail -n 1 /var/log/nginx/cyberalertx-access.jsonl | python3 -m json.tool

# 8. Verify the other three vhosts are untouched.
sudo tail -n 5 /var/log/nginx/access.log
# Repeat for each sibling vhost in /etc/nginx/sites-enabled/ — each must
# still answer exactly as it did before the reload.
curl -skI https://<sibling-vhost>/ | head -1

# 9. Confirm the diff is only what was intended.
sudo nginx -T > /root/nginx-dump-after.txt
sudo diff -u /root/nginx-dump-before.txt /root/nginx-dump-after.txt

# 10. Grant log read access to the analytics tool (see "Log access" below).
sudo usermod -aG adm <user>
```

Reading step 7's output:

| Symptom | Meaning | Fix |
|---|---|---|
| `ip` equals `pip` | `real_ip` is not firing | Check the `set_real_ip_from` block landed inside the `listen 443` server block |
| `ip` is your public IP (`curl -s https://ifconfig.me`), `pip` is a Cloudflare IP | Correct | — |
| `ray` populated, `cc` empty or `-` | **Cloudflare IP Geolocation is OFF** | Turn it on — see the note below. Country data is blank until you do |
| `ray` empty on your own request | You hit the origin directly, bypassing Cloudflare | Re-test against `https://<your-domain>`, not the VPS IP |
| The log stays empty while traffic flows | Traffic is arriving over IPv6 and being served by another vhost | See the IPv6 note below |

`nginx -t` prints two `[warn] protocol options redefined for 0.0.0.0:443 ...
sites-enabled/hoba` lines. Those are **pre-existing** and unrelated to this
change; they appear before it too.

**Rollback.** Remove the format and restore the vhost **together**, then test
once. Removing the format while the vhost still references it yields
`[emerg] unknown log format "cax_json"` and the reload is refused.

```bash
# Remove the format and restore the backed-up vhost in one go.
sudo rm -f /etc/nginx/conf.d/cyberalertx-log.conf
sudo cp -a /root/cyberalertx.vhost.bak.<TIMESTAMP> /etc/nginx/sites-available/cyberalertx

# Test, then reload only if the test passed.
sudo nginx -t && sudo systemctl reload nginx

# Prove you are back where you started (expect no output).
sudo diff -u /root/nginx-dump-before.txt <(sudo nginx -T)

# Optional: drop the rotate config too.
sudo rm -f /etc/logrotate.d/cyberalertx-access
```

The store keeps every event already ingested, so a rollback costs you new
extended fields going forward, not your history.

### Cloudflare: turn on IP Geolocation

The `country` dimension comes from the `CF-IPCountry` header, which Cloudflare
only sends when the **"Add visitor location headers"** Managed Transform (the
IP Geolocation toggle) is **ON**. It is free on every plan and needs no
Transform Rule of your own.

Cloudflare dashboard → your domain → **Rules → Settings → Add visitor location
headers** → enable.

Until it is on, `cc` is empty on every line and the report labels country as
unavailable rather than plotting a misleading zero. Three values are *not*
countries and are handled as such: `XX` (Cloudflare has no data), `T1` (Tor),
and empty (did not traverse Cloudflare, or the toggle is off).

### Daily use

```bash
cd $APP_ROOT/current && source venv/bin/activate && . ops/release/loadenv.sh && loadenv $APP_HOME/.env

# Nightly, from the timer: pull every new log line into the store.
python -m server.analytics ingest

# Same, but show what would happen and write nothing.
python -m server.analytics ingest --dry-run

# The default: last 30 days, terminal report.
python -m server.analytics

# Last 7 days, by day, with period-over-period deltas.
python -m server.analytics report --since 7d --compare

# Monthly view of everything ever stored, plus the all-time summary.
python -m server.analytics report --since all --by month --all-time

# One specific month.
python -m server.analytics report --since 2026-08-01 --until 2026-08-31

# Machine-readable, for piping.
python -m server.analytics report --since 7d --json > /tmp/audience.json

# A local HTML page to open in a browser.
python -m server.analytics report --since 30d --html data/analytics/report.html

# Cross-check the store against the raw logs, ignoring the database.
python -m server.analytics report --since 7d --from-logs

# What does the store actually hold?
python -m server.analytics status
```

The timer does the ingest for you:

```bash
# Enable the nightly ingest (once).
sudo systemctl enable --now cyberalertx-analytics.timer

# When does it next fire?
systemctl list-timers --no-pager | grep analytics

# Run it by hand right now.
sudo systemctl start cyberalertx-analytics.service
sudo journalctl -u cyberalertx-analytics.service -n 50 --no-pager
```

### Flags

Global — accepted by every subcommand:

| Flag | What it does | Example |
|---|---|---|
| `--db PATH` | The persistent store (default: `data/analytics.sqlite3`). | `--db /tmp/scratch.sqlite3` |
| `--tz ZONE` | Reporting timezone, IANA name (default: `Europe/Kyiv`). The log line's own offset is the instant; this is the wall clock it is shown in. | `--tz UTC` |
| `--no-color` | Force colour off. Also honoured: `NO_COLOR` (any value), `TERM=dumb`, non-tty stdout. | `--no-color` |
| `--color {auto,always,never}` | Colour policy (default: `auto`). `always` for `less -R`. `--no-color` wins. | `--color always` |
| `--ascii` | ASCII fallback for bars, sparklines and the heatmap. Auto-enabled when stdout is not UTF-8. | `--ascii` |
| `-v`, `-vv` | `-v` → INFO, `-vv` → DEBUG (default: WARNING). Goes to stderr, so `> report.txt` stays clean. | `-vv` |
| `-q`, `--quiet` | Suppress `[analytics]` progress lines. Errors still print. | `-q` |

`ingest` — reads logs, writes events. Additive; never modifies a log:

| Flag | What it does | Example |
|---|---|---|
| `--log PATH` | An explicit log file, plain or `.gz`. Repeatable. Highest-priority source. | `--log /var/log/nginx/cyberalertx-access.jsonl` |
| `--log-dir DIR` | Scanned for `cyberalertx-access.jsonl*` and `access.log*` (default: `/var/log/nginx`). | `--log-dir /var/log/nginx` |
| `--archive-dir DIR` | Scanned for date-named `*.log.gz` / `*.log` (default: `data/nginx-archive`). | `--archive-dir data/nginx-archive` |
| `--since WHEN` | Skip records older than this (default: `all`). | `--since 7d` |
| `--until WHEN` | Skip records newer than this (default: `now`). | `--until yesterday` |
| `--reingest` | Ignore the already-seen-file fast path and re-read everything. Safe and idempotent — a per-line unique index still blocks double-counting. Slow, not destructive. | `--reingest` |
| `--dry-run` | Parse, classify, count; write nothing. Prints what *would* be inserted. | `ingest --dry-run` |
| `--batch-size N` | Rows per transaction (default: `2000`). Tune only for memory. | `--batch-size 500` |

`report`:

| Flag | What it does | Example |
|---|---|---|
| `--since WHEN` | Start of the window, inclusive (default: `30d`). | `--since 2026-08-01` |
| `--until WHEN` | End of the window, inclusive (default: `now`). | `--until today` |
| `--by {day,week,month,year}` | Bucket for "Traffic over time" (default: `day`). | `--by month` |
| `--all-time` | Adds the all-time summary, covering the whole store regardless of `--since`. | `--all-time` |
| `--compare` | Period-over-period deltas against the preceding complete period. Partial periods are excluded. | `--since 7d --compare` |
| `--top N` | Rows per table before the `+N more` line (default: `10`). | `--top 25` |
| `--host HOST` | Vhost filter, repeatable or comma-separated (default: your two site hosts). `all` disables filtering and the report says so loudly. | `--host all` |
| `--include-bots` | Fold bot and agent traffic into the audience numbers. Every headline label flips to `(BOTS INCLUDED)`. | `--include-bots` |
| `--hard-only` | Count only hard navigations — reproduces the naive document-only number for cross-checking. | `--hard-only` |
| `--automation-threshold N` | Pageview floor for the behavioural automation filter (default: `100`). See "The behavioural automation filter" below before lowering it — under it you start deleting real returning readers. | `--automation-threshold 150` |
| `--no-automation-filter` | Switch that filter off entirely. Audience numbers then include any scraper wearing a plausible browser UA; the report says loudly that the filter did not run. | `--no-automation-filter` |
| `--rolling-salt N` | One salt across N days, enabling cross-day identity. Never silent: the report prints a privacy note when it is on. | `--rolling-salt 7` |
| `--json` | Emit the whole report as JSON on stdout instead of the terminal render. | `--json > /tmp/a.json` |
| `--html PATH` | Also write a self-contained HTML report. Opens offline; makes zero network requests. | `--html data/analytics/report.html` |
| `--from-logs` | Bypass the store and read logs directly for this one report. Slower, and limited to what logrotate still holds. | `--from-logs` |
| `--log`, `--log-dir`, `--archive-dir` | As for `ingest`. Only meaningful with `--from-logs`. | `--from-logs --log-dir /var/log/nginx` |

`status` takes no flags beyond the globals. It prints date coverage, row counts,
per-day capabilities (which dimensions actually existed that day), last ingest
time, and the database size on disk.

`--since` / `--until` accept: `7d`, `12h`, `6w`, `3m`, `1y`, `45min`; an ISO
date (`2026-08-19`, both ends inclusive); an ISO datetime; `today`, `yesterday`,
`now`, `all`.

Exit codes: `0` success — **including "nothing matched"**, since the end state
is what you asked for; `1` a real error (unreadable logs, corrupt database,
unwritable `--html`); `2` bad input (an unparseable `--since`, `--since` after
`--until`, no log files found at all).

### Expected numbers

Measured with `report --since 28d`, after bot filtering:

| 28 days ending | Pageviews | Sessions | Engaged sessions |
|---|---|---|---|
| 2 Dec 2026 | 10,922 | 5,324 | — |
| 27 Dec 2026 | 31,537 | 20,387 | 484 (2.4%) |

Read `engaged_sessions` and the channels for trends, not the totals. The December
rise is mostly automated traffic the filters do not catch yet: 46% of the sessions came
from China and Singapore, 39% sent a Chinese browser language, 97% were desktop, and
almost all opened a single page. In the same 28 days, visits from our own posts, search
and social links came to about 350 sessions. A sudden rise is a reason to check, in this
order:

1. Cloudflare provenance. A request from an address outside Cloudflare's ranges is a
   probe, not a person.
2. The `/healthz` exclusion, which must be by **path**: a monitor uses a real browser
   name and a real referrer.
3. Prefetch filtering, without which the EN and UA split drifts to 50/50.
4. The report's `SUSPECTED AUTOMATION` list, and the same window with
   `--no-automation-filter`.

### The behavioural automation filter

Classification is per request: Cloudflare provenance, then the User-Agent
signature, then the path. That catches everything that announces itself and
everything that skips the proxy, and it is structurally blind to the one thing
that separates a scraper from a reader here — what a single client did across
two thousand requests and fifteen days.

Measured on this site's own logs: one forged `iPhone OS 13_2_3` User-Agent (an
OS from 2019) arrived through Cloudflare from 788 different edge addresses, hit
380 paths on a ~10-minute cycle with no daily rhythm at all, fetched the `/en`
and `/ua` copy of the same article, and **never once requested a `/_next/`
chunk**. Every individual request looked like a person. With a second identity
polling `/` → `/en` around the clock it held 1 857 of 4 181 reported pageviews.

So after the per-request rules, a whole-window pass groups requests by
User-Agent and demotes an identity out of the audience **only when all three**
hold:

1. it produced **≥ 100 human pageviews** in the window (`--automation-threshold`);
2. it fetched **exactly zero** static assets across the whole window;
3. it was active on **≥ 5 days**.

Below **10 days** of data the pass suppresses itself and changes nothing, and
says so in the report.

**The asymmetry, and why the floor is high.** Fetching an asset *proves* a
browser; never fetching one is evidence only *at volume*. Cloudflare serves
`/_next/static` from the edge (immutable, cached a year) and the browser cache
serves it again, so a returning reader's page requests reach the origin alone:
61–64% of ordinary reader User-Agents here fetch **no** asset at all. Zero
assets is the *normal* condition of a real reader. Over 15 days the largest
innocent zero-asset User-Agent held 42 pageviews and the smaller of the two
scraper pools held 415 — a 9.9× gap with nothing inside it. A floor of 20 would
have destroyed 931 genuine pageviews across 32 real reader populations.
**Do not lower `--automation-threshold` without re-measuring that gap.**

**How it fails, in both directions** — the report prints all of this in its
footnotes, every run:

| Failure | Direction |
|---|---|
| The verdict is per **User-Agent string**, not per person, so a demoted string takes any real reader sending that exact string with it. | Deletes readers |
| A scraper that fetches **one asset per window** defeats the test entirely — one fetch exempts an identity. | Keeps bots |
| It is scoped to the report's window, so a different `--since` can reach a different verdict about the same User-Agent. | Both |
| Fetching assets never *whitelists* anything: `Baiduspider-render` fetches `/_next/static/chunks/*.js`, and the signature catalogue still outranks behaviour. | — |

It is a **report-time** judgement and is never written back into the store:
stored rows keep the per-request verdict, so `ingest --reingest` stays
reproducible and the rule can be revised as evidence accrues. The subtraction
appears as its own row in the DATA QUALITY funnel, and every demoted
User-Agent is named with its evidence under `SUSPECTED AUTOMATION (DEMOTED)` in
the automated appendix.

### Log access (the `adm` group)

nginx logs are `0640 www-data:adm`, so reading them needs `adm` membership:

```bash
# One time, then log out and back in.
sudo usermod -aG adm <user>
```

**Group membership only applies to NEW login sessions.** After running it, log
out and back in — or, for the current shell only, `newgrp adm`. Check with
`id -nG`. The systemd unit gets there its own way, via
`SupplementaryGroups=adm`, so the nightly timer works whether or not you ever
add yourself. If it is missing, the tool tells you exactly this and exits 1
rather than silently reporting zero.

### Legacy vs extended logs — read this before trusting a trend

The tool reads **both** the old combined-format `access.log` and the new
extended JSON log, in the same run and the same report, detecting the format
**per line** (a rotated file spans the reload boundary and legitimately holds
both). Every report opens with a `DATA COVERAGE` banner naming the exact date
range held and which dimensions were unavailable for part of it.

For days before the nginx change, these are **suppressed with a stated reason,
not zeroed**: country, unique visitors, sessions, bounce, pages/visit, duration,
the language × locale matrix, all client-hint dimensions, the
hard/soft/prefetch split, and all latency. Still available on legacy days:
pageviews, locale split, top articles, entry pages, 404s, acquisition channel,
browser/OS/device from the User-Agent, time-of-day — and, importantly,
Cloudflare provenance and forged-crawler detection, which work on old logs with
no nginx change at all.

**The one trap:** legacy lines carry no prefetch header, so `?_rsc=` requests
are excluded from legacy pageviews entirely, making them hard navigations only —
a **lower bound**. The day the nginx change lands, the pageview series steps up
for methodological reasons. That is a measurement change, not growth, and the
report labels it. Do not read that step as a traffic win.

### Reading the numbers

Three caveats worth carrying in your head, all of which the report also prints
in its footer:

* **Bots are excluded, and the subtraction is shown.** The bot percentage is a
  share of *requests reaching the origin*, not of all traffic — Cloudflare
  already absorbed an unknown amount at the edge.
* **Bounce rate is an upper bound.** App Router back/forward navigation emits no
  request, so some engaged visits are indistinguishable from a single-page one.
* **Visitor counts undercount.** Carrier NAT (Kyivstar, Vodafone, lifecell)
  merges several people behind one address, so the true figure is *higher* than
  reported. The bias has a known direction, which is why the number is still
  worth printing.

One condition to be aware of and **not** to fix: the vhost listens on IPv4 only,
and over IPv6 another vhost owns the default. Harmless today, because Cloudflare
only reaches the origin over IPv6 if an AAAA record exists. But **if an AAAA
origin record is ever added, cyberalertx traffic silently starts being served by
another vhost and vanishes from this log.** The symptom is the new log staying
empty while traffic flows. Do not "fix" it by adding `listen [::]:443` to this
vhost — it sorts first alphabetically and would steal the IPv6 default from
whichever sibling vhost currently holds it.

---

## Troubleshooting

Start with the [everyday checks](../docs/operations/OPERATIONS.md#everyday-checks) and
the [recovery table](../docs/operations/OPERATIONS.md#9-recovery). They cover release
problems, the database, a home page that stands still and missing briefs. This section
adds the rest. Commands with `python -m` run from the active release:

```bash
cd $APP_ROOT/current && source venv/bin/activate && . ops/release/loadenv.sh && loadenv $APP_HOME/.env
```

### Which layer is broken?

```bash
curl -s http://127.0.0.1:8000/healthz | python3 -m json.tool      # API
curl -sI http://127.0.0.1:3000/en | head -1                       # website
curl -skI -H "Host: <your-domain>" https://127.0.0.1/en | head -1 # nginx
curl -sI https://<your-domain>/en | head -1                       # through Cloudflare
```

In `/healthz`, `stored_items` is 200 (the size of the current store), and
`latest_published_at` is normally less than a day old. Weekends and holidays are
quieter.

| Symptom | Likely cause | What to do |
|---|---|---|
| nginx answers 502 | the API or the website has stopped | `systemctl status` and `journalctl -u <unit> -n 50`. A malformed line in `.env` stops all units |
| `/healthz` answers 404 with unknown cookies | DNS points at the registrar's parking page | set the `A` record to the server, proxied |
| `/posts` answers 200 with an empty list | no brief is stored yet | on a new host, wait for `generate`; in production, check `data/threat_posts.json` and restore it from a backup |
| No ingest cycle in the last hour | the scheduler stopped | `journalctl -u cyberalertx-run -n 50`, then restart `cyberalertx-run` |
| No generate run in the last hour | the timer is off or the unit fails | `systemctl status cyberalertx-generate.timer`, then start the service once and read its log |
| Many failed briefs | the CLI login, a usage limit or a validator | `/admin/usage` and the generate log. `Not logged in` means the app user must log in to the Claude CLI |
| A story has no Ukrainian edition | its brief failed and waits | `backoff_waiting` in the generate log; retry with `--ignore-backoff` |
| An article shows old text | page cache or Cloudflare | wait five minutes, then purge the address in Cloudflare |
| `dual-write: PG … FAILED` in the logs | the database is unreachable | [recovery](../docs/operations/OPERATIONS.md#9-recovery), then sync |
| JSON and PostgreSQL differ | writes were missed during an outage | `python -m cyberalertx.tools.compare_storage`, then `ops/postgres/use_local_db.sh sync` |
| Memory is short | the website or a build | `systemd-cgtop`; restarting `cyberalertx-frontend` is safe and takes seconds |

**Never delete `data/threat_posts.json` or `data/items.json` to "force a reload",** and
never copy a development `data/` folder to the server. These files are the source of
truth.

### Remove or withdraw one story

Use `/admin/review` to reject a brief: the edition disappears from the site and is not
published. Use [`delete_post`](#delete-a-post--delete_post) when the story should not
be stored at all. A Telegram post that is already out can be corrected with
[`edit-caption`](../docs/publish/TELEGRAM_EDIT_CAPTION.md).

### Outside monitoring

Any free HTTP monitor can watch `https://<your-domain>/healthz` and alert after three
failures. It proves that the API answers, not that pages are fresh: on 20 to 22
December 2026 `/healthz` was fine while the home page stood still (O109). Operator
alerts (`CYBERALERTX_ALERT_CHAT_ID`) cover the faults the admin overview knows about.

### What it costs

| Item | Cost |
|---|---|
| Server (2 cores, 4 GB) | the hosting plan |
| Domain | about $1 to $2 a month |
| Cloudflare, PostgreSQL, illustrations | nothing extra |
| Briefs and Threads posts | included in the Claude subscription; limited by its usage limits |

---

## Admin access

`https://<your-domain>/admin/` is the editor's control room. The pages are described in
[docs/admin/ADMIN_DASHBOARD.md](../docs/admin/ADMIN_DASHBOARD.md). Every page needs a
password. With no password configured, every `/admin` address answers 503, so a new
deployment cannot expose it by accident.

### How it's protected

- **The password is checked before anything else.** Every method and every
  path under `/admin`, including ones that don't exist, gets the same 401
  until the password is right. A scanner learns nothing about which pages are
  there.
- **Guessing the password doesn't work.** A 64-character `openssl rand -hex 32`
  token is 256 bits, far beyond brute force. Tokens shorter than 24 characters
  are refused.
- **Repeated wrong passwords lock the address out.** After 5 wrong passwords
  from one address within 15 minutes, that address gets 429 for 15 minutes
  without the password being checked. The overview page shows failed logins
  from the last 24 hours. The address comes from nginx's `X-Real-IP`, which
  clients can't forge in this setup (see `cyberalertx/api/admin/guard.py`).
- **Errors say nothing useful to an attacker.** Plain-text error bodies name
  no framework and no setting.
- **The pages run no scripts.** Each one is served with
  `Content-Security-Policy: default-src 'none'`, plus `no-store`, `noindex`
  and `no-referrer`.

### Turn them on

1. Generate a password and add it to `<app-dir>/.env`. It must be at least 24
   characters; shorter ones are refused.
   ```bash
   echo "CYBERALERTX_ADMIN_TOKEN=$(openssl rand -hex 32)" >> $APP_HOME/.env
   chmod 600 $APP_HOME/.env
   grep CYBERALERTX_ADMIN_TOKEN $APP_HOME/.env   # copy it into your password manager
   ```
2. Restart the API: `sudo systemctl restart cyberalertx-api`
3. Open `https://<your-domain>/admin/`. The browser shows a login prompt.
   Any username works; the password is the token.

The login uses HTTP Basic auth, and that's deliberate. A `?token=` in the URL
would end up in the nginx access log, which the analytics store keeps.

### The origin answers direct requests

The VPS serves the site to anyone who connects to its IP address directly
with `Host: cyberalertx.com`, skipping Cloudflare entirely. So a WAF or
Access rule set only in Cloudflare can be bypassed, and that's why the
admin password check lives in the app. To close the bypass itself, allow
80/443 only from [Cloudflare's IP ranges](https://www.cloudflare.com/ips/)
(ufw, or nginx `allow`/`deny`) or turn on Cloudflare Authenticated Origin
Pulls.

Never write the server's address into this repository — it is public, and
Cloudflare only shields an origin whose address nobody knows. Use the
`<vps-ip>` placeholder from the table at the top of this file.
