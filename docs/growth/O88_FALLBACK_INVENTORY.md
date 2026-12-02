# O88: fallback-content inventory and indexing decision

Taken 2 Dec 2026, 19:47 Kyiv, on production (release `20261202-1724-35409d4`).
It covers every live story (the 200 in `items.json`) and every edition that
story should have, and lists the 63 editions that have no AI render. Archived
stories (Postgres only) are not affected: an archived edition is served only
if its AI render exists, and otherwise answers 404.

For each edition, the status, canonical and robots values come from the
running site (`127.0.0.1:3000`), and the content from the API's own render.
Sitemap presence is checked against the stored sitemap. The counts move every
hour as the generate job renders stories. The earlier count of 27 EN and 38 UA
was the same population before two of them were rendered.

## What the fallback is

When a live story's edition has no AI render, the API, which never calls an
AI model, renders the **rule-based template**:

- The headline is the source headline.
- The rest is generic lines built from the category and tags, for example
  "The Hacker News details active exploitation of a vulnerability targeting
  Android." That sentence is a template, and can be wrong: this source did
  not report exploitation.
- The article body (`detail_body`) is empty, and there are no references.

The template is served only for the source-language edition. A UA edition of
an English-source story with no UA render is not shown half-translated; it
answers 404.

Every one of the 5,205 cached renders is an AI render (Claude CLI 4,956,
Haiku 249). So "served from the template" and "has no AI render" are exactly
the same set, and no template page is in the sitemap.

## Counts by class

| Class | EN | UA | Total |
|---|---|---|---|
| 1 Complete editorial content, other format | 0 | 0 | 0 |
| 2 Partial fallback summary | 16 | 9 | 25 |
| 3 Missing translation | 0 | 27 | 27 |
| 4 Temporary AI-render failure | 0 | 0 | 0 |
| 5 Delayed processing (queued) | 10 | 1 | 11 |
| **Total** | 26 | 37 | **63** |

- **Class 1 (complete content in another format): none.** No fallback page
  has an article body. All 36 served pages are the template.
- **Class 2 (partial fallback summary): 25 pages.** They will never be
  rendered, by design:
  - 22 are duplicate coverage of a story that is already published under
    another id (16 EN, 6 UA). The generate job skips them because the feed
    folds them into the primary story.
  - 3 UA stories are classified out of scope.
- **Class 3 (missing translation): 27 UA editions.** These are already
  genuine 404s with `noindex` and no canonical, and are not in the sitemap.
  Nothing changes for them.
- **Class 4 (temporary AI-render failure): none.** The generate and media
  logs show no failure.
- **Class 5 (delayed processing): 11 pages** (10 EN, 1 UA), eligible and in
  scope, 4 to 38 hours old. They are waiting behind the generate timer, which
  renders one story an hour, newest first, so older ones can wait more than a
  day.

## Common root causes

1. **Duplicate coverage pages stay reachable.** A later article about a
   story already covered is folded into the primary story everywhere: feed,
   sitemap, publishing. Its own URL still answers 200 with the template.
2. **The generate queue is slower than ingestion at peaks.** At one story an
   hour, newest first, a burst (for example three CISA alerts at once) leaves
   older eligible stories on the template for a day or more.
3. **Out-of-scope stories keep their URL** for as long as they are live.

## Decision (implemented in this release)

The rule is unambiguous from the content: **an edition served from the
rule-based template is thin placeholder content.**

| Edition | Status | robots | Canonical | hreflang | Sitemap |
|---|---|---|---|---|---|
| Reviewed AI render | 200 | index | self | with the other indexable edition | listed |
| Rule-based template (classes 2 and 5) | 200 (readers keep the page) | **noindex, follow** | self | none | not listed (as before) |
| Missing edition (class 3) | 404 | noindex | none | none | not listed (as before) |

- **One source of truth.** The API reports the decision per edition
  (`editions.<locale>.indexable` on `/posts/{id}`) using the same gate the
  sitemap uses (`seo.sitemap.locale_post`). The page and the sitemap cannot
  disagree.
- **Automatic recovery.** When a queued story gets its AI render, the next
  page render is indexable, with its canonical and hreflang, and the next
  hourly sitemap build lists it. Nothing is stored or decided by hand.

**Projected sitemap change: none.** None of the 63 editions is listed today,
and the rule changes no listed URL: every listed edition is an AI render.

**Risk of excluding useful content: none found.** No AI-rendered edition is
affected, and no affected page has more than the template.

