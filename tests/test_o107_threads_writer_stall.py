"""O107: Threads went silent for two days (18-20 Dec 2026).

Two causes, both pinned here:

1. Production CLI calls passed no `--effort`, so `claude -p` used the
   operator's own ~/.claude/settings.json. When that became "xhigh" for Opus
   (10 Dec 22:07), the Threads writer's median went from ~30 s to ~90 s against
   its 120 s timeout: 31 of 63 calls timed out (0 of 61 before), and the
   article generator lost up to 16 renders a day. Production now pins the
   level (CYBERALERTX_CLAUDE_CLI_EFFORT, default "high"). Replaying the stuck
   prompt at "high" answered in 35 s.
2. Threads takes one job per account per run, and a writer timeout spends no
   attempt (O66), so the highest-priority job was due again at every run. A
   Breaking story (s:fd2354bfc29997, CISA adds 10 KEVs) timed out 15 runs in
   a row and held both accounts until its 48 h window closed. The selector
   now puts the job with fewer writer timeouts first, so a story the writer
   keeps failing on takes turns with the others.

The admin Overview now says so in its to-do list instead of only showing
Threads as quiet.
"""
from __future__ import annotations

import dataclasses
import json
from datetime import datetime, timedelta, timezone
from typing import Any

import pytest

from cyberalertx.ai import config as ai_config
from cyberalertx.ai.providers.claude_cli_provider import ClaudeCliProvider
from cyberalertx.ops import briefing as br
from cyberalertx.publish.jobs import WRITER_WAIT, PublicationJob, writer_waits
from cyberalertx.publish.orchestrator import PublishPolicy, _selector

NOW = datetime(2026, 12, 19, 4, 16, tzinfo=timezone.utc)       # the 06:16 Kyiv run on 19 Dec
TIMEOUT = f"{WRITER_WAIT} (timeout): ProviderUnavailable: claude CLI timed out after 120s"


# ---------------------------------------------------------------- 1. the effort level is pinned

@pytest.mark.parametrize("raw, want", [(None, "high"), ("", "high"), ("HIGH", "high"), ("xhigh", "xhigh"),
                                       ("medium", "medium"), ("bogus", "high"), ("inherit", None)])
def test_the_effort_setting(raw: str | None, want: str | None) -> None:
    assert ai_config.cli_effort(raw) == want


def _capture(monkeypatch: pytest.MonkeyPatch) -> dict[str, Any]:
    cap: dict[str, Any] = {}

    class Proc:
        returncode, stderr = 0, ""
        stdout = json.dumps({"type": "result", "subtype": "success", "is_error": False,
                             "result": json.dumps({"ok": True}), "usage": {}, "total_cost_usd": 0})

    def fake_run(cmd: list[str], **kwargs: Any) -> Proc:
        cap["cmd"] = cmd
        return Proc()
    monkeypatch.setattr("cyberalertx.ai.providers.claude_cli_provider.subprocess.run", fake_run)
    return cap


def test_the_cli_is_called_with_the_pinned_effort(monkeypatch: pytest.MonkeyPatch) -> None:
    cap = _capture(monkeypatch)
    ClaudeCliProvider(binary="sh", effort="high", oauth_env_file=None).generate_json("s", "u", schema={"type": "object"})
    cmd = cap["cmd"]
    assert cmd[cmd.index("--effort") + 1] == "high"


def test_inherit_passes_no_effort_flag(monkeypatch: pytest.MonkeyPatch) -> None:
    cap = _capture(monkeypatch)
    ClaudeCliProvider(binary="sh", effort=None, oauth_env_file=None).generate_json("s", "u", schema={"type": "object"})
    assert "--effort" not in cap["cmd"]


def test_both_production_writers_pass_the_setting(monkeypatch: pytest.MonkeyPatch) -> None:
    from cyberalertx.ai.generator import build_default_generator
    from cyberalertx.threads.editorial import default_provider
    cfg = dataclasses.replace(ai_config.AI_SETTINGS, provider="claude_cli", claude_cli_bin="sh",
                              claude_cli_effort="medium", claude_cli_env_file="")
    monkeypatch.setattr(ai_config, "AI_SETTINGS", cfg)
    threads, _ = default_provider()
    assert threads._effort == "medium"                                   # type: ignore[attr-defined]
    articles = build_default_generator(cfg, use_llm=True)._provider
    assert articles is not None and articles._effort == "medium"         # type: ignore[attr-defined]


# ---------------------------------------------------------------- 2. one story cannot hold the queue

class Dest:
    def enabled(self, locale: str) -> bool:
        return True


def tjob(story: str, prio: int, published_h_ago: float, *, timeouts: int = 0, other_waits: int = 0,
         dest: str = "threads@en") -> PublicationJob:
    loc = dest.split("@")[-1] if "@" in dest else "en"
    j = PublicationJob(job_id=f"s:{story}:{loc}:{dest}:initial", story_key=f"s:{story}", fingerprint=story,
                       locale=loc, destination=dest, priority=prio, status="retrying",
                       article_published_at=(NOW - timedelta(hours=published_h_ago)).isoformat())
    for k in range(timeouts):
        at = NOW - timedelta(hours=2 * (timeouts - k))
        j.note(at, "claimed", attempt=1)
        j.note(at + timedelta(minutes=2), "waiting", reason=TIMEOUT)
    for k in range(other_waits):
        j.note(NOW - timedelta(hours=1 + k), "waiting", reason="threads@en: daily limit of 3 reached")
    return j


