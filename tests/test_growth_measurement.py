"""Growth Phase 1 / C: campaign-tagged links (C1), the /go click aggregate
(C2), the daily channel snapshot (C3) and the privacy rules (C4)."""
from __future__ import annotations

import json
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any
from urllib.parse import parse_qsl, urlsplit

import httpx
import pytest
from fastapi.testclient import TestClient

from cyberalertx.api.app import build_app
from cyberalertx.metrics import channels as ch
from cyberalertx.metrics.follow import RETENTION_DAYS, Click, FollowStore, InvalidClick, bucket, classify
from cyberalertx.publish.links import link_variants, tracked_link
from cyberalertx.threads.format import TEXT_LIMIT, threads_length, with_tracked_link

ART = "https://cyberalertx.com/ua/threat/0123456789abcdef"
NOW = datetime(2026, 12, 2, 10, 30, tzinfo=timezone.utc)   # 12:30 in Kyiv

CHROME = {
    "user-agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/140.0 Safari/537.36",
    "sec-fetch-user": "?1", "sec-fetch-mode": "navigate", "sec-fetch-dest": "document",
}


# ------------------------------------------------------------------ C1: UTM


@pytest.mark.parametrize("platform, locale", [("telegram", "en"), ("telegram", "ua"), ("threads", "en"),
                                              ("threads", "ua")])
def test_tracked_link_tags_and_keeps_the_destination(platform: str, locale: str) -> None:
    url = f"https://cyberalertx.com/{locale}/threat/0123456789abcdef"
    tagged = tracked_link(url, platform, locale=locale)
    parts = urlsplit(tagged)
    assert f"{parts.scheme}://{parts.netloc}{parts.path}" == url          # same article, same locale
    assert dict(parse_qsl(parts.query)) == {"utm_source": platform, "utm_medium": "social", "utm_campaign": locale}


def test_tracked_link_preserves_existing_query_and_fragment() -> None:
    tagged = tracked_link(ART + "?ref=x&a=1&utm_source=newsletter#top", "telegram", locale="ua")
    q = parse_qsl(urlsplit(tagged).query)
    assert q[:3] == [("ref", "x"), ("a", "1"), ("utm_source", "newsletter")]   # never overwritten
    assert ("utm_medium", "social") in q and urlsplit(tagged).fragment == "top"


@pytest.mark.parametrize("bad", [dict(platform="x"), dict(locale="de"), dict(url="/ua/threat/x"),
                                 dict(url="javascript:alert(1)")])
def test_tracked_link_rejects_unknown_platform_edition_or_url(bad: dict[str, str]) -> None:
    args = {"url": ART, "platform": "telegram", "locale": "ua", **bad}
    with pytest.raises(ValueError):
        tracked_link(args["url"], args["platform"], locale=args["locale"])


def test_link_variants_end_with_the_plain_url() -> None:
    v = link_variants(ART, "threads", locale="ua")
    assert v[0].endswith("utm_campaign=ua") and "utm_campaign" not in v[1] and v[-1] == ART


def test_threads_post_takes_the_longest_variant_that_fits() -> None:
    body = "Short post.\n\nSource: X\n"
    assert with_tracked_link(body + ART, ART, locale="ua").endswith("utm_campaign=ua")
    # A post 10 characters under the limit: no tagged variant fits, the URL stays plain.
    filler = "x" * (TEXT_LIMIT - len(ART) - 10 - 1) + "\n"
    near = filler + ART
    assert with_tracked_link(near, ART, locale="ua") == near
    # A post with room for source+medium but not the campaign.
    short = ART + "?utm_source=threads&utm_medium=social"
    mid = "x" * (TEXT_LIMIT - len(short) - 1) + "\n" + ART
    out = with_tracked_link(mid, ART, locale="ua")
    assert out.endswith(short) and threads_length(out) <= TEXT_LIMIT
    # The words never change: only the trailing URL.
    assert out[: -len(short)] == mid[: -len(ART)]
    # Text that does not end with the article URL is left alone.
    assert with_tracked_link("no link here", ART, locale="ua") == "no link here"


