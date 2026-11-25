"""A CVE is linked only when its record exists (25 Nov 2026).

The Hacker News' GeoServer article named CVE-2026-120705 and CVE-2026-129243:
real as reported, but with no published record yet, so the NVD pages the site
and Telegram linked said "CVE ID Not Found". Now each ID is checked (NVD, then
CVE.org) and linked only when a record exists and the source names it; any
other ID is shown as plain text. No test here touches the network: lookups go
through a fake `Fetch`.
"""
from __future__ import annotations

import json
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Mapping

import pytest

from cyberalertx.intel import cve_records as R
from cyberalertx.models import NewsItem
from cyberalertx.publish.format import render_message

NOW = datetime(2026, 11, 25, 21, 0, tzinfo=timezone.utc)
GEOSERVER = ("Threat actors are actively exploiting two newly patched security flaws in GeoServer, according to "
             "watchTowr. The vulnerabilities in question are CVE-2026-120705 and CVE-2026-129243, details of which "
             "are below - CVE-2026-120705 (CVSS score: 8.6) - An arbitrary file read vulnerability")


class FakeRegistries:
    """NVD and CVE.org as dicts: ID -> NVD vulnStatus / CVE.org state. Counts calls."""

    def __init__(self, nvd: Mapping[str, str] | None = None, cve_org: Mapping[str, str] | None = None,
                 down: bool = False, limited: bool = False) -> None:
        self.nvd, self.cve_org, self.down, self.limited = dict(nvd or {}), dict(cve_org or {}), down, limited
        self.calls: list[str] = []

    def get(self, url: str, headers: Mapping[str, str]) -> tuple[int, Any]:
        self.calls.append(url)
        if self.down:
            raise R.LookupError_("ConnectError")
        if url.startswith(R.NVD_API):
            if self.limited:
                return 403, None
            cid = url.split("cveId=", 1)[1]
            if cid in self.nvd:
                return 200, {"totalResults": 1, "vulnerabilities": [{"cve": {"id": cid, "vulnStatus": self.nvd[cid]}}]}
            return 200, {"totalResults": 0, "vulnerabilities": []}
        cid = url.rsplit("/", 1)[1]
        if cid in self.cve_org:
            return 200, {"cveMetadata": {"cveId": cid, "state": self.cve_org[cid]}}
        return 404, {"error": "CVE_RECORD_DNE", "message": "The cve record for the cve id does not exist."}

    def fetch(self) -> R.Fetch:
        return R.Fetch(self.get)


def refresh(path: Path, ids: list[str], reg: FakeRegistries, now: datetime = NOW, **kw: Any) -> R.RefreshReport:
    return R.refresh(path, ids, fetch=reg.fetch(), now=now, nvd_key="", sleep=lambda _s: None, **kw)


# ---------------------------------------------------------------- the lookup

@pytest.mark.parametrize("nvd,cve_org,expected", [
    ({"CVE-2026-1": "Analyzed"}, {}, "nvd"),
    ({"CVE-2026-1": "Awaiting Analysis"}, {}, "nvd"),           # NVD has the page even before analysis
    ({"CVE-2026-1": "Rejected"}, {}, "rejected"),
    ({}, {"CVE-2026-1": "PUBLISHED"}, "cve_org"),                 # NVD has not caught up yet
    ({}, {"CVE-2026-1": "REJECTED"}, "rejected"),
    ({}, {}, "missing"),                                          # the GeoServer IDs today
])
def test_each_id_is_classified_by_where_its_record_exists(nvd: dict[str, str], cve_org: dict[str, str],
                                                          expected: str) -> None:
    assert R.check_one("cve-2026-1", FakeRegistries(nvd, cve_org).fetch())[0] == expected


def test_a_registry_that_cannot_answer_is_not_an_answer() -> None:
    with pytest.raises(R.LookupError_):
        R.check_one("CVE-2026-1", FakeRegistries(down=True).fetch())
    with pytest.raises(R.LookupError_):
        R.check_one("CVE-2026-1", FakeRegistries(limited=True).fetch())


# ---------------------------------------------------------------- the record file

