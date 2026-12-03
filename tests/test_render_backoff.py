"""Growth Phase 1.2: the generate queue moves past a failing edition (A), the
sitemap is rebuilt hourly by its own timer (B), and an article's lastmod is the
time its edition last changed (C)."""
from __future__ import annotations

import json
import os
import shutil
import subprocess
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, cast

import pytest

from cyberalertx.ai.cache import ThreatPostCache
from cyberalertx.ai.generator import ContentGenerator
from cyberalertx.ai.models import ThreatPost, ThreatPostResponse
from cyberalertx.ai.render_backoff import DELAYS, FILE_NAME, MAX_ATTEMPTS, RenderBackoff
from cyberalertx.api.app import _PostService
from cyberalertx.models import NewsItem
from cyberalertx.seo.sitemap import Inventory, build_inventory, build_xml, edition_lastmod, locale_post

REPO = Path(__file__).resolve().parents[1]
T0 = datetime(2026, 12, 3, 9, 0, tzinfo=timezone.utc)


class MockProvider:
    """Answers every prompt with the same English brief, so an English edition
    renders and a Ukrainian one fails validation (untranslated)."""
    name = "mock:test"

    def __init__(self) -> None:
        self.calls: list[tuple[str, str]] = []

    def generate_post(self, system: str, user: str) -> ThreatPostResponse:
        self.calls.append((system, user))
        return ThreatPostResponse(
            title="Patch widget v1.2 — remote code execution disclosed",
            short_summary="A flaw in widget v1.2 lets attackers run code on your server. A patch is available.",
            threat_level="High",
            why_it_matters="If exploited, attackers could fully take over the affected server.",
            affected_users=["Developers using widget", "Sysadmins running widget services"],
            what_to_do=["Update widget to v1.3 or later", "Audit your servers for IoCs"],
            what_not_to_do=["Don't expose the widget admin port to the public internet"],
            quick_facts=["Patch available", "Affects widget v1.2", "RCE"],
            emotional_weight=0.65,
            reading_time_seconds=25,
        )


def _gen(provider: MockProvider | None, cache: ThreatPostCache) -> ContentGenerator:
    return ContentGenerator(provider=cast(Any, provider), cache=cache)


# ------------------------------------------------------------------ A. the schedule

def test_failures_wait_6_12_24_hours_then_stop(tmp_path: Path) -> None:
    b = RenderBackoff(tmp_path)
    assert b.waiting("f" * 16, "ua", T0) is None
    w = b.record_failure("f" * 16, "ua", T0, "validation: untranslated")
    assert (w.failures, w.retry_at) == (1, T0 + timedelta(hours=6))
    assert b.waiting("f" * 16, "ua", T0 + timedelta(hours=5, minutes=59)) is not None
    assert b.waiting("f" * 16, "ua", T0 + timedelta(hours=6)) is None
    assert b.waiting("f" * 16, "en", T0) is None                       # the other edition is not held
    t = T0 + timedelta(hours=6)
    assert b.record_failure("f" * 16, "ua", t, "x").retry_at == t + timedelta(hours=12)
    t += timedelta(hours=12)
    assert b.record_failure("f" * 16, "ua", t, "x").retry_at == t + timedelta(hours=24)
    t += timedelta(hours=24)
    w = b.record_failure("f" * 16, "ua", t, "x")
    assert w.failures == MAX_ATTEMPTS == 4 and w.retry_at is None
    assert b.waiting("f" * 16, "ua", t + timedelta(days=13)) is not None   # no automatic retry
    assert [d.total_seconds() / 3600 for d in DELAYS] == [6, 12, 24]