def test_telegram_button_is_tagged_and_the_post_text_has_no_link() -> None:
    from cyberalertx.publish.format import render_buttons
    payload = {"id": "0123456789abcdef"}
    url = render_buttons(payload, locale="en", base_url="https://cyberalertx.com")["inline_keyboard"][0][0]["url"]
    assert url == "https://cyberalertx.com/en/threat/0123456789abcdef?utm_source=telegram&utm_medium=social&utm_campaign=en"


def test_operator_edit_keeps_the_buttons_a_post_was_sent_with() -> None:
    """Historical posts stay untouched: a caption correction never rewrites the link."""
    from cyberalertx.publish import edit as E

    class Job:
        job_id, fingerprint, locale, story_key = "j", "0123456789abcdef", "en", "s"
        history: list[dict[str, Any]] = []
        external_state = {"caption": "old", "buttons": {"inline_keyboard": [[{"text": "Read",
                          "url": "https://cyberalertx.com/en/threat/0123456789abcdef"}]]}}
        destination, status, external_id, phase, media_url = "telegram", "published", "5", "", "https://x/p.png"

    class Prepared:
        extra = {"caption": "new", "buttons": {"tagged": True}, "plain_buttons": {"plain": True}}
        text = "new"
        content_hash = "h"
    ledger = [{"message_id": 5, "chat": "@c", "locale": "en"}]
    plan = E.plan_edit(Job(), ledger=ledger, configured_chat="@c", prepare=lambda: Prepared())
    assert plan.proposed_buttons == Job.external_state["buttons"]
    Job.external_state = {"caption": "old"}                  # buttons never recorded
    plan = E.plan_edit(Job(), ledger=ledger, configured_chat="@c", prepare=lambda: Prepared())
    assert plan.proposed_buttons == {"plain": True}            # untagged, as sent before tagging


# ------------------------------------------------------------------ C2: classification


@pytest.mark.parametrize("method, headers, expected", [
    ("HEAD", CHROME, None),
    ("OPTIONS", CHROME, None),
    ("GET", CHROME, "likely_human"),
    ("GET", {**CHROME, "sec-fetch-user": ""}, "likely_human"),              # navigate + document
    ("GET", {"user-agent": CHROME["user-agent"]}, "unverified"),            # no Sec-Fetch-*
    ("GET", {**CHROME, "sec-purpose": "prefetch;prerender"}, "prefetch"),
    ("GET", {**CHROME, "purpose": "prefetch"}, "prefetch"),
    ("GET", {"user-agent": "TelegramBot (like TwitterBot)"}, "crawler"),
    ("GET", {"user-agent": "facebookexternalhit/1.1"}, "crawler"),
    ("GET", {"user-agent": "Mozilla/5.0 (compatible; Googlebot/2.1)"}, "crawler"),
    ("GET", {"user-agent": "curl/8.5"}, "crawler"),
    ("GET", {}, "crawler"),
    # People reading inside an app's browser are people.
    ("GET", {**CHROME, "user-agent": CHROME["user-agent"] + " Telegram-Android/11.2"}, "likely_human"),
    ("GET", {**CHROME, "user-agent": CHROME["user-agent"] + " Instagram 300.0"}, "likely_human"),
])
def test_classify(method: str, headers: dict[str, str], expected: str | None) -> None:
    assert classify(method, headers) == expected


@pytest.mark.parametrize("bad", [{"platform": "rss"}, {"platform": "https://evil"}, {"edition": "de"},
                                 {"placement": "sidebar"}, {"story": "../../etc"}, {"story": "XYZ"}])
def test_click_fields_are_allowlisted(bad: dict[str, str]) -> None:
    with pytest.raises(InvalidClick):
        Click.parse({"platform": "telegram", "edition": "en", "placement": "footer", **bad})


@pytest.mark.parametrize("platform", ["telegram", "threads"])
def test_profile_and_article_clicks_are_counted(platform: str) -> None:
    """`profile`: the links in our own Threads bio and Telegram description
    (docs/growth/CHANNEL_PROFILES.md); `article`: the article-end prompt, with its story."""
    assert Click.parse({"platform": platform, "edition": "ua", "placement": "profile"}).key() == \
        f"{platform}|ua|profile|"
    assert Click.parse({"platform": platform, "edition": "en", "placement": "article",
                        "story": "65410d09bff03b02"}).key() == f"{platform}|en|article|65410d09bff03b02"


