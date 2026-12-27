<p align="center">
  <a href="https://github.com/vyahello/cyberalertx/actions/workflows/ci.yml"><img alt="CI" src="https://github.com/vyahello/cyberalertx/actions/workflows/ci.yml/badge.svg?branch=main"/></a>
  <img alt="Python 3.12" src="https://img.shields.io/badge/python-3.12-3776AB?logo=python&logoColor=white"/>
  <img alt="Next.js 15.5" src="https://img.shields.io/badge/Next.js-15.5-111827?logo=next.js&logoColor=white"/>
  <img alt="PostgreSQL 17" src="https://img.shields.io/badge/PostgreSQL-17-4169E1?logo=postgresql&logoColor=white"/>
  <a href="LICENSE"><img alt="License: MIT" src="https://img.shields.io/badge/license-MIT-06B6D4"/></a>
</p>

# CyberAlertX

**A cyber threat briefing in English and Ukrainian: what happened, who is affected and what to do.**

CyberAlertX reads nine security and technology outlets around the clock, keeps
the stories that matter to ordinary users and IT teams, and turns each one into
a short, sourced brief with its own illustration. Every brief appears on the
website and in RSS; the most important ones also go to two Telegram channels and
two Threads accounts. No manual step is needed in between.

<p align="center">
  <a href="https://cyberalertx.com"><b>cyberalertx.com</b></a><br/>
  Telegram <a href="https://t.me/cyberalertx_en">EN</a> · <a href="https://t.me/cyberalertx_ua">UA</a> &nbsp;|&nbsp;
  Threads <a href="https://www.threads.com/@cyberalertx">EN</a> · <a href="https://www.threads.com/@cyberalertx_ua">UA</a> &nbsp;|&nbsp;
  RSS <a href="https://cyberalertx.com/en/feed.xml">EN</a> · <a href="https://cyberalertx.com/ua/feed.xml">UA</a>
</p>

<p align="center">
  <img src="docs/assets/cyberalertx-home.webp" alt="CyberAlertX home page: a seven-day severity summary, the top story with its illustration, and a list of other significant stories with severity and evidence labels" width="100%"/>
</p>

