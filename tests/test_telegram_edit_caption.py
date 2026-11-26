"""`tools.publish edit-caption JOB`: correct a published Telegram photo post in place.

Motivated by the GeoServer posts (26 Nov 2026): two captions linked CVE ids to
NVD pages that did not exist and had to be corrected by a hand-run Bot API
call. The command re-renders the caption from the current edition (cached, no
AI), keeps the "Read the full analysis" button, edits with editMessageCaption,
and records the edit in the job history. Dry run by default. All Telegram
traffic here is a mocked transport.
"""
from __future__ import annotations

import json
from datetime import timedelta
from pathlib import Path
from typing import Any

import httpx
import pytest

from cyberalertx.publish import edit as E
from cyberalertx.publish.jobs import JobStore
from cyberalertx.publish.telegram import TelegramPublisher
from cyberalertx.tools import publish as T
from tests.test_publication import BASE, NOW, Bot, _with_illustration, go, item, settings, setup

LATER = NOW + timedelta(hours=1)


def published(tmp_path: Path) -> tuple[JobStore, Any, dict[str, Any], Bot, Any]:
    """One story sent to both channels as photo posts, through the engine."""
    it = item(1)
    bot = Bot()
    store, src, d, _ = setup(tmp_path, it, bot=bot, s=settings(require_illustration=True))
    _with_illustration(src, it)
    go(store, src, d)
    return store, src, d, bot, it


def job_id(loc: str) -> str:
    return f"s:0001:{loc}:telegram:initial"


def correct(src: Any, it: Any, loc: str, text: str) -> None:
    src.payloads[(it.fingerprint, loc)]["translations"][loc]["plain_summary"] = text


def plan_for(store: JobStore, src: Any, d: dict[str, Any], it: Any, loc: str, tmp_path: Path) -> E.EditPlan:
    job = store.get(job_id(loc))
    payload = src.payload(it, loc)
    return E.plan_edit(job, ledger=E.ledger_records(tmp_path / "ledger.jsonl", it.fingerprint, loc),
                       configured_chat=f"@fake_{loc}",
                       prepare=(lambda: d["telegram"].prepare(job, payload)) if payload else None)


def client(bot: Bot) -> TelegramPublisher:
    return bot.factory()()


def edits(bot: Bot) -> list[dict[str, Any]]:
    return bot.sent("editMessageCaption")


# ---------------------------------------------------------------- what a send records

def test_a_photo_post_records_the_caption_and_buttons_it_was_sent_with(tmp_path: Path) -> None:
    store, _, _, bot, _ = published(tmp_path)
    for loc in ("en", "ua"):
        j = store.get(job_id(loc))
        sent = next(b for b in bot.sent("sendPhoto") if b["chat_id"] == f"@fake_{loc}")
        assert j is not None and j.external_state["caption"] == sent["caption"]
        assert j.external_state["buttons"] == sent["reply_markup"]


# ---------------------------------------------------------------- dry run

def test_dry_run_changes_nothing_and_calls_no_api(tmp_path: Path, capsys: pytest.CaptureFixture[str],
                                                  monkeypatch: pytest.MonkeyPatch) -> None:
    store, src, d, bot, it = published(tmp_path)
    correct(src, it, "en", "Attackers exploit Widget servers; patch now.")
    monkeypatch.setattr(T, "_source", lambda: src)
    monkeypatch.setattr(T, "_destinations", lambda s: d)
    monkeypatch.setattr(T, "build_telegram_settings", lambda: settings(require_illustration=True))
    before_jobs, before_ledger, calls = (tmp_path / "jobs.json").read_bytes(), (tmp_path / "ledger.jsonl").read_bytes(), len(bot.calls)
    rc = T.main(["--jobs", str(tmp_path / "jobs.json"), "edit-caption", job_id("en"),
                 "--ledger", str(tmp_path / "ledger.jsonl")])
    out = capsys.readouterr().out
    msg = store.get(job_id("en")).external_id                                # type: ignore[union-attr]
    assert rc == 0 and "eligible   yes" in out and f"@fake_en message {msg}" in out
    assert "--- live caption (recorded)" in out and "--- proposed caption" in out
    assert "+Attackers exploit Widget servers; patch now." in out          # the difference
    assert f"{BASE}/en/threat/{it.fingerprint}" in out                    # the button and its URL
    assert (tmp_path / "jobs.json").read_bytes() == before_jobs
    assert (tmp_path / "ledger.jsonl").read_bytes() == before_ledger
    assert len(bot.calls) == calls                                         # no Bot API call at all


