"""The admin overview (O105): what it counts, what it asks of the editor, and
what it shows.

The page it replaced mixed all-time totals with today's, counted each
Telegram post twice, called quality-gate refusals "delivery problems" and
listed 👎 votes the reader had taken back. Each test below pins one of those
down, plus the to-do list, the audience view, sign-in tracking and escaping.
"""
from __future__ import annotations

import base64
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from cyberalertx.api.admin import AdminGuard
from cyberalertx.api.admin.overview_page import render_overview, sparkline
from cyberalertx.api.app import build_app
from cyberalertx.feedback import parse_submission, summarize
from cyberalertx.ops import briefing as br, health, readmodel as rm
from cyberalertx.publish.jobs import PublicationJob

NOW = datetime(2026, 12, 14, 12, 30, tzinfo=timezone.utc)          # 14:30 in Kyiv
TOKEN = "o" * 48


def job(n: str, dest: str, loc: str, status: str, *, at: datetime = NOW - timedelta(hours=1), err: str = "",
        cat: str = "", story: str = "", url: str = "") -> PublicationJob:
    return PublicationJob(job_id=f"s:{n}:{loc}:{dest}:initial", story_key=story or f"s:{n}", fingerprint=f"{n:0>16}",
                          locale=loc, destination=dest, status=status, last_error=err, error_category=cat,
                          completed_at=at.isoformat() if status == "published" else "", updated_at=at.isoformat(),
                          published_url=url)


def title_for(fp: str, locale: str) -> str:
    return {"0000000000000001": "Citrix gateways hijacked"}.get(fp, "")


# ---------------------------------------------------------------- what counts as a failure

def test_a_quality_gate_refusal_is_held_back_not_a_failure() -> None:
    held = job("1", "threads@en", "en", "failed", err="editorial gate: image names 'DIN'", cat="invalid_content")
    tg_held = job("2", "telegram", "ua", "failed", err="quality gate: what_to_do[2] in wrong script", cat="invalid_content")
    broken = job("3", "threads@ua", "ua", "failed", err="HTTP 400 OAuthException", cat="temporary")
    old = job("4", "telegram", "en", "failed", err="photo refused", cat="temporary", at=NOW - timedelta(days=26))
    jobs = [held, tg_held, broken, old]
    assert [j.job_id for j in br.delivery_errors(jobs, NOW)] == [broken.job_id]   # recent, real errors only
    assert len(br.held_back(jobs, NOW - timedelta(days=7))) == 2
    todos = br.todos(now=NOW, jobs=jobs, pending=[], review_mode="flag", ingest_stopped=False, last_cycle=NOW,
                     sources_failing=[], newest_article=NOW, website=("healthy", ""), threads_accounts={},
                     threads_enabled=True, down_votes=[], title_for=title_for, failed_logins_24h=0, failed_addresses=0)
    assert [t.title for t in todos] == ["1 post failed to send in the last 7 days"]
    assert "Threads UA: HTTP 400 OAuthException" in todos[0].detail


def test_only_send_errors_make_the_publication_worker_amber(tmp_path: Path) -> None:
    from cyberalertx.publish.config import build_telegram_settings
    from cyberalertx.threads.config import ThreadsSettings
    src = rm.OpsSources(items=lambda: [], posts=lambda: [], data_dir=tmp_path)

    def worker(jobs: list[PublicationJob]) -> str:
        r = health.system_report(src, jobs, now=NOW, health={}, metrics={}, threads_settings=ThreadsSettings(),
                                 threads_accounts={}, telegram=build_telegram_settings(), intel_ok=True,
                                 frontend=lambda: ("healthy", ""), database=lambda: ("not_configured", ""),
                                 units=lambda: {})
        return next(c.status for c in r.checks if c.name == "Publication worker")

    gated = [job("1", "threads@en", "en", "failed", cat="invalid_content"), job("2", "telegram", "en", "published")]
    assert worker(gated) == "healthy"
    assert worker(gated + [job("3", "telegram", "ua", "failed", cat="temporary")]) == "warning"


# ---------------------------------------------------------------- counting

