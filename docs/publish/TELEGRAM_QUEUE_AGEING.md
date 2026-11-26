# Telegram queue ageing: the expiry guard

26 Nov 2026. Code: `cyberalertx/publish/orchestrator.py` (`effective_priority`,
`_selector`, `_guard_readiness`); tests: `tests/test_telegram_ageing.py`.

## Problem

Each publisher run (`cyberalertx-telegram.timer`, ten a day) sends at most one
Telegram post per language, highest priority first. Priority is fixed when the
job is planned (Breaking 100, Daily Top 51-60, ordinary 10), so a stream of
newer Daily Top stories can outrank an older one on every run until its 48 h
publication window closes. Inception (`s:dd727fa5922c78`, priority 54) was due
from 25 Nov 12:00 and lost every slot to newer top stories. Between 5 and 26
Nov, 13 Daily Top jobs expired unsent that way (6 EN, 7 UA).

## Rule

Within `expiry_guard_hours` (default 10) of its window closing, a Daily Top
Telegram job that is **ready to send** is scheduled at an effective priority of
99. Otherwise the effective priority is the stored one.

- Never rewrites the stored `priority`: the effective value is computed per run.
- Breaking (100) is never touched and always ranks above a guarded job.
- Ordinary stories (10) are not boosted: newest-first stays (with more
  qualifying stories than slots, an oldest-first order posts an ever-staler
  backlog), and the surplus still ages out by design.
- "Ready" is checked live for the guarded jobs only: the article is stored and
  inside the window, its edition is available (rendered, not withheld) and it
  has its illustration when the channel requires one. A job that is not ready
  keeps its stored priority, so it cannot take a slot it would only give back.
  Readiness is re-checked every run: a job that becomes ready inside the guard
  is boosted at once (waiting never uses up anything).
- Guarded jobs go earliest-expiry first; then the stored priority, newest
  article, creation time and job id, so the order is total and deterministic.
  With no guarded job the order is exactly the previous one.
- EN and UA are separate slots and are aged independently (a UA-only story
  only competes in UA).
- Unchanged: one post per language per run, retries and backoff, deduplication,
  publication windows, job ids, history, website jobs and all Threads
  scheduling (Threads jobs are never boosted).

10 h is the smallest guard that leaves at least three scheduled runs before
any expiry time on the current timer (the longest gap is 00:15 to 06:15): one
attempt and two retries after a temporary error.

`CYBERALERTX_PUBLISH_EXPIRY_GUARD_HOURS=0` turns it off (the previous order),
read by every run; no restart needed.

## Diagnostics

- Every run's JSON summary has `ageing`: each guarded job with `priority`,
  `effective_priority` and the reason (or why it was not boosted).
- `tools.publish run` / `cycle` without `--send` (preview) print
  `effective_priority` and `priority_reason` per job.
- `tools.publish pending` prints the effective priority under any job the guard
  covers.

## Replay of the real history (5-26 Nov 2026)

All 210 real publisher runs (journal start times) over a copy of the job store:
real job arrival times, 48 h windows and the real delivery failures (photo
refused). The simulator reproduces the real outcome of 343 of 344 jobs under
the current rule, and the shipped selector reproduces the simulated policy run
for run.

| Policy | Daily Top expired EN / UA | Displaced to expiry EN / UA | Published later EN / UA | Breaking delayed |
|---|---|---|---|---|
| current | 6 / 7 | - | - | - |
| linear +0.5/h, cap 10 (top only) | 0 / 0 | 5 / 3 | 50 / 55 | 0 |
| linear +1/h, cap 20 (top only) | 0 / 0 | 4 / 3 | 54 / 61 | 0 |
| linear +1/h, cap 48 (all stories) | 0 / 0 | 3 / 5 | 55 / 60 | 0 |
| guard 8 h | 0 / 0 | 3 / 2 | 25 / 32 | 0 |
| **guard 10 h (chosen)** | **0 / 0** | **3 / 2** | **29 / 37** | **0** |
| guard 12 h | 0 / 0 | 4 / 3 | 29 / 38 | 0 |

With the 10 h guard all 13 expired Daily Top jobs (6 EN, 7 UA) would have been
sent before expiry. Displaced to expiry: 3 EN and 2 UA ordinary (priority 10)
stories. Breaking posts: never later. Volume: unchanged per run (one per
language); over the period 107 instead of 104 EN posts and 116 instead of 111
UA (5.17 and 5.60 a day instead of 5.02 and 5.36), because rescued stories fill
slots that would otherwise have gone to stories that then expired anyway. The
cost: some newer top stories wait one or more runs (29 EN, 37 UA published
later, all still inside their windows). Stress test: when the attempt made
inside the guard fails once (temporary error), 24 of 25 such jobs are still
sent before expiry (8 h guard: 23 of 24; 12 h: 26 of 29).