def test_store_keeps_only_aggregate_counts(tmp_path: Path) -> None:
    store = FollowStore(tmp_path)
    c = Click("telegram", "ua", "footer")
    for cls in ("likely_human", "likely_human", "crawler", "prefetch"):
        store.record(c, cls, NOW)
    store.record(Click("threads", "en", "article", "0123456789abcdef"), "unverified", NOW)
    data = json.loads(store.path.read_text())
    assert bucket(NOW) == "2026-12-02T12"                     # Kyiv local hour
    assert data["buckets"]["2026-12-02T12"]["telegram|ua|footer|"] == {
        "requests": 4, "likely_human": 2, "crawler": 1, "prefetch": 1}
    assert data["buckets"]["2026-12-02T12"]["threads|en|article|0123456789abcdef"]["requests"] == 1
    assert data["retention_days"] == RETENTION_DAYS


def test_store_prunes_buckets_past_retention(tmp_path: Path) -> None:
    store = FollowStore(tmp_path)
    c = Click("threads", "en", "header")
    store.record(c, "likely_human", NOW - timedelta(days=RETENTION_DAYS + 2))
    store.record(c, "likely_human", NOW - timedelta(days=RETENTION_DAYS - 2))
    store.record(c, "likely_human", NOW)
    assert len(json.loads(store.path.read_text())["buckets"]) == 2


def test_summary_totals(tmp_path: Path) -> None:
    store = FollowStore(tmp_path)
    store.record(Click("telegram", "en", "header"), "likely_human", NOW)
    store.record(Click("telegram", "en", "header"), "crawler", NOW)
    s = store.summary()
    assert s["totals"]["telegram|en|header"] == {"requests": 2, "likely_human": 1, "crawler": 1}
    assert s["days"]["2026-12-02|telegram|en"]["requests"] == 2


def _app(tmp_path: Path, hosts: set[str] | None = None) -> TestClient:
    return TestClient(build_app(follow_dir=tmp_path / "metrics", seo_dir=tmp_path / "seo",
                                internal_hosts=hosts if hosts is not None else {"testclient"}))


def test_internal_endpoint_records_without_ip_or_user_agent(tmp_path: Path) -> None:
    c = _app(tmp_path)
    r = c.post("/internal/follow-click", json={
        "platform": "telegram", "edition": "ua", "placement": "footer", "method": "GET",
        "headers": {**CHROME, "x-forwarded-for": "203.0.113.7", "cookie": "sid=abc"}},
        headers={"x-real-ip": "203.0.113.7"})
    assert r.status_code == 204 and r.headers["cache-control"] == "no-store"
    raw = (tmp_path / "metrics" / "follow_clicks.json").read_text()
    for secret in ("203.0.113.7", "Mozilla", "Chrome", "sid=abc", "testclient"):
        assert secret not in raw
    assert json.loads(raw)["buckets"]
    # every file the store wrote holds counts only
    assert sorted(p.name for p in (tmp_path / "metrics").iterdir()) == ["follow_clicks.json", "follow_clicks.lock"]


def test_internal_endpoint_ignores_head_and_rejects_bad_fields(tmp_path: Path) -> None:
    c = _app(tmp_path)
    assert c.post("/internal/follow-click", json={"platform": "threads", "edition": "en", "placement": "header",
                                                 "method": "HEAD", "headers": CHROME}).status_code == 204
    assert not (tmp_path / "metrics" / "follow_clicks.json").exists()
    assert c.post("/internal/follow-click", json={"platform": "evil", "edition": "en", "placement": "header",
                                                 "method": "GET"}).status_code == 400


def test_internal_endpoint_refuses_non_loopback_peers(tmp_path: Path) -> None:
    c = _app(tmp_path, hosts={"127.0.0.1"})                      # TestClient's peer is "testclient"
    r = c.post("/internal/follow-click", json={"platform": "telegram", "edition": "en",
                                              "placement": "footer", "method": "GET", "headers": CHROME})
    assert r.status_code == 404
    assert not (tmp_path / "metrics" / "follow_clicks.json").exists()


