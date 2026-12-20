"""O108: the operator hears about a broken part without opening the admin,
and production CLI calls use a pinned model.

18-20 Dec 2026 Threads posted nothing for two days (O107); the Overview
showed it, but only to someone who opened it. The API now sends the
Overview's red items to the operator's Telegram chat: once when they appear,
again after 24 h if still open, and "resolved" after two clean checks.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from cyberalertx.ai import config as ai_config
from cyberalertx.ops import alerts as A
from cyberalertx.ops.briefing import Pulse, Todo

NOW = datetime(2026, 12, 19, 4, 30, tzinfo=timezone.utc)
BASE = "https://cyberalertx.com"
STUCK = Todo("bad", "Threads posts are stuck: the writer is not answering",
             "Claude, which writes the Threads posts, did not answer 3 times in the last 12 hours.",
             "/admin/publishing?status=retrying", "See waiting posts")
REVIEW = Todo("warn", "20 posts to check", "They are live already.", "/admin/review", "Review")
SOURCES_RED = Pulse("sources", "Sources", "bad", "Stopped", "The last fetch cycle ran 3 h ago.", href="/admin/sources")
WEB_OK = Pulse("website", "Website", "ok", "Up", "Home page answers")


def run(state: dict[str, Any], todos: list[Todo], pulses: list[Pulse] = (), at: datetime = NOW  # type: ignore[assignment]
        ) -> tuple[str, dict[str, Any]]:
    return A.step(state, A.current(list(pulses), todos), at, base_url=BASE)


# ---------------------------------------------------------------- what is sent

def test_only_red_items_are_alerts() -> None:
    got = A.current([SOURCES_RED, WEB_OK], [STUCK, REVIEW])
    assert [a.title for a in got] == [STUCK.title, "Sources: Stopped"]


def test_a_new_red_item_is_sent_once_with_a_link() -> None:
    text, state = run({}, [STUCK])
    assert STUCK.title in text and "did not answer 3 times" in text
    assert f'href="{BASE}/admin/publishing?status=retrying"' in text
    again, state = run(state, [STUCK], at=NOW + timedelta(minutes=15))
    assert again == ""                                                   # no repeat every 15 minutes


def test_a_changing_count_is_the_same_alert() -> None:
    _, state = run({}, [Todo("bad", "3 posts may or may not have gone out", "x", "/admin/publishing", "Resolve")])
    text, _ = run(state, [Todo("bad", "4 posts may or may not have gone out", "x", "/admin/publishing", "Resolve")],
                  at=NOW + timedelta(minutes=15))
    assert text == ""


def test_an_open_item_is_repeated_after_a_day() -> None:
    _, state = run({}, [STUCK])
    quiet, state = run(state, [STUCK], at=NOW + timedelta(hours=23))
    assert quiet == ""
    text, state = run(state, [STUCK], at=NOW + timedelta(hours=24))
    assert "Still open since 19 Dec 06:30" in text                       # Kyiv time
    assert run(state, [STUCK], at=NOW + timedelta(hours=25))[0] == ""


def test_resolved_after_two_clean_checks_not_one() -> None:
    _, state = run({}, [STUCK])
    flicker, state = run(state, [], at=NOW + timedelta(minutes=15))
    assert flicker == "" and STUCK.title in str(state)
    back, state = run(state, [STUCK], at=NOW + timedelta(minutes=30))
    assert back == ""                                                    # still the same open alert
    run1, state = run(state, [], at=NOW + timedelta(hours=10))
    text, state = run(state, [], at=NOW + timedelta(hours=10, minutes=15))
    assert run1 == "" and f"Resolved:</b> {STUCK.title}" in text and "(open 10 h)" in text and state == {}


def test_outside_text_is_escaped() -> None:
    text, _ = run({}, [Todo("bad", "Feed <b>down</b> & out", "<script>x</script>", "/admin/", "Go")])
    assert "<script>" not in text and "&lt;script&gt;" in text and "Feed &lt;b&gt;down&lt;/b&gt; &amp; out" in text


# ---------------------------------------------------------------- sending and state

def test_a_failed_send_is_tried_again_next_check(tmp_path: Path) -> None:
    path, sent = tmp_path / "alerts_state.json", []

    def broken(text: str) -> None:
        raise RuntimeError("network down")
    with pytest.raises(RuntimeError):
        A.check_once(briefing=lambda: ([], [STUCK]), send=broken, state_path=path, base_url=BASE, now=NOW)
    assert not path.exists()
    A.check_once(briefing=lambda: ([], [STUCK]), send=sent.append, state_path=path, base_url=BASE,
                 now=NOW + timedelta(minutes=15))
    assert len(sent) == 1 and path.stat().st_mode & 0o777 == 0o600


def test_state_survives_a_restart(tmp_path: Path) -> None:
    path, sent = tmp_path / "alerts_state.json", []
    path.write_text("{}")                                                # alerts were already on
    for k in range(3):                                                   # three checks, e.g. across a restart
        A.check_once(briefing=lambda: ([], [STUCK]), send=sent.append, state_path=path, base_url=BASE,
                     now=NOW + timedelta(minutes=15 * k))
    assert len(sent) == 1 and not sent[0].startswith("CyberAlertX alerts are on")


def test_the_first_check_says_hello_once(tmp_path: Path) -> None:
    path, sent = tmp_path / "alerts_state.json", []
    for k in range(2):
        A.check_once(briefing=lambda: ([WEB_OK], [REVIEW]), send=sent.append, state_path=path, base_url=BASE,
                     now=NOW + timedelta(minutes=15 * k))
    assert len(sent) == 1 and sent[0].startswith("CyberAlertX alerts are on.")
    other = tmp_path / "other.json"
    A.check_once(briefing=lambda: ([], [STUCK]), send=sent.append, state_path=other, base_url=BASE, now=NOW)
    assert sent[1].startswith("CyberAlertX alerts are on.") and STUCK.title in sent[1]


def test_a_corrupt_state_file_starts_fresh(tmp_path: Path) -> None:
    path = tmp_path / "alerts_state.json"
    path.write_text("{not json")
    assert A.read_state(path) == {}


# ---------------------------------------------------------------- configuration

def test_off_without_a_chat_id(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("CYBERALERTX_ALERT_CHAT_ID", raising=False)
    monkeypatch.setenv("CYBERALERTX_TELEGRAM_BOT_TOKEN", "123:abc")
    assert A.AlertConfig.from_env() is None


def test_off_without_a_bot_token(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("CYBERALERTX_ALERT_CHAT_ID", "42")
    monkeypatch.delenv("CYBERALERTX_TELEGRAM_BOT_TOKEN", raising=False)
    assert A.AlertConfig.from_env() is None


def test_on_with_both(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("CYBERALERTX_ALERT_CHAT_ID", " 42 ")
    monkeypatch.setenv("CYBERALERTX_TELEGRAM_BOT_TOKEN", "123:abc")
    cfg = A.AlertConfig.from_env()
    assert cfg is not None and cfg.chat_id == "42" and cfg.bot_token == "123:abc"


def test_the_api_starts_the_monitor_only_when_configured(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    from cyberalertx.api import app as appmod
    started: list[Any] = []

    class FakeMonitor:
        def __init__(self, cfg: Any, briefing: Any, state_path: Path) -> None:
            started.append((cfg.chat_id, state_path.name, briefing))

        def start(self) -> "FakeMonitor":
            return self

        def stop(self) -> None:
            started.append("stopped")
    monkeypatch.setattr(A, "Monitor", FakeMonitor)
    monkeypatch.delenv("CYBERALERTX_ALERT_CHAT_ID", raising=False)
    with TestClient(appmod.build_app()):
        pass
    assert started == []
    monkeypatch.setenv("CYBERALERTX_ALERT_CHAT_ID", "42")
    monkeypatch.setenv("CYBERALERTX_TELEGRAM_BOT_TOKEN", "123:abc")
    with TestClient(appmod.build_app()):
        pass
    assert started[0][:2] == ("42", "alerts_state.json") and started[-1] == "stopped"


def test_the_token_never_reaches_the_log(monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
                                         caplog: pytest.LogCaptureFixture) -> None:
    cfg = A.AlertConfig(chat_id="42", bot_token="123:secret-token", api_base="https://api.telegram.test", base_url=BASE)
    m = A.Monitor(cfg, lambda: ([], [STUCK]), tmp_path / "s.json", every=timedelta(seconds=0.01))

    def leaky(text: str) -> None:
        raise RuntimeError("POST https://api.telegram.test/bot123:secret-token/sendMessage failed")
    monkeypatch.setattr(m, "_send", leaky)
    monkeypatch.setattr(m._stop, "wait", lambda t: m._stop.is_set() or bool(m._stop.set()))   # one check, then stop
    with caplog.at_level("WARNING"):
        m._loop()
    assert "alerts: check failed" in caplog.text and "secret-token" not in caplog.text


# ---------------------------------------------------------------- the pinned model

@pytest.mark.parametrize("raw, want", [(None, "claude-opus-5-5"), ("", "claude-opus-5-5"),
                                       ("sonnet", "sonnet"), ("INHERIT", None)])
def test_the_model_setting(raw: str | None, want: str | None) -> None:
    assert ai_config.cli_model(raw) == want