# ---------------------------------------------------------------- apply

@pytest.mark.parametrize("loc", ["en", "ua"])
def test_an_edit_keeps_the_button_and_links_and_is_recorded(tmp_path: Path, loc: str) -> None:
    store, src, d, bot, it = published(tmp_path)
    old = store.get(job_id(loc))
    jobs_before = {j.job_id for j in store.all()}
    assert old is not None
    text = {"en": "Attackers exploit Widget servers; patch now.", "ua": "Зловмисники атакують сервери Widget; оновіть."}
    correct(src, it, loc, text[loc])
    plan = plan_for(store, src, d, it, loc, tmp_path)
    assert plan.eligible and not plan.unchanged and plan.chat == f"@fake_{loc}" and plan.message_id == int(old.external_id)
    outcome, _ = E.apply_edit(plan, store, client(bot), LATER, "summary corrected")
    assert outcome == "edited"
    sent = edits(bot)[-1]
    assert sent["chat_id"] == f"@fake_{loc}" and sent["message_id"] == int(old.external_id)
    assert sent["parse_mode"] == "HTML" and text[loc] in sent["caption"]
    assert sent["reply_markup"] == old.external_state["buttons"]          # the button is kept, same URL
    assert E.links(sent["caption"]) == E.links(old.external_state["caption"])   # every link preserved
    new = store.get(job_id(loc))
    assert new is not None
    h = new.history[-1]
    assert h["event"] == "edited" and h["message_id"] == int(old.external_id) and h["locale"] == loc
    assert h["reason"] == "summary corrected" and h["at"].startswith(LATER.isoformat()[:16])
    assert new.external_state["caption"] == sent["caption"]                # what is live now
    # original publication metadata is untouched
    for f in ("status", "external_id", "published_url", "media_url", "completed_at", "created_at", "attempts"):
        assert getattr(new, f) == getattr(old, f), f
    assert {j.job_id for j in store.all()} == jobs_before and len(bot.sent("sendPhoto")) == 2   # no new job or post


def test_the_ledger_is_read_never_written(tmp_path: Path) -> None:
    store, src, d, bot, it = published(tmp_path)
    before = (tmp_path / "ledger.jsonl").read_bytes()
    jobs_before = {j.job_id for j in store.all()}
    correct(src, it, "en", "Corrected summary.")
    E.apply_edit(plan_for(store, src, d, it, "en", tmp_path), store, client(bot), LATER, "fix")
    assert (tmp_path / "ledger.jsonl").read_bytes() == before                # message identity unchanged
    assert {j.job_id for j in store.all()} == jobs_before                     # never a new job


def test_repeating_the_command_is_idempotent(tmp_path: Path) -> None:
    store, src, d, bot, it = published(tmp_path)
    correct(src, it, "en", "Corrected summary.")
    E.apply_edit(plan_for(store, src, d, it, "en", tmp_path), store, client(bot), LATER, "fix")
    n_hist, n_calls = len(store.get(job_id("en")).history), len(edits(bot))   # type: ignore[union-attr]
    again = plan_for(store, src, d, it, "en", tmp_path)
    assert again.unchanged
    assert E.apply_edit(again, store, client(bot), LATER, "fix")[0] == "unchanged"
    assert len(edits(bot)) == n_calls and len(store.get(job_id("en")).history) == n_hist   # type: ignore[union-attr]


def test_telegram_already_showing_the_caption_is_recorded_not_an_error(tmp_path: Path) -> None:
    store, src, d, _, it = published(tmp_path)
    bot = Bot({"editMessageCaption": [httpx.Response(400, json={
        "ok": False, "description": "Bad Request: message is not modified: specified new message content and "
                                    "reply markup are exactly the same as a current content and reply markup"})]})
    correct(src, it, "en", "Corrected summary.")
    outcome, _ = E.apply_edit(plan_for(store, src, d, it, "en", tmp_path), store, client(bot), LATER, "fix")
    j = store.get(job_id("en"))
    assert outcome == "unchanged" and j is not None and j.history[-1]["result"] == "not modified"
    assert "Corrected summary." in j.external_state["caption"]