# ------------------------------------------------------------------ C3: snapshots


class _Insights:
    def __init__(self, followers: int = 42, fail: Exception | None = None, day_fail: Exception | None = None):
        self.followers, self.fail, self.day_fail = followers, fail, day_fail
        self.calls: list[tuple[list[str], int | None, int | None]] = []

    def user_insights(self, user_id: str, token: str, metrics: list[str], *, since_unix: int | None = None,
                      until_unix: int | None = None) -> list[dict[str, Any]]:
        self.calls.append((metrics, since_unix, until_unix))
        if self.fail:
            raise self.fail
        if metrics == ["followers_count"]:
            return [{"name": "followers_count", "total_value": {"value": self.followers}}]
        if self.day_fail:
            raise self.day_fail
        return [{"name": "views", "values": [{"value": 120}]},
                *({"name": m, "total_value": {"value": 3}} for m in ("likes", "replies", "reposts", "quotes")),
                {"name": "clicks", "link_total_values": [{"value": 4, "link_url": "x"}, {"value": 1, "link_url": "y"}]}]


def _targets(tg: dict[str, Any], th: _Insights) -> list[ch.Target]:
    def telegram(day: date, ed: str) -> tuple[dict[str, int | None], dict[str, str]]:
        v = tg[ed]
        if isinstance(v, Exception):
            raise v
        return {"members": v}, {}

    def threads(day: date) -> tuple[dict[str, int | None], dict[str, str]]:
        return ch.threads_metrics(th, "1", "tok", day - timedelta(days=1))
    return [ch.Target("telegram", "en", "@cyberalertx_en", lambda d: telegram(d, "en")),
            ch.Target("telegram", "ua", "@cyberalertx_ua", lambda d: telegram(d, "ua")),
            ch.Target("threads", "ua", "@cyberalertx_ua", threads)]


def test_snapshot_records_once_per_kyiv_day(tmp_path: Path) -> None:
    store = ch.SnapshotStore(tmp_path)
    th = _Insights()
    first = ch.run_snapshot(store, _targets({"en": 8, "ua": 4}, th), NOW)
    assert [r["action"] for r in first] == ["recorded"] * 3
    assert first[2]["metrics"] == {"followers": 42, "views": 120, "likes": 3, "replies": 3, "reposts": 3,
                                   "quotes": 3, "clicks": 5}
    calls = len(th.calls)
    again = ch.run_snapshot(store, _targets({"en": 9, "ua": 5}, th), NOW + timedelta(hours=5))
    assert [r["action"] for r in again] == ["kept"] * 3 and len(th.calls) == calls   # no API calls
    assert again[0]["metrics"] == {"members": 8}
    tomorrow = ch.run_snapshot(store, _targets({"en": 9, "ua": 5}, th), NOW + timedelta(days=1))
    assert [r["action"] for r in tomorrow] == ["recorded"] * 3
    data = json.loads(store.path.read_text())
    assert sorted(data["records"]) == sorted(
        f"{d}|{p}|{e}" for d in ("2026-12-02", "2026-12-03")
        for p, e in (("telegram", "en"), ("telegram", "ua"), ("threads", "ua")))


def test_threads_day_metrics_cover_the_previous_kyiv_day() -> None:
    th = _Insights()
    ch.threads_metrics(th, "1", "tok", date(2026, 12, 1))
    _, since, until = th.calls[1]
    assert since is not None and until is not None
    assert datetime.fromtimestamp(since, ch.KYIV).isoformat() == "2026-12-01T00:00:00+02:00"
    assert until - since == 86400