**Contents:** [What makes it different](#what-makes-it-different) ·
[How it works](#how-it-works) · [Illustrations](#illustrations) ·
[Architecture](#architecture) · [Quick start](#quick-start) ·
[Configuration](#configuration) · [Commands](#everyday-commands) ·
[Deployment](#deployment) · [How it was built](#how-it-was-built) ·
[Documentation](#documentation)

## What makes it different

- **Evidence is kept apart from severity.** "Critical" says how bad a flaw is.
  "Exploitation confirmed" says someone is using it. A label appears only when
  the source states it; hedged or hypothetical wording does not count.
- **Every brief is checked against its source.** A draft with a CVE id, CVSS
  score, file hash or IP address that the source does not contain is rejected.
  Numbers, dates, versions and names it cannot match are flagged. A CVE id is
  linked only after NVD or CVE.org confirms that the record exists.
- **Two editions, each written for its readers.** English and Ukrainian have
  their own style guides, glossary and illustrations. Ukrainian-language
  sources appear in the Ukrainian edition only.
- **One event, one story.** Coverage of the same event by several outlets, in
  either language, becomes one story that lists its sources.
- **It runs on one small server.** Two CPU cores, under 4 GB of memory, no
  managed services and no image-generation service.

| Article | Section page | Ukrainian edition on a phone |
|---|---|---|
| <img src="docs/assets/cyberalertx-article.webp" alt="Article page: severity, headline, source and date, illustration, and an At a glance panel" width="100%"/> | <img src="docs/assets/cyberalertx-feed.webp" alt="Malware section: search, quick views, severity and topic filters beside a list of briefs grouped by day" width="100%"/> | <img src="docs/assets/cyberalertx-mobile.webp" alt="Home page and article page of the Ukrainian edition on a phone, with a Ukrainian illustration" width="100%"/> |

## How it works

```mermaid
flowchart LR
  A["Collect"] --> B["Filter<br/>and enrich"] --> C["Write"] --> D["Check"] --> E["Illustrate"] --> F["Publish"] --> G["Measure"]
```

| Step | What happens |
|---|---|
| **Collect** | The Hacker News, BleepingComputer, Krebs on Security, Securelist and CISA, plus the Ukrainian outlets itc.ua, ain.ua, dev.ua and dou.ua. A failing feed backs off on its own and never stops the others. |
| **Filter and enrich** | Rules decide whether a story is about security, what it affects, who should care, how urgent it is and how reliable the source is. No AI is involved, so this step is repeatable and free. |
| **Write** | Claude writes the brief: headline, summary, what happened, why it matters, who is affected, what to do. The most important story that can still be published goes first. |
| **Check** | Validators reject a draft with invented identifiers, clichés or the wrong language. A scorecard rates the rest and flags doubtful briefs for an editor. |
| **Illustrate** | A deterministic renderer draws one image per story and edition. |
| **Publish** | The website updates within a minute or two. A queue sends at most one post per channel, ten times a day. It never posts the same story twice and never sends a backlog. |
| **Measure** | First-party statistics from the server log, a follow-click counter and a daily snapshot of channel growth. The site also loads [Umami](https://umami.is), a cookieless page counter. |

### Where it publishes

| Channel | Pace | Text |
|---|---|---|
| Website, EN and UA | as soon as a brief is ready | the full brief |
| RSS, EN and UA | within 15 minutes of the website | headline, summary and what to do |
| Telegram, EN and UA | up to 1 post per channel per run, 10 runs a day | formatted from the brief, with the illustration and one button |
| Threads, EN and UA | up to 3 posts per account per 24 h | written separately from the source article; every stated fact must quote it |

An editor can approve or reject briefs, cancel or retry posts and request a new
illustration from a protected [control room](docs/admin/ADMIN_DASHBOARD.md) at
`/admin`.

## Illustrations

<p align="center">
  <img src="docs/assets/cyberalertx-illustrations.webp" alt="Nine CyberAlertX illustrations: an AI pentest tool aimed at office buildings, a checkout page peeled back to show a card skimmer, a phone wrapped in police tape, a patched database, a phone with a proof-of-concept mark, an envelope of leaked customer records, an exploited network appliance, a row of cloned websites and a CISA KEV list" width="100%"/>
</p>

Every image is drawn on the server as SVG, from facts already verified for that
story: the product, the CVE id, the number of people affected, the status. There
are 43 scenes, and the evidence decides what a scene may show: "EXPLOITED"
appears only when exploitation is confirmed, leaked records only when the
exposure is. A story without enough evidence for a scene gets a plain cover with
its own identifiers. No AI image model is used, and no publisher's picture is
copied. The Ukrainian edition gets its own image with Ukrainian labels.

More: [visual system](docs/media/VISUAL_SYSTEM_V4.md) ·
[per-edition images](docs/media/LOCALIZED_ILLUSTRATIONS.md)

## Architecture

```mermaid
flowchart TB
  SRC["9 RSS sources"] --> RUN
  subgraph HOST["One server"]
    RUN["<b>run</b><br/>ingest every 30 min"]
    RUN --> JSON[("<b>JSON files</b><br/>source of truth")]
    RUN -. copy .-> PG[("<b>PostgreSQL</b><br/>article archive")]
    JSON <--> GEN["<b>generate</b><br/>hourly: briefs, images"]
    JSON --> PUB["<b>publishing run</b><br/>10 times a day"]
    JSON --> API["<b>api</b><br/>FastAPI"]
    PG --> API
    API --> WEB["<b>frontend</b><br/>Next.js"]
  end
  GEN <--> AI["Claude CLI"]
  PUB <--> AI
  PUB --> SOC["Telegram, Threads"] --> R(("Readers"))
  WEB --> CF["nginx, Cloudflare"] --> R
```

- **JSON files are the source of truth** for current stories. Every write is
  also mirrored to PostgreSQL, which is the only store of stories older than the
  newest 200. If the database is down, the home page and recent articles keep
  working and only the archive answers "try again later".
- **AI runs in two places only:** `generate` writes the briefs, and the
  publishing run writes the Threads posts. Ingest, the API and the website never
  call it.
- **Nothing public talks to Python directly except four routes.** nginx sends
  `/posts`, `/healthz`, `/feedback` and `/admin` to the API and everything else
  to Next.js.

The full picture, with the data model, failure behaviour and publishing rules:
[docs/architecture.md](docs/architecture.md).

| Layer | Stack |
|---|---|
| Backend | Python 3.12, FastAPI, APScheduler, httpx, feedparser, Pydantic 2, SQLAlchemy 2.0 Core, psycopg 3 |
| Frontend | Next.js 15.5 (App Router, ISR), React 19, TypeScript, Tailwind CSS, sharp |
| AI | Claude through the Claude CLI (default) or the Anthropic API, with a rule-based fallback |
| Storage | JSON files and PostgreSQL 17 in Docker, on the same host |
| Quality | about 3,360 backend tests, strict mypy, TypeScript, Playwright, GitHub Actions |
| Hosting | Ubuntu 24.04, systemd, nginx behind Cloudflare, immutable releases |

## Quick start

You need **Python 3.12**, **Node.js 20** and git. PostgreSQL is optional and
needed only for `dual` storage mode.

```bash
git clone https://github.com/vyahello/cyberalertx.git
cd cyberalertx

# Backend
python3.12 -m venv venv
. venv/bin/activate
pip install -r requirements.lock
cp .env.example .env              # JSON storage, no AI, nothing is published

python -m cyberalertx.main once   # one ingest cycle: fetches the feeds into data/items.json
python -m cyberalertx.main serve --port 8000

# Frontend (second terminal)
cd frontend
npm ci
cp .env.local.example .env.local  # API_URL=http://localhost:8000
npm run dev                       # http://localhost:3000/en
```

**The page is empty at first, and that is expected.** The site lists only
AI-written briefs. Without an AI provider you can still:

- see what was collected: `curl 'localhost:8000/posts?language=en&cached_only=false'`
- preview rule-based briefs, storing nothing: `python -m cyberalertx.main generate --limit 3`

To fill the site, log in to the Claude CLI (or set `ANTHROPIC_API_KEY` and
`CYBERALERTX_AI_PROVIDER=anthropic`) and run
`python -m cyberalertx.main generate --limit 3 --use-llm`. Each brief uses your
Claude subscription or is billed to your API key. Then draw the images with
`python -m cyberalertx.tools.media run`.

## Configuration

Copy [`.env.example`](.env.example). It documents every common setting, and all
of them are optional for local work.

| Variable | Default | Purpose |
|---|---|---|
| `CYBERALERTX_STORAGE_BACKEND` | `json` | `dual` also writes to PostgreSQL and enables the article archive |
| `CYBERALERTX_PG_URL` | unset | PostgreSQL URL, for `dual` only |
| `CYBERALERTX_AI_PROVIDER` | `claude_cli` | `claude_cli` or `anthropic`; used only with `--use-llm` |
| `CYBERALERTX_CLAUDE_CLI_MODEL` | `claude-opus-5-5` | model for the Claude CLI; `inherit` uses the CLI's own default |
| `CYBERALERTX_CLAUDE_CLI_EFFORT` | `high` | how long the model may think per call |
| `CYBERALERTX_REVIEW_MODE` | `flag` | `off`, `flag` (doubtful briefs are listed for review) or `hold` (they wait for approval) |
| `CYBERALERTX_ADMIN_TOKEN` | unset | turns on `/admin`; at least 24 characters |
| `CYBERALERTX_MEDIA_LOCALIZED_IMAGES` | `0` | `1` gives each edition its own illustration (on in production) |
| `CYBERALERTX_TELEGRAM_BOT_TOKEN`, `CYBERALERTX_TELEGRAM_CHANNEL_EN`, `CYBERALERTX_TELEGRAM_CHANNEL_UA` | unset | Telegram; without a token nothing is sent |
| `CYBERALERTX_TELEGRAM_MIN_LEVEL` | `High` | lowest severity that is posted (`Medium` in production) |
| `THREADS_ENABLED`, `THREADS_DAILY_LIMIT` | `0`, `3` | Threads switch and posts per account per 24 h ([setup](docs/threads/THREADS_SETUP.md)) |
| `CYBERALERTX_ALERT_CHAT_ID` | unset | sends admin warnings to your own Telegram chat |
| `CYBERALERTX_RSS_PROXY_URL` | unset | proxy prefix for feeds that refuse direct requests |

Never commit `.env`. In production it lives outside the releases, systemd loads
it, and shells load it with `ops/release/loadenv.sh`, never with `source .env`.

## Everyday commands

| Task | Command |
|---|---|
| One ingest cycle, or a continuous loop | `python -m cyberalertx.main once` / `run --interval 30` |
| Show the top stored stories | `python -m cyberalertx.main top --limit 10` |
| Preview briefs without AI or storage | `python -m cyberalertx.main generate --limit 3` |
| Write briefs with AI | `python -m cyberalertx.main generate --limit 3 --use-llm` (add `--dry-run` first) |
| Draw missing illustrations | `python -m cyberalertx.tools.media run` |
| Preview what would be published | `python -m cyberalertx.tools.publish cycle` (sends only with `--send`) |
| Publication queue | `python -m cyberalertx.tools.publish status` |
| Review queue | `python -m cyberalertx.main review list --status pending` |
| Check CVE records | `python -m cyberalertx.tools.cves audit` |
| Sitemap state | `python -m cyberalertx.tools.sitemap status` |
| Database schema | `python -m cyberalertx.tools.pg_migrate --status`, then without `--status` |
| Compare JSON with PostgreSQL | `python -m cyberalertx.tools.compare_storage` |

## Tests

```bash
pytest -q                       # backend
mypy                            # strict; settings in pyproject.toml
cd frontend
npm run type-check
npm run test:unit               # no browser needed
npm run build                   # needs the API running on API_URL
npm run test:e2e                # Playwright against a running site
```

CI runs all of these except the end-to-end suite on every push and pull request.
Tests that need PostgreSQL are skipped unless `CYBERALERTX_TEST_DB_URL` points at
a **throwaway** database.

Dependencies: edit ranges in `requirements.txt`; CI and releases install the
exact versions in `requirements.lock`. After a change, install into a clean
Python 3.12 environment, run the suite, then regenerate the lock with
`pip freeze > requirements.lock` and keep its header comment. Node versions come
from `frontend/package-lock.json`.

## Project structure

```
cyberalertx/        backend package
  sources/          RSS fetching, backoff, error classification
  pipeline/         relevance, enrichment, evidence, ranking, story dedup
  ai/               brief writing, validation, scorecard, review
  intel/            story importance, daily selection, CVE record checks
  media/            illustration engine; v4/ holds the scenes
  publish/          publication queue, Telegram
  threads/          Threads accounts, writer and publishing
  storage/          JSON stores, PostgreSQL store, dual write, migrations
  seo/  metrics/    sitemap and archive; follow clicks and channel growth
  api/              FastAPI app and the /admin control room
  observability/  ops/   counters, source health, system health, alerts
  tools/            command-line tools
frontend/           Next.js site: app/, components/, lib/, tests/
server/             systemd units, nginx, logrotate, backup, log analytics
ops/release/        release build checks, switch, rollback, timers
ops/postgres/       the database container
tests/              backend test suite
docs/               documentation
```

`data/` holds all persistent state. It is created on first run, never committed,
and never copied into a release.

## Deployment

Production runs **immutable releases**. A release is one reviewed commit with
its own Python environment and frontend build. It is verified once, never
edited, and made active by switching one symlink.

```mermaid
flowchart LR
  C["commit on main<br/>CI green"] --> B["build a release<br/>date, time and commit id"]
  B --> V["verify<br/>files, tests, pages"]
  V --> S["switch when idle<br/>health check"]
  S --> CUR["active release"]
  CUR -. "rollback: switch back" .-> S
  CUR --- D[("shared data<br/>outside releases")]
```

CI only tests; nothing deploys by itself. Database migrations, publishing
switches and releases are separate steps with their own commands:
[docs/operations/OPERATIONS.md](docs/operations/OPERATIONS.md).

## How it was built

The first commit is from 12 May 2026: an ingest pipeline, an API and a web page.
Everything since then grew in small, documented steps.

| When | Milestone |
|---|---|
| **May 2026** | Proof of concept to live site: pipeline, FastAPI, Next.js, scheduled AI briefs in EN and UA |
| **June to August** | Telegram channels, per-language share cards, strict typing, story dedup across outlets |
| **September to October** | Log-based audience statistics, reader feedback, a locked admin area |
| **November** | Rebuilt as a threat briefing: evidence apart from severity, immutable releases, own illustrations, Threads, a new site design |
| **December** | Archive sitemap and growth measurement, a new admin overview, operator alerts, a faster feed, the database moved to the project's own server |

On 27 December 2026 the archive held 3,805 stories and 5,934 briefs. The full
account, with the problems that shaped each decision:
[docs/HISTORY.md](docs/HISTORY.md).

## Documentation

| I want to… | Read |
|---|---|
| understand the system | [Architecture](docs/architecture.md) · [History](docs/HISTORY.md) |
| run production | [Operations](docs/operations/OPERATIONS.md) · [Server reference](server/README.md) · [Open issues](docs/release/OPEN_ISSUES.md) |
| work on the website | [Frontend](frontend/README.md) · [Design system](docs/design/DESIGN_SYSTEM.md) |
| edit or review content | [Review process](docs/editorial/EDITORIAL_REVIEW_PROCESS.md) · [English](docs/editorial/ENGLISH_STYLE_GUIDE.md) and [Ukrainian](docs/editorial/UKRAINIAN_STYLE_GUIDE.md) style guides · [Admin](docs/admin/ADMIN_DASHBOARD.md) |
| publish | [Publication engine](docs/publish/PUBLICATION_ENGINE.md) · [Telegram format](docs/editorial/TELEGRAM_FORMAT.md) · [Threads](docs/threads/THREADS_SETUP.md) |
| see everything | [Documentation index](docs/README.md) |

## Contributing

Branch from `main`, keep the change focused and open a pull request. Run the
[tests](#tests) before pushing. Never commit `.env`, `data/` or credentials. A
change that affects production (units, migrations, publishing) also updates the
operations guide.

## Security

Please do not report vulnerabilities in a public issue. Contact the maintainer
privately through their [GitHub profile](https://github.com/vyahello) and allow
time for a fix before disclosure.

## License

[MIT](LICENSE) © 2026 Volodymyr Yahello