def test_each_post_is_counted_once_and_website_pages_are_not_posts() -> None:
    jobs = [job("1", "telegram", "en", "published"), job("1", "telegram", "ua", "published"),
            job("1", "website", "en", "published"), job("1", "website", "ua", "published"),
            job("1", "threads@en", "en", "published", url="https://www.threads.com/@cyberalertx/post/X")]
    ledger = [{"timestamp": (NOW - timedelta(hours=1)).isoformat(), "locale": "en", "fingerprint": "1"},
              {"timestamp": (NOW - timedelta(hours=1)).isoformat(), "locale": "ua", "fingerprint": "1"}]
    o = br.output(jobs=jobs, ledger=ledger, items=[], story_first_seen=[], now=NOW)
    assert o.sent_today == {"telegram": 2, "threads": 1}          # the ledger repeats the jobs; not added again
    assert o.daily_sent[-1] == 3
    start, end, _ = rm.kyiv_day(NOW)
    [story] = br.sent_stories(jobs, start, end, title_for)
    assert story.title == "Citrix gateways hijacked"
    assert [(d.platform, d.edition) for d in story.deliveries] == [("telegram", "en"), ("telegram", "ua"),
                                                                   ("threads", "en")]


def test_the_legacy_ledger_counts_only_without_telegram_jobs() -> None:
    ledger = [{"timestamp": (NOW - timedelta(hours=2)).isoformat(), "locale": "en"}]
    o = br.output(jobs=[], ledger=ledger, items=[], story_first_seen=[], now=NOW)
    assert o.sent_today == {"telegram": 1, "threads": 0}


def test_a_retracted_down_vote_is_not_a_complaint() -> None:
    """2 Oct 2026: a reader clicked 👎 and took it back three seconds later.
    The overview kept listing it as a recent 👎 for ten weeks."""
    t0 = NOW - timedelta(days=1)
    recs = [parse_submission({"id": "a2c9b41769a0c066", "locale": "en", "kind": "vote", "vote": v, "previous": p},
                             now=t0 + timedelta(seconds=i))
            for i, (p, v) in enumerate([("none", "up"), ("up", "down"), ("down", "up")])]
    s = summarize(recs, now=NOW)
    assert (s.up, s.down) == (1, 0) and s.recent_down == []
    kept = summarize(recs[:2], now=NOW)                            # not taken back: still listed
    assert len(kept.recent_down) == 1


# ---------------------------------------------------------------- audience

def snap(day: str, platform: str, edition: str, **metrics: int) -> dict[str, Any]:
    return {"date": day, "platform": platform, "edition": edition, "status": "ok", "metrics": metrics,
            "account": f"@cax_{edition}"}


def test_audience_change_is_against_the_snapshot_a_week_earlier() -> None:
    records = {f"{d}|threads|en": snap(d, "threads", "en", followers=f, views=v)
               for d, f, v in [("2026-12-06", 2, 100), ("2026-12-07", 4, 50), ("2026-12-13", 10, 659),
                               ("2026-12-14", 11, 459)]}
    records["2026-12-14|telegram|ua"] = snap("2026-12-14", "telegram", "ua", members=4)
    rows = {(a.platform, a.edition): a for a in br.audience(records, [], [], NOW)}
    th = rows[("threads", "en")]
    assert (th.value, th.change_7d) == (11, 7)                    # 14 Dec vs 7 Dec
    assert th.views_7d == 659 + 459 and th.views_prev_7d == 100 + 50
    assert th.series[-1] == 11 and th.series[0] is None
    tg = rows[("telegram", "ua")]
    assert (tg.value, tg.change_7d) == (4, None)                  # no snapshot a week back: no fake zero


def test_follow_clicks_count_people_and_compare_weeks() -> None:
    days = {"2026-12-14|telegram|en": {"likely_human": 3, "crawler": 9},
            "2026-12-09|threads|ua": {"likely_human": 2},
            "2026-12-05|threads|en": {"likely_human": 5, "prefetch": 4}}
    totals = {"telegram|en|article": {"likely_human": 3, "crawler": 9}, "threads|ua|header": {"likely_human": 2}}
    c = br.follow_clicks({"available": True, "days": days}, {"available": True, "totals": totals}, NOW)
    assert c.by_platform == {"telegram": (3, 0), "threads": (2, 5)}
    assert c.placements == [("article", 3), ("header", 2)]