def test_failures_are_stored_as_errors_never_zero(tmp_path: Path) -> None:
    store = ch.SnapshotStore(tmp_path)
    th = _Insights(day_fail=RuntimeError("HTTP 500"))
    recs = ch.run_snapshot(store, _targets({"en": ch.SnapshotError("rate_limit", "HTTP 429"), "ua": 4}, th), NOW)
    en, ua, threads = recs
    assert en["status"] == "error" and en["metrics"] == {} and en["errors"] == {"all": "rate_limit"}
    assert ua["status"] == "ok"
    assert threads["status"] == "partial" and threads["metrics"]["followers"] == 42
    assert threads["metrics"]["views"] is None and threads["errors"]["views"] == "unavailable"
    stored = json.loads(store.path.read_text())["records"]
    assert 0 not in [v for r in stored.values() for v in r["metrics"].values() if r["status"] != "ok"]


def test_failed_records_retry_at_most_hourly(tmp_path: Path) -> None:
    store = ch.SnapshotStore(tmp_path)
    tg: dict[str, Any] = {"en": ch.SnapshotError("network", "x"), "ua": 4}
    ch.run_snapshot(store, _targets(tg, _Insights()), NOW)
    tg["en"] = 8
    soon = ch.run_snapshot(store, _targets(tg, _Insights()), NOW + timedelta(minutes=20))
    assert soon[0]["action"] == "kept (retry later)" and soon[0]["status"] == "error"
    later = ch.run_snapshot(store, _targets(tg, _Insights()), NOW + timedelta(hours=2))
    assert later[0]["action"] == "recorded" and later[0]["metrics"] == {"members": 8}


def test_telegram_fetch_redacts_the_bot_token() -> None:
    token = "123456:AAH-secretsecretsecret_value"

    def handler(req: httpx.Request) -> httpx.Response:
        assert req.url.path == f"/bot{token}/getChatMemberCount"
        return httpx.Response(200, json={"ok": True, "result": 8})
    http = httpx.Client(transport=httpx.MockTransport(handler))
    assert ch.telegram_members(token, "@cyberalertx_en", http=http) == 8

    def broken(req: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError(f"cannot reach {req.url}")
    http = httpx.Client(transport=httpx.MockTransport(broken))
    with pytest.raises(ch.SnapshotError) as exc:
        ch.telegram_members(token, "@cyberalertx_en", http=http)
    assert token not in str(exc.value) and exc.value.category == "network"


def test_scrub_removes_tokens_from_any_text() -> None:
    assert ch.scrub("GET https://api.telegram.org/bot123:ABC-def/getMe failed") == \
        "GET https://api.telegram.org/bot[redacted]/getMe failed"
    assert "THAA" not in ch.scrub("https://graph.threads.com/v1.0/me?access_token=THAAxyz&x=1")


def test_snapshot_from_env_without_credentials_records_not_configured(tmp_path: Path,
                                                                      monkeypatch: pytest.MonkeyPatch) -> None:
    for k in ("CYBERALERTX_TELEGRAM_BOT_TOKEN", "CYBERALERTX_TELEGRAM_CHANNEL_EN", "CYBERALERTX_TELEGRAM_CHANNEL_UA",
              "CYBERALERTX_THREADS_ACCOUNTS", "THREADS_EN_ACCESS_TOKEN", "THREADS_UA_ACCESS_TOKEN"):
        monkeypatch.delenv(k, raising=False)
    http = httpx.Client(transport=httpx.MockTransport(lambda r: pytest.fail("no network without credentials")))
    recs = ch.snapshot_from_env(tmp_path, NOW, http=http, threads_client=object())
    assert len(recs) == 4 and all(r["status"] == "error" for r in recs)
    assert {r["errors"]["all"] for r in recs} == {"not_configured"}
    out = "\n".join(ch.summarize(recs))
    assert "n/a" in out or "no metrics" in out


def test_maintain_timer_takes_the_snapshot_and_tests_do_not(monkeypatch: pytest.MonkeyPatch) -> None:
    from cyberalertx.tools import threads as tool
    calls: list[str] = []
    monkeypatch.setattr(tool, "_maintain_tokens", lambda client=None: 0)
    monkeypatch.setattr(tool, "_channel_snapshot", lambda: calls.append("snap"))
    assert tool.cmd_maintain(None, client=object()) == 0 and calls == []      # type: ignore[arg-type]
    assert tool.cmd_maintain(None) == 0 and calls == ["snap"]                   # type: ignore[arg-type]