def test_success_clears_and_the_file_survives_a_restart(tmp_path: Path) -> None:
    b = RenderBackoff(tmp_path)
    b.record_failure("a" * 16, "ua", T0, "provider: TimeoutError")
    b.record_failure("b" * 16, "ua", T0, "r" * 500)
    b.save()
    data = json.loads((tmp_path / FILE_NAME).read_text())
    assert data["version"] == 1 and set(data["entries"]) == {"a" * 16 + ":ua", "b" * 16 + ":ua"}
    assert len(data["entries"]["b" * 16 + ":ua"]["reason"]) == 200
    again = RenderBackoff(tmp_path)
    assert again.waiting("a" * 16, "ua", T0 + timedelta(hours=1)) is not None
    again.record_success("a" * 16, "ua")
    assert again.waiting("a" * 16, "ua", T0 + timedelta(hours=1)) is None
    assert not [p for p in tmp_path.iterdir() if p.name.startswith(".")]   # no temp file left


def test_old_entries_are_forgotten_and_a_corrupt_file_starts_empty(tmp_path: Path) -> None:
    b = RenderBackoff(tmp_path)
    b.record_failure("a" * 16, "ua", T0, "x")
    b.record_failure("b" * 16, "ua", T0 + timedelta(days=10), "x")
    b.prune(T0 + timedelta(days=15))
    assert list(b.entries()) == ["b" * 16 + ":ua"]
    (tmp_path / FILE_NAME).write_text("{not json")
    assert RenderBackoff(tmp_path).entries() == {}


# ------------------------------------------------------------------ A. the generate command

def _story(key: str, hours_ago: float) -> NewsItem:
    return NewsItem(
        title=f"Widget flaw {key}", source="BleepingComputer", url=f"https://e.test/{key}",
        published_at=datetime.now(timezone.utc) - timedelta(hours=hours_ago),
        raw_content="A widget flaw is exploited.", threat_score=70.0, category="vulnerability",
        actionability_level="urgent_action", actionability_score=0.9,
        source_tier="trusted", source_credibility_score=0.9, language="en",
    )


def _generate(monkeypatch: pytest.MonkeyPatch, tmp_path: Path, items: list[NewsItem], provider: MockProvider,
              *extra: str) -> tuple[int, ThreatPostCache]:
    """Run the real `generate` command; only the provider, the story list and
    the data directory are substituted."""
    import cyberalertx.ai.generator as gen_mod
    import cyberalertx.config as config_mod
    import cyberalertx.main as main_mod
    cache = ThreatPostCache(tmp_path / "threat_posts.json")
    monkeypatch.setattr(config_mod, "DATA_DIR", tmp_path)
    monkeypatch.setattr(gen_mod, "build_default_generator",
                        lambda **_: _gen(provider, cache))
    monkeypatch.setattr(_PostService, "list_items", lambda self: list(items))
    return main_mod.main(["generate", "--limit", "1", "--use-llm", *extra]), cache


