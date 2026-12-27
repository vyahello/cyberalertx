# How CyberAlertX was built

A short history of the project from its first commit on 12 May 2026 to
27 December 2026. It explains why the system looks the way it does. Codes such as
O27 refer to the [issue register](release/OPEN_ISSUES.md), which holds the
evidence for each one.

## Timeline

```mermaid
timeline
  title CyberAlertX in 2026
  May : Proof of concept : Site live in EN and UA : Scheduled AI briefs
  June to August : Telegram channels : Strict typing : One story per event
  September to October : Real audience numbers : Reader feedback : Locked admin
  November : Evidence apart from severity : Immutable releases : Own illustrations : Threads : New design
  December : Archive in search : New admin overview : Alerts : Own database host
```

## May: a proof of concept goes live

The first commit already had the shape the project still has: fetch RSS, filter,
enrich, rank, store, and let an AI model write a short brief in two languages. It
was live within days, behind nginx and systemd.

Two decisions from this month still hold. AI runs on a timer, never inside a page
request. And the rules that decide what matters are plain code, so the same input
always gives the same result. At the end of May the briefs moved from the metered
API to the Claude CLI.

## June to August: channels, and one story per event

Telegram publishing started on 7 June, with a ledger that prevents double posts.
The first pace flooded the channels and was slowed twice within a week.

Readers then saw the same news three times, once per outlet. Clustering (31 July
and 12 August) joined coverage of one event into one story. The same weeks brought
strict type checking and a rewrite of the briefs for people who are not
specialists.

## September to October: measuring honestly

Raw traffic looked healthy until the statistics were rebuilt from the server log.
About 79% of requests had never come through Cloudflare and were probes, and two
scrapers accounted for 44% of what remained. The analytics tool now removes both
and prints what it removed. Reader feedback and a locked admin area followed.

## November: from news site to threat briefing

The largest change of the project was made on 4 November.

- **Evidence became separate from severity.** Until then a serious topic could make
  a story sound confirmed when the source had only reported a possibility.
- **Releases became immutable.** The server had been updating itself from Git on
  each push. Now a release is built and verified first, and going back takes one
  command.
- **A single publication queue** replaced the separate Telegram script.

The first day in production found a slow path. With the larger pages, each missing
brief cost several database round trips, a feed took over 5 seconds, and pages
refreshed empty (O27). The fix, a key list kept in memory, is why feed requests
make no database queries today.

**Illustrations** went through four versions in two weeks. The first drew every
story from the same set of boxes and read as wallpaper. The version in use, V4.1,
shows what the story is about. A trial run published five images nobody had
reviewed, and all five were wrong in some detail (O57). Since then new renderers
are tried on candidates that cannot reach the site. V4.1 has drawn every new image
since 20 November.

**Threads** opened on 6 November with two accounts. Its posts are written from the
source article, because the first tests showed that shortening our own brief
repeated advice the source had never given.

The month ended with a new site design, share images for each language and checks
that every linked CVE record exists.

## December: growth, and the cost of small assumptions

A baseline on 2 December showed that search engines could see only part of the
site. The sitemap covered about two weeks of stories and sometimes none, and pages
for missing translations answered "OK" (O83 to O89). The whole archive is now
listed, missing editions are real 404s, and follow clicks and channel growth are
measured.

Several problems of this month had the same pattern: one stuck item, or one
unnoticed default, held up everything behind it.

| What happened | Cause | What changed |
|---|---|---|
| Important stories waited behind trivial ones (O90, O95, O96) | One slot per hour or channel, taken by a failing or minor story | Failures back off, unready posts give up their turn, importance decides the order |
| Threads was silent for two days (O107) | The CLI followed a personal setting and thought longer than its time limit | Model and effort are pinned; one story cannot hold the queue |
| Nobody noticed at once (O108) | A fault was visible only in the admin | The API can send alerts to Telegram |
| The home page stood still for two days (O109) | Image lookups slowed with every new story until the page refresh timed out | Images are indexed by article; the feed takes under half a second |
| The database provider announced a block (O110) | The app re-read its archive all day over a metered network | The database runs on the same server, with a nightly backup |

## What we learned

- **Old data that looks normal is the worst failure.** Keeping the last good page
  protects readers, and it also hides a fault. Freshness has to be checked
  separately from "is it up".
- **A default is a dependency.** Anything taken from a person's own settings will
  change some day.
- **One slot needs a rule for the item that cannot use it.**
- **Measure before you trust a number,** including your own traffic.
- **A backup counts only after a restore.** The nightly job had to be fixed on the
  day it was first tested.

## Where it stands

On 27 December 2026:

| | |
|---|---|
| Stories in the archive | 3,805, since 20 March 2026 |
| Published briefs | 5,934 (2,676 EN and 3,258 UA) |
| Addresses in the sitemap | 5,944 |
| Backend tests | about 3,360 |
| Scenes in the illustration library | 43 |

The archive starts earlier than the first commit because the first runs also read
older entries from the feeds.

Open work is listed in the [issue register](release/OPEN_ISSUES.md). Reports of the
individual phases are in the [documentation index](README.md#historical-records).