def test_refresh_records_results_and_rechecks_only_what_may_change(tmp_path: Path) -> None:
    path = tmp_path / R.CVE_RECORDS
    reg = FakeRegistries(nvd={"CVE-2026-76904": "Deferred"})
    rep = refresh(path, ["CVE-2026-120705", "CVE-2026-76904"], reg)
    assert rep.checked == {"CVE-2026-120705": "missing", "CVE-2026-76904": "nvd"}
    rec = R.load_records(path)
    assert rec["CVE-2026-76904"]["next_check"] == ""                      # final: never again
    assert rec["CVE-2026-120705"]["next_check"] == "2026-11-25T22:00:00+00:00"   # missing: in an hour
    # Too early for the missing one, never for the NVD one: nothing to do.
    reg.calls.clear()
    assert refresh(path, ["CVE-2026-120705", "CVE-2026-76904"], reg, NOW + timedelta(minutes=30)).checked == {}
    assert reg.calls == []
    # The record gets published: the next due check turns it into a link.
    reg.nvd["CVE-2026-120705"] = "Received"
    rep = refresh(path, ["CVE-2026-120705"], reg, NOW + timedelta(hours=1))
    assert rep.checked == {"CVE-2026-120705": "nvd"}
    assert R.link_for("CVE-2026-120705", R.load_records(path)) == "https://nvd.nist.gov/vuln/detail/CVE-2026-120705"


def test_a_missing_record_backs_off_and_stops_after_thirty_days(tmp_path: Path) -> None:
    path = tmp_path / R.CVE_RECORDS
    reg = FakeRegistries()
    t = NOW
    gaps = []
    for _ in range(7):
        refresh(path, ["CVE-2026-129243"], reg, t)
        nxt = datetime.fromisoformat(R.load_records(path)["CVE-2026-129243"]["next_check"])
        gaps.append(nxt - t)
        t = nxt
    assert [g.total_seconds() / 3600 for g in gaps] == [1, 2, 4, 8, 16, 24, 24]
    refresh(path, ["CVE-2026-129243"], reg, NOW + timedelta(days=31))
    assert R.load_records(path)["CVE-2026-129243"]["next_check"] == ""     # given up: stays unlinked


def test_an_outage_or_rate_limit_leaves_ids_unverified_and_writes_nothing_wrong(tmp_path: Path) -> None:
    path = tmp_path / R.CVE_RECORDS
    rep = refresh(path, ["CVE-2026-1", "CVE-2026-2"], FakeRegistries(down=True))
    assert rep.checked == {} and set(rep.errors) == {"CVE-2026-1", "CVE-2026-2"} and not path.exists()
    reg = FakeRegistries(limited=True)
    rep = refresh(path, ["CVE-2026-1", "CVE-2026-2", "CVE-2026-3"], reg)
    assert len(reg.calls) == 1 and rep.skipped_budget == 2                 # stops at the first rate-limit answer


def test_budget_new_ids_first_and_dry_run(tmp_path: Path) -> None:
    path = tmp_path / R.CVE_RECORDS
    ids = [f"CVE-2026-{1000 + n}" for n in range(5)]
    rep = refresh(path, ids, FakeRegistries(), max_lookups=2, dry_run=True)
    assert len(rep.checked) == 2 and rep.skipped_budget == 3 and not path.exists()
    refresh(path, ids[:2], FakeRegistries())
    assert R.due_ids(ids, R.load_records(path), NOW)[:3] == ids[2:]        # never-checked before re-checks


def test_an_unreadable_record_file_links_nothing(tmp_path: Path) -> None:
    path = tmp_path / R.CVE_RECORDS
    path.write_text("{not json")
    assert R.load_records(path) == {}


# ---------------------------------------------------------------- what may be linked

RECORDS = {"CVE-2026-76904": {"status": "nvd"}, "CVE-2026-55555": {"status": "cve_org"},
           "CVE-2026-120705": {"status": "missing"}, "CVE-2026-11111": {"status": "rejected"},
           "CVE-2026-99999": {"status": "nvd"}}


def test_only_verified_ids_named_in_the_source_are_linked() -> None:
    source = f"{GEOSERVER} Earlier: CVE-2026-76904. Also CVE-2026-55555 and CVE-2026-11111."
    shown = ["CVE-2026-120705", "CVE-2026-129243", "CVE-2026-76904", "CVE-2026-55555", "CVE-2026-11111",
             "CVE-2026-99999"]
    assert R.links_for(shown, source, RECORDS) == {
        "CVE-2026-76904": "https://nvd.nist.gov/vuln/detail/CVE-2026-76904",
        "CVE-2026-55555": "https://www.cve.org/CVERecord?id=CVE-2026-55555",
    }
    # missing, unchecked, rejected: text. CVE-2026-99999 has a record but the source never names it.