## Left open (needs a decision)

**Duplicate coverage URLs (22 pages).** With this release they are
`noindex`, which is safe and recoverable. A further option is to point them
at the primary story (a canonical, or a redirect), so links to them carry
over. That changes what readers see at those URLs, so it is a product
decision and is not made here.

## Every affected edition

| Story key | Locale | URL path | Published (UTC) | Fallback age (h) | Class | Unique body | HTTP | Canonical | Robots | In sitemap | Why still in fallback |
|---|---|---|---|---|---|---|---|---|---|---|---|
| `47709dc7a9873bcf` | UA | `/ua/threat/47709dc7a9873bcf` | 2026-12-02 12:25 | 5.4 | Partial fallback summary | No (template lines, 0-word article body) | 200 | self | index (no robots tag) | no | Duplicate coverage; the story is published under fafbc03ef9917026 |
| `dc76de8a91604288` | UA | `/ua/threat/dc76de8a91604288` | 2026-12-02 08:00 | 9.8 | Partial fallback summary | No (template lines, 0-word article body) | 200 | self | index (no robots tag) | no | Duplicate coverage; the story is published under dac403c71abd1eed |
| `312bdd98ad18bed7` | EN | `/en/threat/312bdd98ad18bed7` | 2026-12-01 19:59 | 21.8 | Partial fallback summary | No (template lines, 0-word article body) | 200 | self | index (no robots tag) | no | Duplicate coverage; the story is published under a1aca16857ec81b8 |
| `65ee5a5b0935ecf9` | EN | `/en/threat/65ee5a5b0935ecf9` | 2026-12-01 16:07 | 25.7 | Partial fallback summary | No (template lines, 0-word article body) | 200 | self | index (no robots tag) | no | Duplicate coverage; the story is published under 32213a0307af4ca8 |
| `fed00cf74f222417` | EN | `/en/threat/fed00cf74f222417` | 2026-12-01 11:08 | 30.6 | Partial fallback summary | No (template lines, 0-word article body) | 200 | self | index (no robots tag) | no | Duplicate coverage; the story is published under 33ee4ab8eb0b1185 |
| `403dd4f2ca743033` | EN | `/en/threat/403dd4f2ca743033` | 2026-12-01 04:20 | 37.4 | Partial fallback summary | No (template lines, 0-word article body) | 200 | self | index (no robots tag) | no | Duplicate coverage; the story is published under 06e868b9b2484433 |
| `f8ae97dd429d302f` | EN | `/en/threat/f8ae97dd429d302f` | 2026-12-01 03:10 | 38.6 | Partial fallback summary | No (template lines, 0-word article body) | 200 | self | index (no robots tag) | no | Duplicate coverage; the story is published under 1a4a41cfd9dea6d0 |
| `d786a04e5e925c3e` | EN | `/en/threat/d786a04e5e925c3e` | 2026-11-30 14:02 | 51.7 | Partial fallback summary | No (template lines, 0-word article body) | 200 | self | index (no robots tag) | no | Duplicate coverage; the story is published under 79820743db7c5dda |
| `7dc484bd76a8b43f` | UA | `/ua/threat/7dc484bd76a8b43f` | 2026-11-30 09:00 | 56.8 | Partial fallback summary | No (template lines, 0-word article body) | 200 | self | index (no robots tag) | no | Out of scope (off-topic: IT news digest / podcast) |
| `26be652a39b6d207` | UA | `/ua/threat/26be652a39b6d207` | 2026-11-30 07:00 | 58.8 | Partial fallback summary | No (template lines, 0-word article body) | 200 | self | index (no robots tag) | no | Duplicate coverage; the story is published under d8180c9723e03879 |
| `f8b6c594d05d4108` | EN | `/en/threat/f8b6c594d05d4108` | 2026-11-28 13:32 | 100.2 | Partial fallback summary | No (template lines, 0-word article body) | 200 | self | index (no robots tag) | no | Duplicate coverage; the story is published under d8fcf47e119ce6e7 |
| `98be6a877e816947` | EN | `/en/threat/98be6a877e816947` | 2026-11-28 06:08 | 107.6 | Partial fallback summary | No (template lines, 0-word article body) | 200 | self | index (no robots tag) | no | Duplicate coverage; the story is published under dfa374b101675a2c |
| `9064d3864e250d50` | EN | `/en/threat/9064d3864e250d50` | 2026-11-27 15:06 | 122.7 | Partial fallback summary | No (template lines, 0-word article body) | 200 | self | index (no robots tag) | no | Duplicate coverage; the story is published under 27f1645ed04a4e7e |
| `a1dffd0e6b10ed1f` | UA | `/ua/threat/a1dffd0e6b10ed1f` | 2026-11-27 09:05 | 128.7 | Partial fallback summary | No (template lines, 0-word article body) | 200 | self | index (no robots tag) | no | Duplicate coverage; the story is published under a519630d61ab7c35 |
| `319bafb516c229f7` | EN | `/en/threat/319bafb516c229f7` | 2026-11-27 08:10 | 129.6 | Partial fallback summary | No (template lines, 0-word article body) | 200 | self | index (no robots tag) | no | Duplicate coverage; the story is published under 61e3be14c2b6cad9 |
| `57d73d788295d6a0` | EN | `/en/threat/57d73d788295d6a0` | 2026-11-26 13:23 | 148.4 | Partial fallback summary | No (template lines, 0-word article body) | 200 | self | index (no robots tag) | no | Duplicate coverage; the story is published under 34599e7b6c56f4b3 |
| `fe7e87789bfd0b84` | UA | `/ua/threat/fe7e87789bfd0b84` | 2026-11-26 04:12 | 157.6 | Partial fallback summary | No (template lines, 0-word article body) | 200 | self | index (no robots tag) | no | Duplicate coverage; the story is published under 29838573f890e4f7 |
| `5e5b0d3bb248d414` | EN | `/en/threat/5e5b0d3bb248d414` | 2026-11-26 02:20 | 159.4 | Partial fallback summary | No (template lines, 0-word article body) | 200 | self | index (no robots tag) | no | Duplicate coverage; the story is published under 29838573f890e4f7 |
| `8541301d897c6dac` | UA | `/ua/threat/8541301d897c6dac` | 2026-11-25 15:08 | 170.6 | Partial fallback summary | No (template lines, 0-word article body) | 200 | self | index (no robots tag) | no | Duplicate coverage; the story is published under 6f1ab6c7a3b18a72 |
| `47c6e40ac66c9d3b` | EN | `/en/threat/47c6e40ac66c9d3b` | 2026-11-24 08:44 | 201.0 | Partial fallback summary | No (template lines, 0-word article body) | 200 | self | index (no robots tag) | no | Duplicate coverage; the story is published under 351ef75337d427e1 |
| `d70285cdacc0c3a7` | EN | `/en/threat/d70285cdacc0c3a7` | 2026-11-24 04:02 | 205.7 | Partial fallback summary | No (template lines, 0-word article body) | 200 | self | index (no robots tag) | no | Duplicate coverage; the story is published under 89ef724f9ef49976 |
| `8dee64bf666c5ac0` | EN | `/en/threat/8dee64bf666c5ac0` | 2026-11-23 07:04 | 226.7 | Partial fallback summary | No (template lines, 0-word article body) | 200 | self | index (no robots tag) | no | Duplicate coverage; the story is published under f7511684402b8adf |
| `552b60cb29a0722a` | EN | `/en/threat/552b60cb29a0722a` | 2026-11-21 06:49 | 275.0 | Partial fallback summary | No (template lines, 0-word article body) | 200 | self | index (no robots tag) | no | Duplicate coverage; the story is published under 6ec0dce548ff06fe |
| `1c62dc5b857d5fcd` | UA | `/ua/threat/1c62dc5b857d5fcd` | 2026-11-20 16:03 | 289.7 | Partial fallback summary | No (template lines, 0-word article body) | 200 | self | index (no robots tag) | no | Out of scope (off-topic: careers / education) |
| `170096af951b9472` | UA | `/ua/threat/170096af951b9472` | 2026-11-20 13:15 | 292.5 | Partial fallback summary | No (template lines, 0-word article body) | 200 | self | index (no robots tag) | no | Out of scope (off-topic: careers / education) |
| `9d4e2a296b477b3d` | EN | `/en/threat/9d4e2a296b477b3d` | 2026-12-02 13:30 | 4.3 | Delayed processing (queued) | No (template lines, 0-word article body) | 200 | self | index (no robots tag) | no | Eligible; behind the 1-per-hour generate queue |
| `e889b72ab26ed001` | EN | `/en/threat/e889b72ab26ed001` | 2026-12-02 12:57 | 4.8 | Delayed processing (queued) | No (template lines, 0-word article body) | 200 | self | index (no robots tag) | no | Eligible; behind the 1-per-hour generate queue |
| `d8022d0e778a5a82` | UA | `/ua/threat/d8022d0e778a5a82` | 2026-12-02 12:42 | 5.1 | Delayed processing (queued) | No (template lines, 0-word article body) | 200 | self | index (no robots tag) | no | Eligible; behind the 1-per-hour generate queue |
| `1cb738e4608141f5` | EN | `/en/threat/1cb738e4608141f5` | 2026-12-02 11:30 | 6.3 | Delayed processing (queued) | No (template lines, 0-word article body) | 200 | self | index (no robots tag) | no | Eligible; behind the 1-per-hour generate queue |
| `b2659a44053d01c8` | EN | `/en/threat/b2659a44053d01c8` | 2026-12-02 07:26 | 10.3 | Delayed processing (queued) | No (template lines, 0-word article body) | 200 | self | index (no robots tag) | no | Eligible; behind the 1-per-hour generate queue |
| `e0b15f17e88bdd76` | EN | `/en/threat/e0b15f17e88bdd76` | 2026-12-01 10:00 | 31.8 | Delayed processing (queued) | No (template lines, 0-word article body) | 200 | self | index (no robots tag) | no | Eligible; behind the 1-per-hour generate queue |
| `461d139653d3040a` | EN | `/en/threat/461d139653d3040a` | 2026-12-01 10:00 | 31.8 | Delayed processing (queued) | No (template lines, 0-word article body) | 200 | self | index (no robots tag) | no | Eligible; behind the 1-per-hour generate queue |
| `4ddf5e4bc844d142` | EN | `/en/threat/4ddf5e4bc844d142` | 2026-12-01 10:00 | 31.8 | Delayed processing (queued) | No (template lines, 0-word article body) | 200 | self | index (no robots tag) | no | Eligible; behind the 1-per-hour generate queue |
| `c23cde02a82c0d07` | EN | `/en/threat/c23cde02a82c0d07` | 2026-12-01 08:00 | 33.8 | Delayed processing (queued) | No (template lines, 0-word article body) | 200 | self | index (no robots tag) | no | Eligible; behind the 1-per-hour generate queue |
| `cab8c362c90d91f6` | EN | `/en/threat/cab8c362c90d91f6` | 2026-12-01 07:37 | 34.2 | Delayed processing (queued) | No (template lines, 0-word article body) | 200 | self | index (no robots tag) | no | Eligible; behind the 1-per-hour generate queue |
| `32213a0307af4ca8` | EN | `/en/threat/32213a0307af4ca8` | 2026-12-01 04:26 | 37.3 | Delayed processing (queued) | No (template lines, 0-word article body) | 200 | self | index (no robots tag) | no | Eligible; behind the 1-per-hour generate queue |
| `9d4e2a296b477b3d` | UA | `/ua/threat/9d4e2a296b477b3d` | 2026-12-02 13:30 | 4.3 | Missing translation | No edition | 404 | none | noindex | no | UA translation not rendered |
| `e889b72ab26ed001` | UA | `/ua/threat/e889b72ab26ed001` | 2026-12-02 12:57 | 4.8 | Missing translation | No edition | 404 | none | noindex | no | UA translation not rendered |
| `1cb738e4608141f5` | UA | `/ua/threat/1cb738e4608141f5` | 2026-12-02 11:30 | 6.3 | Missing translation | No edition | 404 | none | noindex | no | UA translation not rendered |
| `4c12e2276a6f43b3` | UA | `/ua/threat/4c12e2276a6f43b3` | 2026-12-02 09:31 | 8.3 | Missing translation | No edition | 404 | none | noindex | no | UA translation not rendered |
| `b2659a44053d01c8` | UA | `/ua/threat/b2659a44053d01c8` | 2026-12-02 07:26 | 10.3 | Missing translation | No edition | 404 | none | noindex | no | UA translation not rendered |
| `312bdd98ad18bed7` | UA | `/ua/threat/312bdd98ad18bed7` | 2026-12-01 19:59 | 21.8 | Missing translation | No edition | 404 | none | noindex | no | UA translation not rendered |
| `65ee5a5b0935ecf9` | UA | `/ua/threat/65ee5a5b0935ecf9` | 2026-12-01 16:07 | 25.7 | Missing translation | No edition | 404 | none | noindex | no | UA translation not rendered |
| `fed00cf74f222417` | UA | `/ua/threat/fed00cf74f222417` | 2026-12-01 11:08 | 30.6 | Missing translation | No edition | 404 | none | noindex | no | UA translation not rendered |
| `e0b15f17e88bdd76` | UA | `/ua/threat/e0b15f17e88bdd76` | 2026-12-01 10:00 | 31.8 | Missing translation | No edition | 404 | none | noindex | no | UA translation not rendered |
| `461d139653d3040a` | UA | `/ua/threat/461d139653d3040a` | 2026-12-01 10:00 | 31.8 | Missing translation | No edition | 404 | none | noindex | no | UA translation not rendered |
| `4ddf5e4bc844d142` | UA | `/ua/threat/4ddf5e4bc844d142` | 2026-12-01 10:00 | 31.8 | Missing translation | No edition | 404 | none | noindex | no | UA translation not rendered |
| `c23cde02a82c0d07` | UA | `/ua/threat/c23cde02a82c0d07` | 2026-12-01 08:00 | 33.8 | Missing translation | No edition | 404 | none | noindex | no | UA translation not rendered |
| `cab8c362c90d91f6` | UA | `/ua/threat/cab8c362c90d91f6` | 2026-12-01 07:37 | 34.2 | Missing translation | No edition | 404 | none | noindex | no | UA translation not rendered |
| `32213a0307af4ca8` | UA | `/ua/threat/32213a0307af4ca8` | 2026-12-01 04:26 | 37.3 | Missing translation | No edition | 404 | none | noindex | no | UA translation not rendered |
| `403dd4f2ca743033` | UA | `/ua/threat/403dd4f2ca743033` | 2026-12-01 04:20 | 37.4 | Missing translation | No edition | 404 | none | noindex | no | UA translation not rendered |
| `f8ae97dd429d302f` | UA | `/ua/threat/f8ae97dd429d302f` | 2026-12-01 03:10 | 38.6 | Missing translation | No edition | 404 | none | noindex | no | UA translation not rendered |
| `d786a04e5e925c3e` | UA | `/ua/threat/d786a04e5e925c3e` | 2026-11-30 14:02 | 51.7 | Missing translation | No edition | 404 | none | noindex | no | UA translation not rendered |
| `f8b6c594d05d4108` | UA | `/ua/threat/f8b6c594d05d4108` | 2026-11-28 13:32 | 100.2 | Missing translation | No edition | 404 | none | noindex | no | UA translation not rendered |
| `98be6a877e816947` | UA | `/ua/threat/98be6a877e816947` | 2026-11-28 06:08 | 107.6 | Missing translation | No edition | 404 | none | noindex | no | UA translation not rendered |
| `9064d3864e250d50` | UA | `/ua/threat/9064d3864e250d50` | 2026-11-27 15:06 | 122.7 | Missing translation | No edition | 404 | none | noindex | no | UA translation not rendered |
| `319bafb516c229f7` | UA | `/ua/threat/319bafb516c229f7` | 2026-11-27 08:10 | 129.6 | Missing translation | No edition | 404 | none | noindex | no | UA translation not rendered |
| `57d73d788295d6a0` | UA | `/ua/threat/57d73d788295d6a0` | 2026-11-26 13:23 | 148.4 | Missing translation | No edition | 404 | none | noindex | no | UA translation not rendered |
| `5e5b0d3bb248d414` | UA | `/ua/threat/5e5b0d3bb248d414` | 2026-11-26 02:20 | 159.4 | Missing translation | No edition | 404 | none | noindex | no | UA translation not rendered |
| `47c6e40ac66c9d3b` | UA | `/ua/threat/47c6e40ac66c9d3b` | 2026-11-24 08:44 | 201.0 | Missing translation | No edition | 404 | none | noindex | no | UA translation not rendered |
| `d70285cdacc0c3a7` | UA | `/ua/threat/d70285cdacc0c3a7` | 2026-11-24 04:02 | 205.7 | Missing translation | No edition | 404 | none | noindex | no | UA translation not rendered |
| `8dee64bf666c5ac0` | UA | `/ua/threat/8dee64bf666c5ac0` | 2026-11-23 07:04 | 226.7 | Missing translation | No edition | 404 | none | noindex | no | UA translation not rendered |
| `552b60cb29a0722a` | UA | `/ua/threat/552b60cb29a0722a` | 2026-11-21 06:49 | 275.0 | Missing translation | No edition | 404 | none | noindex | no | UA translation not rendered |