def pick(*jobs: PublicationJob, dest: str = "threads@en") -> str:
    sel = _selector({dest: Dest()}, PublishPolicy(), None, now=NOW)
    out = sel(list(jobs))
    assert len(out) == 1
    return out[0].story_key


def test_writer_waits_reads_only_writer_timeouts_from_history() -> None:
    j = tjob("a", 100, 18, timeouts=3, other_waits=2)
    assert len(writer_waits(j)) == 3 and all(t.tzinfo is not None for t in writer_waits(j))


def test_unreadable_or_naive_history_times_are_safe() -> None:
    j = tjob("a", 100, 18)
    j.history += [{"at": "2026-12-19T03:00:00", "event": "waiting", "reason": TIMEOUT},
                  {"at": "not a time", "event": "waiting", "reason": TIMEOUT}]
    assert writer_waits(j) == [datetime(2026, 12, 19, 3, 0, tzinfo=timezone.utc)]


def test_without_timeouts_the_order_is_unchanged() -> None:
    assert pick(tjob("breaking", 100, 18), tjob("ordinary", 10, 2)) == "s:breaking"


def test_a_story_the_writer_timed_out_on_lets_the_next_one_go() -> None:
    """19 Dec 06:16 Kyiv: the Breaking KEV story had timed out twice; the
    ordinary story planned at 04:16 UTC was never tried until 20 Dec."""
    assert pick(tjob("fd2354bfc29997", 100, 18, timeouts=2), tjob("c82e271e5980ca", 10, 8)) == "s:c82e271e5980ca"


def test_jobs_take_turns_once_both_have_timed_out() -> None:
    assert pick(tjob("breaking", 100, 18, timeouts=1), tjob("ordinary", 10, 8, timeouts=1)) == "s:breaking"
    assert pick(tjob("breaking", 100, 18, timeouts=2), tjob("ordinary", 10, 8, timeouts=1)) == "s:ordinary"


def test_other_waits_do_not_move_a_job_back() -> None:
    assert pick(tjob("breaking", 100, 18, other_waits=3), tjob("ordinary", 10, 2)) == "s:breaking"


def test_telegram_order_ignores_writer_history() -> None:
    a = tjob("breaking", 100, 18, timeouts=3, dest="telegram")
    b = tjob("ordinary", 10, 2, dest="telegram")
    sel = _selector({"telegram": Dest()}, PublishPolicy(), 1, now=NOW)
    assert [j.story_key for j in sel([a, b])] == ["s:breaking"]


# ---------------------------------------------------------------- 3. the Overview says why

def todo_titles(jobs: list[PublicationJob], *, enabled: bool = True) -> list[tuple[str, str]]:
    rows = br.todos(now=NOW, jobs=jobs, pending=[], review_mode="flag", ingest_stopped=False, last_cycle=NOW,
                    sources_failing=[], newest_article=NOW, website=("healthy", ""), threads_accounts={},
                    threads_enabled=enabled, down_votes=[], title_for=lambda fp, loc: "", failed_logins_24h=0,
                    failed_addresses=0)
    return [(t.tone, t.title) for t in rows]


def published(hours_ago: float) -> PublicationJob:
    at = NOW - timedelta(hours=hours_ago)
    return PublicationJob(job_id="s:p:ua:threads@ua:initial", story_key="s:p", fingerprint="p", locale="ua",
                          destination="threads@ua", status="published", completed_at=at.isoformat())


STUCK = "Threads posts are stuck: the writer is not answering"


def test_repeated_writer_timeouts_are_a_todo() -> None:
    stuck = [tjob("fd2354bfc29997", 100, 18, timeouts=3)]
    assert todo_titles(stuck + [published(34)]) == [("bad", STUCK)]       # nothing posted for a day
    assert todo_titles(stuck + [published(3)]) == [("warn", STUCK)]       # still posting, but slower


def test_a_single_timeout_or_threads_off_is_not_a_todo() -> None:
    assert todo_titles([tjob("a", 100, 18, timeouts=2)]) == []
    assert todo_titles([tjob("a", 100, 18, timeouts=5)], enabled=False) == []


def test_old_timeouts_age_out() -> None:
    j = tjob("a", 100, 18)
    for k in range(4):
        j.note(NOW - timedelta(hours=13 + k), "waiting", reason=TIMEOUT)
    assert todo_titles([j]) == []


def test_the_todo_explains_itself() -> None:
    rows = br.todos(now=NOW, jobs=[tjob("a", 100, 18, timeouts=4), published(40)], pending=[], review_mode="flag",
                    ingest_stopped=False, last_cycle=NOW, sources_failing=[], newest_article=NOW,
                    website=("healthy", ""), threads_accounts={}, threads_enabled=True, down_votes=[],
                    title_for=lambda fp, loc: "", failed_logins_24h=0, failed_addresses=0)
    t = rows[0]
    assert "did not answer 4 times in the last 12 hours" in t.detail and "Last Threads post: 40 h ago" in t.detail
    assert t.href == "/admin/publishing?status=retrying"