def test_a_failing_edition_gives_the_next_hour_to_the_next_story(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> None:
    # The mock answers in English, so the Ukrainian edition fails validation
    # every time: the shape of e886e3341b3e3f53/ua.
    new, old = _story("new", 1), _story("old", 5)
    provider = MockProvider()
    rc, cache = _generate(monkeypatch, tmp_path, [new, old], provider)
    assert rc == 0
    assert cache.get(new.fingerprint, "en") is not None and cache.get(new.fingerprint, "ua") is None
    entry = RenderBackoff(tmp_path).entries()[f"{new.fingerprint}:ua"]
    assert entry["failures"] == 1 and entry["reason"].startswith("validation:")
    assert "failure 1, next try after" in capsys.readouterr().err

    calls = len(provider.calls)
    rc, cache = _generate(monkeypatch, tmp_path, [new, old], provider)
    assert rc == 0
    assert cache.get(old.fingerprint, "en") is not None                 # the slot went to the next story
    assert all(old.title in user for _, user in provider.calls[calls:])  # the waiting edition was not retried
    assert "backoff_waiting=1" in capsys.readouterr().err


def test_waiting_ends_after_the_delay_and_ignore_backoff_retries_now(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    it = _story("one", 1)
    provider = MockProvider()
    _generate(monkeypatch, tmp_path, [it], provider)
    calls = len(provider.calls)
    _generate(monkeypatch, tmp_path, [it], provider)
    assert len(provider.calls) == calls                                 # held: nothing else to do
    _generate(monkeypatch, tmp_path, [it], provider, "--ignore-backoff")
    assert len(provider.calls) > calls
    assert RenderBackoff(tmp_path).entries()[f"{it.fingerprint}:ua"]["failures"] == 2

    # Six hours later the held edition is tried again by an ordinary run.
    path = tmp_path / FILE_NAME
    data = json.loads(path.read_text())
    past = (datetime.now(timezone.utc) - timedelta(hours=13)).isoformat()
    data["entries"][f"{it.fingerprint}:ua"]["last_failure"] = past
    path.write_text(json.dumps(data))
    calls = len(provider.calls)
    _generate(monkeypatch, tmp_path, [it], provider)
    assert len(provider.calls) > calls


def test_a_success_clears_the_backoff(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    it = _story("fixed", 1)
    b = RenderBackoff(tmp_path)
    b.record_failure(it.fingerprint, "en", datetime.now(timezone.utc) - timedelta(hours=7), "provider: X")
    b.save()
    _, cache = _generate(monkeypatch, tmp_path, [it], MockProvider())
    assert cache.get(it.fingerprint, "en") is not None
    assert f"{it.fingerprint}:en" not in RenderBackoff(tmp_path).entries()


def test_offline_and_refresh_runs_keep_no_backoff(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    import cyberalertx.ai.generator as gen_mod
    import cyberalertx.config as config_mod
    import cyberalertx.main as main_mod
    it = _story("offline", 1)
    cache = ThreatPostCache(tmp_path / "threat_posts.json")
    monkeypatch.setattr(config_mod, "DATA_DIR", tmp_path)
    monkeypatch.setattr(gen_mod, "build_default_generator", lambda **_: _gen(None, cache))
    monkeypatch.setattr(_PostService, "list_items", lambda self: [it])
    main_mod.main(["generate", "--limit", "1"])
    assert not (tmp_path / FILE_NAME).exists()
    _generate(monkeypatch, tmp_path, [it], MockProvider(), "--refresh")
    assert not (tmp_path / FILE_NAME).exists()


# ------------------------------------------------------------------ A. the numero sign

def test_numero_sign_is_allowed_in_ukrainian() -> None:
    from cyberalertx.ai.validation import _first_foreign_script_char
    assert _first_foreign_script_char("постанова № 1234 Кабміну") is None
    assert _first_foreign_script_char("від假") == "假"
    assert _first_foreign_script_char("атакаم") == "م"


# ------------------------------------------------------------------ C. rendered_at

def test_a_render_records_when_it_was_written(tmp_path: Path) -> None:
    cache = ThreatPostCache(tmp_path / "posts.json")
    before = datetime.now(timezone.utc).replace(microsecond=0)
    post = _gen(MockProvider(), cache).generate(_story("r", 1))
    stamp = datetime.fromisoformat(post.rendered_at.replace("Z", "+00:00"))
    assert before <= stamp <= datetime.now(timezone.utc) and post.rendered_at.endswith("Z")
    again = ThreatPost.from_dict(post.to_dict())
    assert again.rendered_at == post.rendered_at
    assert ThreatPost.from_dict({k: v for k, v in post.to_dict().items() if k != "rendered_at"}).rendered_at == ""


def test_rendered_at_is_not_part_of_what_publishing_hashes() -> None:
    """Social posts are re-sent when an edition's hash changes; a render time
    must never look like new content."""
    assert "rendered_at" not in _PostService._LOCALIZED_FIELDS


# ------------------------------------------------------------------ C. lastmod per edition

def _cached(cache: ThreatPostCache, item: NewsItem, locale: str, **kw: Any) -> None:
    from cyberalertx.ai.rule_based import RuleBasedGenerator
    post = RuleBasedGenerator().generate(item, language=locale)
    title = "Критична вразливість у віджеті" if locale == "ua" else "Critical widget flaw"
    cache.set(item.fingerprint, locale, replace(post, title=title, generated_by="anthropic", **kw))


def test_a_later_ukrainian_render_moves_only_the_ukrainian_lastmod(tmp_path: Path) -> None:
    cache = ThreatPostCache(tmp_path / "c.json")
    it = _story("late-ua", 48)
    ua_at = datetime.now(timezone.utc).replace(microsecond=0) - timedelta(hours=2)
    _cached(cache, it, "en")                                            # older render: no rendered_at
    _cached(cache, it, "ua", rendered_at=ua_at.isoformat().replace("+00:00", "Z"))
    inv = build_inventory([it], post_for=lambda i, loc: locale_post(cache, i, loc), dedupe=lambda p, loc: p)
    (e,) = inv.entries
    assert e.lastmod_for("en") == it.published_at.replace(microsecond=e.lastmod_for("en").microsecond)
    assert e.lastmod_for("ua") == ua_at and e.lastmod == ua_at
    xml = build_xml(inv, base_url="https://cyberalertx.com").decode()
    en_block = xml.split(f"/en/threat/{it.fingerprint}</loc>")[1].split("</url>")[0]
    ua_block = xml.split(f"/ua/threat/{it.fingerprint}</loc>")[1].split("</url>")[0]
    assert ua_at.strftime("%Y-%m-%dT%H:%M:%SZ") in ua_block and ua_at.strftime("%Y-%m-%dT%H") not in en_block
    assert e.to_dict()["lastmod_by_locale"]["ua"] == ua_at.strftime("%Y-%m-%dT%H:%M:%SZ")


def test_lastmod_is_never_in_the_future_and_a_review_still_counts() -> None:
    now = T0
    it = _story("cap", 1)
    it = replace(it, published_at=now - timedelta(days=2))
    future = ThreatPost(title="t", short_summary="s", threat_level="High", why_it_matters="w",
                        affected_users=[], what_to_do=[], rendered_at="2027-01-01T00:00:00Z")
    assert edition_lastmod(it, future, now) == now
    reviewed = replace(future, rendered_at="2026-12-01T10:00:00Z", reviewed_at="2026-12-02T08:00:00+00:00")
    assert edition_lastmod(it, reviewed, now) == datetime(2026, 12, 2, 8, 0, tzinfo=timezone.utc)
    broken = replace(future, rendered_at="not a date")
    assert edition_lastmod(it, broken, now) == it.published_at


def test_the_inventory_digest_changes_when_one_edition_is_rerendered(tmp_path: Path) -> None:
    cache = ThreatPostCache(tmp_path / "c.json")
    it = _story("digest", 30)
    _cached(cache, it, "en")
    _cached(cache, it, "ua")
    def inv() -> Inventory:
        return build_inventory([it], post_for=lambda i, loc: locale_post(cache, i, loc), dedupe=lambda p, loc: p)

    before = inv().digest()
    _cached(cache, it, "ua", rendered_at=(datetime.now(timezone.utc) - timedelta(hours=1)).isoformat())
    assert inv().digest() != before


# ------------------------------------------------------------------ B. the hourly timer

def test_sitemap_units_only_rebuild_the_sitemap_after_generate() -> None:
    svc = (REPO / "server/systemd/cyberalertx-sitemap.service").read_text()
    assert "User=cax" in svc and "Type=oneshot" in svc and "EnvironmentFile=/home/cax/cax/.env" in svc
    assert "ExecStart=/home/cax/cyberalertx/current/venv/bin/python -m cyberalertx.tools.sitemap build" in svc
    execs = [ln for ln in svc.splitlines() if ln.startswith("Exec")]
    assert execs == ["ExecStart=/home/cax/cyberalertx/current/venv/bin/python -m cyberalertx.tools.sitemap build"]
    assert "\n[Install]" not in svc                                     # started by the timer only
    timer = (REPO / "server/systemd/cyberalertx-sitemap.timer").read_text()
    assert "OnCalendar=*-*-* *:20:00" in timer and "Persistent=true" in timer
    assert "Unit=cyberalertx-sitemap.service" in timer


@pytest.mark.skipif(shutil.which("bash") is None, reason="needs bash")
def test_timer_installer_backs_up_installs_and_uninstalls(tmp_path: Path) -> None:
    units, cur, bk = tmp_path / "units", tmp_path / "current", tmp_path / "backups"
    for d in (units, cur / "server" / "systemd", cur / "cyberalertx" / "tools", bk):
        d.mkdir(parents=True)
    names = ("cyberalertx-sitemap.service", "cyberalertx-sitemap.timer")
    for u in names:
        shutil.copy(REPO / "server/systemd" / u, cur / "server/systemd" / u)
    (units / names[1]).write_text("[Timer]\nOnCalendar=hourly\n")       # an older copy to back up
    log = tmp_path / "calls.log"
    sysctl = tmp_path / "systemctl"
    sysctl.write_text(f"#!/bin/bash\necho \"$*\" >> {log}\nexit 0\n")
    sysctl.chmod(0o755)
    env = {"PATH": os.environ.get("PATH", "/usr/bin:/bin"), "ST_TEST": "1", "ST_SYSTEMCTL": str(sysctl),
           "ST_UNIT_DIR": str(units), "ST_CURRENT": str(cur), "ST_BACKUPS": str(bk)}
    script = REPO / "ops/release/sitemap_timer.sh"

    # A release without the timer-aware sitemap tool is refused before any change.
    (cur / "cyberalertx/tools/sitemap.py").write_text('"""The API rebuilds the sitemap by itself."""\n')
    r = subprocess.run(["bash", str(script), "install"], env=env, capture_output=True, text=True, timeout=60)
    assert r.returncode == 1 and "predates the sitemap timer" in r.stdout
    assert not (units / names[0]).exists() and not log.exists()

    shutil.copy(REPO / "cyberalertx/tools/sitemap.py", cur / "cyberalertx/tools/sitemap.py")
    r = subprocess.run(["bash", str(script), "install"], env=env, capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, r.stdout + r.stderr
    assert (units / names[1]).read_text() == (REPO / "server/systemd" / names[1]).read_text()
    (backup,) = list(bk.iterdir())
    assert (backup / names[1]).read_text().startswith("[Timer]\nOnCalendar=hourly")
    changes = [c for c in log.read_text().splitlines() if not c.startswith(("is-", "show "))]
    assert changes == ["daemon-reload", "enable --now cyberalertx-sitemap.timer", "start cyberalertx-sitemap.service"]

    r = subprocess.run(["bash", str(script), "uninstall"], env=env, capture_output=True, text=True, timeout=60)
    assert r.returncode == 0 and not any((units / u).exists() for u in names)


@pytest.mark.skipif(shutil.which("bash") is None, reason="needs bash")
def test_timer_installer_refuses_a_template_that_would_publish(tmp_path: Path) -> None:
    units, cur, bk = tmp_path / "units", tmp_path / "current", tmp_path / "backups"
    for d in (units, cur / "server" / "systemd", cur / "cyberalertx" / "tools", bk):
        d.mkdir(parents=True)
    shutil.copy(REPO / "cyberalertx/tools/sitemap.py", cur / "cyberalertx/tools/sitemap.py")
    shutil.copy(REPO / "server/systemd/cyberalertx-sitemap.timer", cur / "server/systemd")
    svc = (REPO / "server/systemd/cyberalertx-sitemap.service").read_text()
    (cur / "server/systemd/cyberalertx-sitemap.service").write_text(
        svc + "ExecStartPost=/x/python -m cyberalertx.tools.publish run\n")
    sysctl = tmp_path / "systemctl"
    sysctl.write_text("#!/bin/bash\nexit 0\n")
    sysctl.chmod(0o755)
    env = {"PATH": os.environ.get("PATH", "/usr/bin:/bin"), "ST_TEST": "1", "ST_SYSTEMCTL": str(sysctl),
           "ST_UNIT_DIR": str(units), "ST_CURRENT": str(cur), "ST_BACKUPS": str(bk)}
    r = subprocess.run(["bash", str(REPO / "ops/release/sitemap_timer.sh"), "install"],
                       env=env, capture_output=True, text=True, timeout=60)
    assert r.returncode == 1 and "must only rebuild the sitemap" in r.stdout
    assert not list(units.iterdir())
