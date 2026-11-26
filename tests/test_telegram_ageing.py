"""Telegram queue ageing: the expiry guard (26 Nov 2026).

Priority is set when a job is planned and each run sends one Telegram post per
language, so newer Daily Top stories kept outranking an older one until its
48 h window closed: Inception (s:dd727fa5922c78, priority 54) was due from
25 Nov 12:00 and lost every slot to newer top stories; 13 Daily Top jobs
expired that way between 5 and 26 Nov. A replay of the real run history
chose the narrowest fix that ends it: within 10 h of its window closing, a
*ready* Daily Top job is scheduled at 99 (below Breaking). The stored
priority never changes.
"""
from __future__ import annotations

import random
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

import httpx

from cyberalertx.publish.jobs import PublicationJob
from cyberalertx.publish.orchestrator import EffectivePriority, PublishPolicy, _selector, effective_priority
from tests.test_publication import NOW, Bot, _with_illustration, go, item, settings, setup, statuses, view

POLICY = PublishPolicy()


def tg(n: int, loc: str = "en") -> str:
    return f"s:{n:04d}:{loc}:telegram:initial"


def sent_titles(bot: Bot, chat: str) -> list[str]:
    return [b["text"].split("\n")[0] for b in bot.sent("sendMessage") if b["chat_id"] == chat]


def first(bot: Bot, chat: str) -> str:
    return sent_titles(bot, chat)[0]


# ---------------------------------------------------------------- the rule

def test_an_old_top_story_overtakes_newer_routine_top_stories_before_it_expires(tmp_path: Path) -> None:
    old, new = item(1, hours_ago=40), item(2, hours_ago=1)          # old: 8 h of its 48 h window left
    store, src, d, bot = setup(tmp_path, old, new, v=view(old, new, top={"s:0001": 10, "s:0002": 1}))
    assert store.get(tg(1)).priority == 51 and store.get(tg(2)).priority == 60    # type: ignore[union-attr]
    rep = go(store, src, d, limit=1)
    assert "Story 1" in first(bot, "@fake_en") and "Story 1" in first(bot, "@fake_ua")
    assert statuses(store)[tg(2)] == "scheduled"                     # the newer story waits one run, not dropped
    guarded = {a["job_id"]: a for a in rep.ageing}
    assert guarded[tg(1)]["priority"] == 51 and guarded[tg(1)]["effective_priority"] == 99
    assert "expiry guard: 8.0 h" in guarded[tg(1)]["reason"]
    assert store.get(tg(1)).priority == 51                            # type: ignore[union-attr]  # never rewritten


def test_before_the_guard_the_order_is_unchanged(tmp_path: Path) -> None:
    old, new = item(1, hours_ago=30), item(2, hours_ago=1)          # 18 h left: outside the 10 h guard
    store, src, d, bot = setup(tmp_path, old, new, v=view(old, new, top={"s:0001": 10, "s:0002": 1}))
    rep = go(store, src, d, limit=1)
    assert "Story 2" in first(bot, "@fake_en") and rep.ageing == []


def test_breaking_keeps_precedence_over_a_guarded_story(tmp_path: Path) -> None:
    old, brk = item(1, hours_ago=42), item(2, hours_ago=1)
    store, src, d, bot = setup(tmp_path, old, brk, v=view(old, brk, top={"s:0001": 10}, breaking={"s:0002": "ev"}))
    assert store.get(tg(2)).priority == 100                           # type: ignore[union-attr]
    go(store, src, d, limit=1)
    assert "Story 2" in first(bot, "@fake_en") and "Story 2" in first(bot, "@fake_ua")
    go(store, src, d, now=NOW + timedelta(hours=2), limit=1)          # the guarded story goes next run
    assert statuses(store)[tg(1)] == statuses(store)[tg(1, "ua")] == "published"


def test_breaking_and_ordinary_stories_are_never_boosted() -> None:
    for prio in (100, 10, 50):
        j = _job(prio, hours_left=2)
        assert effective_priority(j, NOW, POLICY, ready=True) == EffectivePriority(prio)