# ---------------------------------------------------------------- the API payload

def test_the_geoserver_post_links_neither_unpublished_id(monkeypatch: pytest.MonkeyPatch) -> None:
    from tests.test_api import _FakeService

    item = NewsItem(title="Hackers Exploit Two GeoServer Flaws as Researchers Warn of Unauthenticated RCE Chains",
                    source="The Hacker News", url="https://thehackernews.com/2026/11/hackers-exploit-two-geoserver-flaws-as.html",
                    published_at=NOW, raw_content=GEOSERVER, language="en", category="vulnerability",
                    source_tier="trusted")
    records: dict[str, dict[str, Any]] = {"CVE-2026-120705": {"status": "missing"}}
    monkeypatch.setattr(R, "load_records", lambda _p: records)
    payload = _FakeService([item]).render(item)
    labels = [r["label"] for r in payload["translations"]["en"]["references"]]
    assert {"CVE-2026-120705", "CVE-2026-129243"} <= set(labels)          # still shown as identifiers
    assert payload["cve_links"] == {}                                     # ... but linked to nothing
    assert "nvd.nist.gov" not in render_message(payload, locale="en", base_url="https://cyberalertx.com")
    # Once NVD publishes one, that one (only) becomes a link — on the site and in Telegram.
    records["CVE-2026-129243"] = {"status": "nvd"}
    payload = _FakeService([item]).render(item)
    assert payload["cve_links"] == {"CVE-2026-129243": "https://nvd.nist.gov/vuln/detail/CVE-2026-129243"}


def test_the_website_edition_hash_does_not_change_when_a_record_is_verified(monkeypatch: pytest.MonkeyPatch) -> None:
    """Links live beside the edition, so verifying a record never creates website update jobs."""
    from cyberalertx.publish.destinations import edition_hash
    from tests.test_api import _FakeService

    item = NewsItem(title="GeoServer flaws", source="The Hacker News", url="https://e.test/g", published_at=NOW,
                    raw_content=GEOSERVER, language="en", category="vulnerability", source_tier="trusted")
    monkeypatch.setattr(R, "load_records", lambda _p: {})
    before = edition_hash(_FakeService([item]).render(item), "en")
    monkeypatch.setattr(R, "load_records", lambda _p: {"CVE-2026-129243": {"status": "nvd"}})
    assert edition_hash(_FakeService([item]).render(item), "en") == before


# ---------------------------------------------------------------- Telegram

def _tg_payload(links: dict[str, str] | None) -> dict[str, Any]:
    p: dict[str, Any] = {
        "id": "f" * 16, "source": "The Hacker News", "source_url": "https://thehackernews.com/x",
        "threat_level": "High", "category": "vulnerability", "actionability_level": "informational",
        "evidence": {"exploitation": "confirmed", "unknowns": []}, "affected_platforms": [],
        "translations": {"en": {"title": "Two GeoServer flaws exploited",
                                "plain_summary": "Attackers exploit CVE-2026-120705 and CVE-2026-76904 in GeoServer.",
                                "short_summary": "", "why_it_matters": "", "what_to_do": [], "quick_facts": []}},
    }
    if links is not None:
        p["cve_links"] = links
    return p


def test_telegram_links_only_verified_records() -> None:
    msg = render_message(_tg_payload({"CVE-2026-76904": "https://nvd.nist.gov/vuln/detail/CVE-2026-76904"}),
                         locale="en", base_url="https://cyberalertx.com")
    assert '<a href="https://nvd.nist.gov/vuln/detail/CVE-2026-76904">CVE-2026-76904</a>' in msg
    assert "CVE-2026-120705" in msg and "detail/CVE-2026-120705" not in msg
    assert "nvd.nist.gov" not in render_message(_tg_payload(None), locale="en", base_url="https://cyberalertx.com")


def test_telegram_never_links_a_url_that_is_not_a_record_page() -> None:
    msg = render_message(_tg_payload({"CVE-2026-76904": "https://evil.test/CVE-2026-76904"}), locale="en",
                         base_url="https://cyberalertx.com")
    assert "evil.test" not in msg and "<a href" not in msg.split("🔗")[0]


# ---------------------------------------------------------------- wiring