# ---------------------------------------------------------------- pulses, to-do, headline

def pulse_rows(last_tg: datetime | None, threads_states: dict[str, str] | None = None) -> list[br.Pulse]:
    aud = [br.ChannelAudience("telegram", "en", "", "members", 9, 1, (), None, None, 3, last_tg),
           br.ChannelAudience("threads", "en", "", "followers", 11, 7, (), 1, 1, 2, NOW - timedelta(hours=5))]
    return br.pulses(now=NOW, last_cycle=NOW - timedelta(minutes=10), sources_total=9, sources_failing=[],
                     newest_article=NOW - timedelta(hours=1), last_brief=NOW - timedelta(minutes=40),
                     audience_rows=aud, telegram_enabled=True, threads_enabled=True,
                     threads_states=threads_states or {"en": "connected"}, website=("healthy", "HTTP 200"))


def test_pulses_follow_each_channels_normal_rhythm() -> None:
    tones = {p.key: p.tone for p in pulse_rows(NOW - timedelta(hours=11))}
    assert tones == {"sources": "ok", "writing": "ok", "telegram": "ok", "threads": "ok", "website": "ok"}
    assert br.headline(pulse_rows(NOW - timedelta(hours=11)), []) == ("ok", "Everything is running · nothing needs you")
    late = {p.key: (p.tone, p.state) for p in pulse_rows(NOW - timedelta(hours=16))}
    assert late["telegram"] == ("warn", "Quiet for 16 h")       # past the 12 h night pause
    assert {p.key: p.tone for p in pulse_rows(NOW - timedelta(hours=30))}["telegram"] == "bad"
    broken = {p.key: (p.tone, p.state) for p in pulse_rows(NOW, {"en": "needs_reconnect"})}
    assert broken["threads"] == ("bad", "Reconnect needed")


def test_todos_put_what_is_broken_first_and_say_where_to_act() -> None:
    class Acc:
        status, username, expires_at = "needs_reconnect", "cyberalertx", ""

    class Post:
        quality = {"scored_at": (NOW - timedelta(days=3)).isoformat()}

    jobs = [job("9", "telegram", "en", "outcome_unknown")]
    down = [{"id": "0000000000000001", "locale": "en", "timestamp": (NOW - timedelta(days=2)).isoformat(),
             "reason": "too_vague", "reason_label": "Too vague"}]
    todos = br.todos(now=NOW, jobs=jobs, pending=[Post(), Post()], review_mode="flag", ingest_stopped=False,
                     last_cycle=NOW, sources_failing=["Krebs"], newest_article=NOW, website=("healthy", ""),
                     threads_accounts={"en": Acc()}, threads_enabled=True, down_votes=down, title_for=title_for,
                     failed_logins_24h=12, failed_addresses=2)
    assert [(t.tone, t.href) for t in todos] == [
        ("bad", "/admin/publishing?status=outcome_unknown"), ("bad", "/admin/threads"), ("warn", "/admin/sources"),
        ("warn", "/admin/review"), ("warn", "/admin/feedback"), ("warn", "/admin/system")]
    review = todos[3]
    assert review.title == "2 posts to check" and "The oldest has waited 3 days." in review.detail
    assert "“Citrix gateways hijacked” (Too vague)" in todos[4].detail
    tone, line = br.headline([], todos)
    assert tone == "bad" and line == "1 post may or may not have gone out · 5 more things need you"


def test_signins_list_each_address_once_and_mark_this_device() -> None:
    entries = [{"at": (NOW - timedelta(hours=h)).isoformat(), "address": a, "action": "sign-in"}
               for h, a in [(1, "203.0.113.7"), (30, "203.0.113.7"), (50, "198.51.100.9"), (24 * 9, "192.0.2.1")]]
    rows = br.signins(entries, NOW, current="203.0.113.7")
    assert [(r.address, r.days, r.current) for r in rows] == [("203.0.113.7", 2, True), ("198.51.100.9", 1, False)]