def test_en_and_ua_queues_age_independently(tmp_path: Path) -> None:
    # A Ukrainian article: UA channel only. Its guard must not touch the EN slot.
    ua_old, en_new = item(1, hours_ago=41, language="ua"), item(2, hours_ago=1)
    store, src, d, bot = setup(tmp_path, ua_old, en_new, v=view(ua_old, en_new, top={"s:0001": 10, "s:0002": 1}))
    assert tg(1) not in statuses(store)                               # no EN job for a UA article
    go(store, src, d, limit=1)
    assert "Story 1" in first(bot, "@fake_ua")                        # UA: the guarded story
    assert "Story 2" in first(bot, "@fake_en")                        # EN: unaffected
    assert statuses(store)[tg(2, "ua")] == "scheduled"


# ---------------------------------------------------------------- readiness: no boost for what cannot be sent

def test_a_job_waiting_for_its_illustration_gets_no_boost_then_ages_once_ready(tmp_path: Path) -> None:
    old, new, newer = item(1, hours_ago=39), item(2, hours_ago=2), item(3, hours_ago=1)
    v = view(old, new, newer, top={"s:0001": 10, "s:0002": 2, "s:0003": 1})
    store, src, d, bot = setup(tmp_path, old, new, newer, v=v, s=settings(require_illustration=True))
    _with_illustration(src, new)
    _with_illustration(src, newer)
    rep = go(store, src, d, limit=1)
    assert {a["job_id"]: a["reason"] for a in rep.ageing}[tg(1)] == "not boosted: waiting for the story's illustration"
    assert not any("Story 1" in b["caption"] for b in bot.sent("sendPhoto"))
    assert store.get(tg(1)).attempts == 0                             # type: ignore[union-attr]  # nothing spent
    _with_illustration(src, old)                                      # its image arrives
    go(store, src, d, now=NOW + timedelta(hours=2), limit=1)
    assert statuses(store)[tg(1)] == "published"                      # boosted at once, ahead of 'new'
    assert statuses(store)[tg(2)] == "scheduled"


def test_a_withheld_edition_gets_no_boost(tmp_path: Path) -> None:
    old, new = item(1, hours_ago=40), item(2, hours_ago=1)
    store, src, d, bot = setup(tmp_path, old, new, v=view(old, new, top={"s:0001": 10, "s:0002": 1}))
    src.review[(old.fingerprint, "en")] = "held"
    rep = go(store, src, d, limit=1)
    assert "Story 2" in first(bot, "@fake_en") and "Story 1" in first(bot, "@fake_ua")
    assert {a["job_id"]: a["reason"] for a in rep.ageing}[tg(1)] == "not boosted: edition not available"


def test_threads_scheduling_is_unchanged() -> None:
    j = _job(51, hours_left=2, destination="threads@en")
    assert effective_priority(j, NOW, POLICY, ready=True) == EffectivePriority(51)


# ---------------------------------------------------------------- expiry and retry window

def test_a_temporary_failure_inside_the_guard_still_leaves_a_retry(tmp_path: Path) -> None:
    bot = Bot({"sendMessage": [httpx.Response(502, json={"ok": False, "description": "Bad Gateway"})]})
    old, new = item(1, hours_ago=39), item(2, hours_ago=1)
    store, src, d, _ = setup(tmp_path, old, new, bot=bot, s=settings(channels={"en": "@fake_en"}),
                             v=view(old, new, top={"s:0001": 10, "s:0002": 1}))
    go(store, src, d, limit=1)
    assert statuses(store)[tg(1)] == "retrying"                       # 502: temporary
    go(store, src, d, now=NOW + timedelta(hours=2), limit=1)          # next run, 7 h left: still guarded
    assert statuses(store)[tg(1)] == "published" and statuses(store)[tg(2)] == "scheduled"


def test_the_guard_ends_with_the_window() -> None:
    assert effective_priority(_job(54, hours_left=0.01), NOW, POLICY, ready=True).value == 99
    assert effective_priority(_job(54, hours_left=-0.01), NOW, POLICY, ready=True) == EffectivePriority(54)
    assert effective_priority(_job(54, hours_left=10.0), NOW, POLICY, ready=True).value == 99
    assert effective_priority(_job(54, hours_left=10.01), NOW, POLICY, ready=True) == EffectivePriority(54)