def test_the_ingest_cycle_runs_the_check_and_survives_its_failure() -> None:
    from cyberalertx.pipeline.orchestrator import Pipeline

    class Repo:
        def known_fingerprints(self) -> set[str]:
            return set()

        def all(self) -> list[NewsItem]:
            return []

        def upsert_many(self, items: Any) -> list[NewsItem]:
            return []

    seen: list[int] = []

    def boom(items: Any) -> None:
        seen.append(len(items))
        raise RuntimeError("network down")

    result = Pipeline(sources=[], repository=Repo(), cve_check=boom, stories_dir=Path("/nonexistent")).run_once()
    assert seen == [0] and result.fetched == 0                            # called; the cycle still completed


def test_the_check_can_be_switched_off(monkeypatch: pytest.MonkeyPatch) -> None:
    from cyberalertx import main

    monkeypatch.setenv("CYBERALERTX_CVE_CHECK", "0")
    assert main._cve_check() is None
    monkeypatch.setenv("CYBERALERTX_CVE_CHECK", "1")
    assert callable(main._cve_check())


def test_the_tool_audit_and_dry_run_never_write(tmp_path: Path, capsys: pytest.CaptureFixture[str],
                                                monkeypatch: pytest.MonkeyPatch) -> None:
    from cyberalertx.tools import cves as T

    item = NewsItem(title="GeoServer flaws", source="The Hacker News", url="https://e.test/g", published_at=NOW,
                    raw_content=GEOSERVER, language="en", category="vulnerability", source_tier="trusted")
    (tmp_path / "items.json").write_text(json.dumps({"items": [{"fingerprint": item.fingerprint,
                                                                 **item.to_storage_dict()}]}))
    (tmp_path / "threat_posts.json").write_text(json.dumps({f"{item.fingerprint}:en": {
        "title": "t", "references": [{"type": "cve", "label": "CVE-2026-120705", "url": R.nvd_url("CVE-2026-120705")}]}}))
    assert T.main(["--data-dir", str(tmp_path), "audit"]) == 0
    out = capsys.readouterr().out
    assert "CVE-2026-120705" in out and "unchecked" in out and "(shown unlinked)" in out
    reg = FakeRegistries()
    monkeypatch.setattr(R, "http_fetch", lambda *a, **k: reg.fetch())
    monkeypatch.setattr("cyberalertx.intel.cve_records.time.sleep", lambda _s: None)
    assert T.main(["--data-dir", str(tmp_path), "check", "--dry-run"]) == 0
    assert not (tmp_path / R.CVE_RECORDS).exists() and reg.calls                # looked up, wrote nothing
    assert T.main(["--data-dir", str(tmp_path), "check", "not-a-cve"]) == 2


# ---------------------------------------------------------------- what Telegram actually sends

@pytest.mark.parametrize("links,expect_link", [({}, False), (None, False),
                                               ({"CVE-2026-129243": R.nvd_url("CVE-2026-129243")}, True)])
def test_the_telegram_post_that_is_sent_links_only_verified_records(tmp_path: Path, links: dict[str, str] | None,
                                                                    expect_link: bool) -> None:
    """End to end through the publication engine (plan -> run -> mocked Bot API):
    the caption actually sent never links an unverified CVE (no API payload
    `cve_links` = nothing verified), and links one whose record exists."""
    from tests.test_publication import _with_illustration, go, item, settings, setup

    it = item(1)
    store, src, d, bot = setup(tmp_path, it, s=settings(require_illustration=True))
    _with_illustration(src, it)
    for loc in ("en", "ua"):
        p = src.payloads[(it.fingerprint, loc)]
        p["translations"][loc]["plain_summary"] = {
            "en": "Attackers exploit CVE-2026-120705 and CVE-2026-129243 in GeoServer.",
            "ua": "Зловмисники використовують CVE-2026-120705 і CVE-2026-129243 у GeoServer."}[loc]
        if links is not None:
            p["cve_links"] = links
    go(store, src, d)
    sent = bot.sent("sendPhoto")
    assert {b["chat_id"] for b in sent} == {"@fake_en", "@fake_ua"}
    for b in sent:
        caption = b["caption"]
        assert "CVE-2026-120705" in caption and "detail/CVE-2026-120705" not in caption   # unverified: text
        assert ("nvd.nist.gov/vuln/detail/CVE-2026-129243" in caption) is expect_link
        assert all(re.match(r"https://(nvd\.nist\.gov/vuln/detail/|www\.cve\.org/CVERecord\?id=|"
                            r"cyberalertx\.com/|e\.test/)", u)
                   for u in re.findall(r'href="([^"]+)"', caption)), caption
