# CyberAlertX frontend

The website at [cyberalertx.com](https://cyberalertx.com): Next.js 15 (App Router),
React 19, TypeScript and Tailwind CSS. It reads everything from the Python API and
renders on the server. Filters, menus and the feedback form are the only parts that
run in the browser.

- System overview: [docs/architecture.md](../docs/architecture.md)
- Colours, type and components: [docs/design/DESIGN_SYSTEM.md](../docs/design/DESIGN_SYSTEM.md)
- Building and releasing: [docs/operations/OPERATIONS.md](../docs/operations/OPERATIONS.md)

## Run it locally

The site needs the API. In the repository root:

```bash
python -m cyberalertx.main once                # first time only: fetch some stories
python -m cyberalertx.main serve --port 8000
```

In `frontend/`:

```bash
npm ci
cp .env.local.example .env.local               # API_URL=http://localhost:8000
npm run dev                                    # http://localhost:3000
```

The feed shows AI-written briefs only, so it is empty until `generate --use-llm`
has run. See the [quick start](../README.md#quick-start).

| Script | Purpose |
|---|---|
| `npm run dev` | development server |
| `npm run build`, `npm run start` | production build and server. The build reads the API and fails if it cannot |
| `npm run type-check` | TypeScript, no output |
| `npm run test:unit` | tests without a browser |
| `npm run test:e2e` | Playwright; add `:ui` for the runner, `:prod` for the live site |
| `npm run brand:png` | PNG icons and share images from the SVG masters |

## Settings

| Variable | Purpose |
|---|---|
| `API_URL` | address of the API, used on the server only. Default `http://localhost:8000` |
| `NEXT_PUBLIC_SITE_URL` | public address, needed for share images and canonical links |
| `NEXT_PUBLIC_UMAMI_WEBSITE_ID` | turns on Umami page counts. Unset means no analytics script |
| `NEXT_PUBLIC_UMAMI_SRC` | address of the Umami script, if self-hosted |

`NEXT_PUBLIC_*` values are fixed when the site is built, so a change needs a new
build.

## Structure

```
app/
  [locale]/
    layout.tsx            fonts, metadata, header and footer
    (home)/               home page
    threat/[id]/          article, and its share card images
    topic/[slug]/         vulnerabilities, malware, breaches, phishing
    feed.xml/             RSS
    @switcher/            language switch; knows which editions exist
    not-found.tsx
  media/[asset]/[file]/   illustrations as AVIF, WebP or PNG; finished sizes stay on disk
  go/[platform]/          counted redirect to Telegram and Threads
  internal/               refresh of cached 404 pages, loopback only
  sitemap.xml/  robots.ts
middleware.ts             sends / to an edition
components/
  home/      lead story, priority list, severity strip, topics, follow band
  feed/      feed section, story card, filters
  threat/    article body, related stories, feedback, report a problem
  article/   text with CVE links and code
  marks/     severity, category, evidence and time labels
  media/     illustration with its formats and sizes
  layout/    header, menu, language switch, footer
  analytics/ brand/ seo/ share/
lib/
  api.ts              requests to the API
  article.ts          one read of an article per page render
  presentation.ts     how large each story appears
  significance.ts     which stories lead
  coverage.ts  evidence.ts  cve.ts  filters.ts  topics.ts
  i18n.ts             every interface text, EN and UA
  missingEditions.ts  sitemapProxy.ts  media/
tests/   e2e/  unit/  support/
```

`lib/mock-data.ts` is left from the first version. Nothing imports it.

## Data flow

```mermaid
flowchart LR
  API["API :8000"] --> L["lib/api.ts<br/>5 s limit"]
  L -->|answer| P["page renders"]
  L -->|error or timeout| K["last good page stays"]
  P --> C[("page cache")]
  K --> C
  C --> N["nginx"] --> R(("Reader"))
```

| Page | Refreshes after |
|---|---|
| Home | 60 s |
| Article and topic | 5 min |
| RSS | 15 min |

Illustrations are cut from their SVG source once per size and kept in
`~/.cache/cyberalertx/media` (`MEDIA_CACHE_DIR` moves it, `off` disables it), with
at most two drawn at a time: `lib/media/variants.ts`.

Two kinds of request, and the difference matters:

- **Strict** (`fetchPostsStrict`, `fetchPostStrict`) throws on any failure. Pages use
  these, so a slow API can never replace a full page with an empty one.
- **Graceful** (`fetchPosts`, `fetchPost`) returns an empty result. Use it only where
  a missing answer is acceptable, such as related stories.

## Rules to keep

- **One read per article.** Head, body and language switch of an article come from the
  same `getArticle` call. A second read could describe a different version.
- **No `loading.tsx` above the article route.** It would turn real 404s into pages
  that answer 200.
- **A missing edition is a 404** with a link to the edition that exists.
- **Every text exists in both languages.** Add it to both tables in `lib/i18n.ts`.
- **The route is `ua`, the HTML language is `uk`.** `/uk` redirects to `/ua`.
- **A Ukrainian page never shows an image with English labels.**
- **Follow links go through `/go`,** so they are counted without cookies.

The reasons are in [operations §10](../docs/operations/OPERATIONS.md#10-sitemap-archive-and-growth-measurement).

## Design tokens

Defined in `tailwind.config.ts`:

| Group | Use |
|---|---|
| `ground` | page and panel backgrounds |
| `ink` | text: normal, muted, faint |
| `signal` | the one accent colour, for links and actions |
| `sev` | severity: critical, high, medium, low |
| `topic` | section colours |
| `line` | borders |

Literata is for headlines, Inter for everything else, JetBrains Mono for CVE ids and
code, and Space Grotesk for the logo only.

## Tests

```bash
npx playwright install chromium                    # once per machine
npm run test:e2e                                   # starts the dev server itself
BASE_URL=http://localhost:3100 npm run test:e2e    # against a running site
npx playwright test -g "locale toggle" --debug     # one test, step by step
npx playwright test --headed --workers=1           # watch it in a browser
npx playwright show-report
```

CI runs the type check, the unit tests and the build. The browser tests are run by
hand, before a release that changes the site. They block the analytics script, so they
are never counted as visits. Traces, screenshots and video are kept for failed tests.