def test_ten_hours_leave_at_least_three_scheduled_runs_before_any_expiry() -> None:
    """cyberalertx-telegram.timer: 00,06,08,10,12,14,16,18,20,22:15 Kyiv (+ up to 2 min)."""
    kyiv, slots = ZoneInfo("Europe/Kyiv"), (0, 6, 8, 10, 12, 14, 16, 18, 20, 22)
    for minute in range(0, 24 * 60, 5):
        expires = datetime(2026, 11, 27, tzinfo=kyiv) + timedelta(minutes=minute)
        runs = [datetime(2026, 11, 27, h, 17, tzinfo=kyiv) + timedelta(days=dd) for dd in (-1, 0) for h in slots]
        assert sum(1 for t in runs if expires - timedelta(hours=10) <= t < expires) >= 3, expires


def test_the_guard_can_be_turned_off() -> None:
    off = PublishPolicy(expiry_guard_hours=0)
    assert effective_priority(_job(54, hours_left=2), NOW, off, ready=True) == EffectivePriority(54)


# ---------------------------------------------------------------- determinism

def _job(prio: int, *, hours_left: float, destination: str = "telegram", n: int = 1, loc: str = "en",
         created: datetime = NOW) -> PublicationJob:
    published = NOW - timedelta(hours=48) + timedelta(hours=hours_left)
    return PublicationJob(job_id=f"s:{n:04d}:{loc}:{destination}:initial", story_key=f"s:{n:04d}", fingerprint=f"{n:016x}",
                          locale=loc, destination=destination, priority=prio, scheduled_at=NOW.isoformat(),
                          article_published_at=published.isoformat(), created_at=created.isoformat())


class _Dest:
    def enabled(self, locale: str) -> bool:
        return True


def _order(jobs: list[PublicationJob], *, now: datetime | None = NOW, limit: int = 99) -> list[str]:
    select = _selector({"telegram": _Dest()}, POLICY, limit, now=now, ready={j.job_id: True for j in jobs})
    return [j.job_id for j in select(list(jobs))]


def test_guarded_jobs_go_earliest_expiry_first_and_ties_are_stable() -> None:
    a, b = _job(51, hours_left=3, n=1), _job(58, hours_left=6, n=2)
    c, routine = _job(55, hours_left=3, n=3), _job(60, hours_left=40, n=4)
    # earliest expiry first; same expiry: the higher stored priority; then the routine story
    want = [c.job_id, a.job_id, b.job_id, routine.job_id]
    for seed in range(20):
        jobs = [a, b, c, routine]
        random.Random(seed).shuffle(jobs)
        assert _order(jobs) == want


def test_without_any_guarded_job_the_order_is_exactly_the_previous_one() -> None:
    rnd = random.Random(7)
    jobs = [_job(rnd.choice([10, 51, 55, 58, 60, 100]), hours_left=rnd.uniform(10.5, 47), n=i,
                 created=NOW - timedelta(minutes=rnd.randrange(600))) for i in range(40)]

    def newest(j: PublicationJob) -> float:
        return -datetime.fromisoformat(j.article_published_at).timestamp()
    previous = sorted(jobs, key=lambda j: (-j.priority, newest(j), j.created_at))
    assert _order(jobs) == [j.job_id for j in previous]
    assert _order(jobs, now=None) == [j.job_id for j in previous]     # selector without a clock: same


def test_one_post_per_language_per_run_is_kept() -> None:
    jobs = [_job(54, hours_left=2, n=i, loc=loc) for i in range(5) for loc in ("en", "ua")]
    picked = _order(jobs, limit=1)
    assert sorted(j.split(":")[2] for j in picked) == ["en", "ua"]


def test_dry_run_shows_base_and_effective_priority(tmp_path: Path) -> None:
    old, new = item(1, hours_ago=40), item(2, hours_ago=1)
    store, src, d, bot = setup(tmp_path, old, new, v=view(old, new, top={"s:0001": 10, "s:0002": 1}))
    before = {j.job_id: j.to_dict() for j in store.all()}
    rep = go(store, src, d, dry_run=True, limit=1)
    prev = {p["job_id"]: p for p in rep.previews}
    assert prev[tg(1)]["priority"] == 51 and prev[tg(1)]["effective_priority"] == 99
    assert prev[tg(1)]["priority_reason"].startswith("expiry guard")
    assert tg(2) not in prev                                          # the one EN slot went to the guarded job
    assert {j.job_id: j.to_dict() for j in store.all()} == before and not bot.calls   # nothing written, nothing sent