# ---------------------------------------------------------------- rendering

def brief(**kw: Any) -> br.Brief:
    base: dict[str, Any] = dict(
        now=NOW, tone="ok", headline="Everything is running · nothing needs you", pulses=pulse_rows(NOW), todos=[],
        output=br.output(jobs=[], ledger=[], items=[], story_first_seen=[], now=NOW), sent=[], audience=[],
        clicks=br.FollowClicks(True, {"telegram": (3, 1)}, [("article", 3)]), votes_30d=(1, 0),
        security=br.Security(0, 0, 0, []))
    base.update(kw)
    return br.Brief(**base)


def test_the_page_escapes_everything_from_outside_and_runs_no_script() -> None:
    evil = "<img src=x onerror=alert(1)>"
    start, end, _ = rm.kyiv_day(NOW)
    sent = br.sent_stories([job("1", "telegram", "en", "published", url="javascript:alert(1)")], start, end,
                           lambda fp, loc: evil)
    html = render_overview(brief(sent=sent, todos=[br.Todo("warn", evil, evil, "/admin/review", "Review")]))
    assert evil not in html and "&lt;img src=x onerror=alert(1)&gt;" in html
    assert "javascript:" not in html                              # only https links become links
    assert "<script" not in html.lower()
    assert "Updated 14:30 Kyiv" in html and "Nothing needs you right now." not in html


def test_the_page_reads_in_question_order() -> None:
    html = render_overview(brief())
    order = [html.index(h) for h in ('id="status-h"', 'id="todo-h"', 'id="today-h"', 'id="sent-h"', 'id="aud-h"',
                                      'id="sec-h"')]
    assert order == sorted(order)
    assert "Nothing needs you right now." in html and "too few to judge" in html


def test_sparkline_leaves_gaps_for_missing_days() -> None:
    svg = sparkline([1, 2, None, 4, 5])
    assert svg.count("<polyline") == 2 and "<circle" in svg
    assert "<polyline" not in sparkline([None, 3])


# ---------------------------------------------------------------- through the app

def _auth(ip: str = "203.0.113.7") -> dict[str, str]:
    return {"Authorization": "Basic " + base64.b64encode(f"editor:{TOKEN}".encode()).decode(), "X-Real-IP": ip}


@pytest.fixture
def client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> TestClient:
    import cyberalertx.api.app as app_mod
    from tests.test_api import _FakeService, _item
    monkeypatch.setenv("CYBERALERTX_ADMIN_TOKEN", TOKEN)
    monkeypatch.setattr(app_mod, "_publish_jobs_path", lambda: tmp_path / "publish_jobs.json")
    monkeypatch.setattr(health, "probe_units", lambda: {})
    return TestClient(build_app(service=_FakeService([_item(url_id="a")]), feedback_path=tmp_path / "f.jsonl",
                                admin_guard=AdminGuard(), follow_dir=tmp_path / "metrics"))


def test_the_overview_lists_who_signed_in(client: TestClient) -> None:
    client.get("/admin/", headers=_auth("198.51.100.9"))
    for _ in range(3):
        html = client.get("/admin/", headers=_auth()).text
    who = html.split('id="sec-h"', 1)[1]
    assert re.search(r'203\.0\.113\.7</span> <b>this device</b>', who)
    assert "198.51.100.9" in who and "If you don't recognise an address" in who
    events = client.get("/admin/system", headers=_auth()).text.split("Recent activity", 1)[1]
    assert "sign-in" not in events.split("Recorded failures", 1)[0]   # access is not activity


def test_pipeline_and_destinations_moved_to_system_health(client: TestClient) -> None:
    home = client.get("/admin/", headers=_auth()).text
    system = client.get("/admin/system", headers=_auth()).text
    for heading in ("Pipeline stages", "Destinations", "Recent activity"):
        assert f"<h2>{heading}" in system and f"<h2>{heading}" not in home