def test_a_rejected_edit_changes_nothing_but_the_history(tmp_path: Path) -> None:
    store, src, d, _, it = published(tmp_path)
    bot = Bot({"editMessageCaption": [httpx.Response(400, json={"ok": False,
                                                                "description": "Bad Request: message to edit not found"})]})
    before = store.get(job_id("en"))
    correct(src, it, "en", "Corrected summary.")
    outcome, detail = E.apply_edit(plan_for(store, src, d, it, "en", tmp_path), store, client(bot), LATER, "fix")
    after = store.get(job_id("en"))
    assert outcome == "rejected" and "message to edit not found" in detail
    assert before is not None and after is not None
    assert after.external_state == before.external_state and after.content_hash == before.content_hash
    assert after.history[-1]["event"] == "edit_failed" and after.history[-1]["category"] == "invalid_content"


def test_an_uncertain_answer_is_recorded_and_a_rerun_is_safe(tmp_path: Path) -> None:
    store, src, d, _, it = published(tmp_path)
    bot = Bot({"editMessageCaption": [httpx.Response(500, json={"ok": False, "description": "Internal Server Error"})]})
    before = store.get(job_id("en"))
    correct(src, it, "en", "Corrected summary.")
    outcome, detail = E.apply_edit(plan_for(store, src, d, it, "en", tmp_path), store, client(bot), LATER, "fix")
    j = store.get(job_id("en"))
    assert outcome == "unknown" and "re-running is safe" in detail
    assert j is not None and before is not None and j.history[-1]["event"] == "edit_unknown"
    assert j.external_state == before.external_state                         # not assumed applied
    again = plan_for(store, src, d, it, "en", tmp_path)
    assert again.eligible and any("uncertain" in w for w in again.warnings)
    assert E.apply_edit(again, store, client(bot), LATER, "fix")[0] == "edited"   # the mock now accepts


# ---------------------------------------------------------------- refusals

def _refusals(store: JobStore, src: Any, d: dict[str, Any], it: Any, loc: str, tmp_path: Path) -> list[str]:
    return plan_for(store, src, d, it, loc, tmp_path).refusals


def test_missing_message_id_is_refused(tmp_path: Path) -> None:
    store, src, d, _, it = published(tmp_path)
    store.update(job_id("en"), lambda j: setattr(j, "external_id", ""), LATER)
    assert any("no Telegram message id" in r for r in _refusals(store, src, d, it, "en", tmp_path))


def test_wrong_destination_is_refused(tmp_path: Path) -> None:
    store, *_ = published(tmp_path)
    p = E.plan_edit(store.get("s:0001:en:website:initial"), ledger=[], configured_chat="@fake_en", prepare=None)
    assert p.refusals == ["wrong destination: website (this command edits Telegram posts only)"]


@pytest.mark.parametrize("status,phrase", [("outcome_unknown", "uncertain"), ("retrying", "not published"),
                                           ("cancelled", "not published")])
def test_a_job_that_is_not_published_is_refused(tmp_path: Path, status: str, phrase: str) -> None:
    store, src, d, _, it = published(tmp_path)
    store.update(job_id("en"), lambda j: setattr(j, "status", status), LATER)
    assert any(phrase in r for r in _refusals(store, src, d, it, "en", tmp_path))


def test_a_message_not_in_this_integrations_ledger_is_refused(tmp_path: Path) -> None:
    store, src, d, _, it = published(tmp_path)
    store.update(job_id("en"), lambda j: setattr(j, "external_id", "999999"), LATER)
    assert any("not owned" in r for r in _refusals(store, src, d, it, "en", tmp_path))


def test_an_ambiguous_target_is_refused(tmp_path: Path) -> None:
    store, src, d, _, it = published(tmp_path)
    msg = int(store.get(job_id("en")).external_id)                            # type: ignore[union-attr]
    with (tmp_path / "ledger.jsonl").open("a") as fh:
        fh.write(json.dumps({"fingerprint": it.fingerprint, "locale": "en", "channel": "@other", "message_id": msg}) + "\n")
    assert any("ambiguous target" in r for r in _refusals(store, src, d, it, "en", tmp_path))


def test_a_channel_that_changed_since_the_post_is_refused(tmp_path: Path) -> None:
    store, src, d, _, it = published(tmp_path)
    job = store.get(job_id("en"))
    p = E.plan_edit(job, ledger=E.ledger_records(tmp_path / "ledger.jsonl", it.fingerprint, "en"),
                    configured_chat="@new_channel", prepare=None)
    assert any("now publishes en to @new_channel" in r for r in p.refusals)


def test_a_text_post_is_refused(tmp_path: Path) -> None:
    store, src, d, _, it = published(tmp_path)
    store.update(job_id("en"), lambda j: setattr(j, "media_url", ""), LATER)
    assert any("sent as a text message" in r for r in _refusals(store, src, d, it, "en", tmp_path))


def test_a_withheld_edition_is_refused(tmp_path: Path) -> None:
    store, src, d, _, it = published(tmp_path)
    src.review[(it.fingerprint, "en")] = "held"
    assert any("edition is not available" in r for r in _refusals(store, src, d, it, "en", tmp_path))


def test_a_caption_over_telegrams_limit_is_refused(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    store, src, d, _, it = published(tmp_path)
    monkeypatch.setattr(E, "visible_length", lambda caption: 1025)
    assert any("Telegram's limits" in r for r in _refusals(store, src, d, it, "en", tmp_path))


def test_apply_refuses_an_ineligible_plan_without_any_call(tmp_path: Path) -> None:
    store, *_ , bot, _ = published(tmp_path)
    p = E.plan_edit(store.get("s:0001:en:website:initial"), ledger=[], configured_chat="", prepare=None)
    with pytest.raises(ValueError):
        E.apply_edit(p, store, client(bot), LATER, "x")
    assert not edits(bot)


# ---------------------------------------------------------------- posts sent before captions were recorded

LIVE_PAGE = """<div class="tgme_widget_message_wrap"><div class="tgme_widget_message" data-post="fake_en/500">
<div class="tgme_widget_message_text js-message_text" dir="auto"><i class="emoji" style="background-image:url('//telegram.org/img/emoji/40/F09FA7A9.png')"><b>🧩</b></i> <b>Old title</b><br/><br/>See
<a href="https://nvd.nist.gov/vuln/detail/CVE-2026-120705" target="_blank">CVE-2026-120705</a>.<br/><a href="?q=%23vulnerability">#vulnerability</a></div>
<div class="tgme_widget_message_inline_keyboard"><a class="tgme_widget_message_inline_button url_button"
href="https://cyberalertx.com/en/threat/abc" target="_blank"><div class="tgme_widget_message_inline_button_text">📖 Read the full analysis</div></a></div>
</div></div><div class="tgme_widget_message_wrap"><div class="tgme_widget_message" data-post="fake_en/501">x</div></div>"""


def test_the_live_caption_can_be_read_from_the_public_channel_page() -> None:
    live = E.live_post("@fake_en", 500, lambda url: LIVE_PAGE)
    assert live is not None
    text, buttons = live
    assert E.links(text) == ["https://nvd.nist.gov/vuln/detail/CVE-2026-120705"] and "<b>Old title</b>" in text
    assert text.startswith("🧩 <b>Old title</b>") and text.endswith("\n#vulnerability")   # page decoration removed
    assert E.button_urls(buttons) == ["📖 Read the full analysis -> https://cyberalertx.com/en/threat/abc"]
    assert E.live_post("-100123", 500, lambda url: LIVE_PAGE) is None          # a private chat id: not public
    assert E.live_post("@fake_en", 777, lambda url: LIVE_PAGE) is None
    # the first page's window misses the post: the `before=` page has it
    urls: list[str] = []
    assert E.live_post("@fake_en", 500, lambda url: urls.append(url) or ("" if len(urls) == 1 else LIVE_PAGE))
    assert urls[1] == "https://t.me/s/fake_en?before=501"
    tries: list[str] = []                                                      # a contact page twice, then the post
    assert E.live_post("@fake_en", 500, lambda url: tries.append(url) or (LIVE_PAGE if len(tries) == 3 else "<title>Contact"))
    assert E.live_post("@fake_en", 500, lambda url: "<title>Contact") is None


def test_a_link_removed_by_the_edit_shows_in_the_diff() -> None:
    old = 'See <a href="https://nvd.nist.gov/vuln/detail/CVE-2026-120705">CVE-2026-120705</a>.'
    diff = E.caption_diff(old, "See CVE-2026-120705.")
    assert "- link https://nvd.nist.gov/vuln/detail/CVE-2026-120705" in diff
