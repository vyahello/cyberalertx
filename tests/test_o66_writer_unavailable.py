"""O66: a temporarily unavailable editorial writer never spends a Threads attempt.

21 Nov 2026: the Claude CLI refused every call for about 3.3 days (the
account's weekly usage limit; the CLI's own record says `usage_limit_reached`).
One Threads story spent all five attempts in 8 hours and failed although it
was inside its 48 h window. Now an infrastructure failure of the writer (the
executable is missing or cannot start, a timeout or kill, a connection
failure, a usage/rate limit, an overload, a 5xx) puts the job in WAITING:
no attempt spent, tried again later, and still expired by the publication
window. Authentication/configuration errors, malformed answers and editorial
gate failures keep spending attempts exactly as before.

Outages are simulated: a fake `claude` executable (a script driven by a mode
file) prints the CLI's real `--output-format json` error envelopes, captured
from CLI 2.1.332 against a local mock API. No network, no real CLI, no real
account.
"""
from __future__ import annotations

import copy
import json
import os
import sys
import threading
from datetime import timedelta
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs

import httpx
import pytest

pytest.importorskip("cryptography")

from cyberalertx.ai.provider import ProviderUnavailable  # noqa: E402
from cyberalertx.ai.providers.claude_cli_provider import ClaudeCliProvider  # noqa: E402
from cyberalertx.publish.jobs import JobStore  # noqa: E402
from cyberalertx.publish.orchestrator import PublishPolicy, plan, run  # noqa: E402
from cyberalertx.threads import editorial as E  # noqa: E402
from cyberalertx.threads.destination import auto_reconcile  # noqa: E402
from tests.test_publication import Bot, dests, settings, view  # noqa: E402
from tests.test_threads import NOW, FakeThreads, both, go, source_for, tdest, tj, world  # noqa: E402
from tests.test_threads_editorial import GOOD, HEAD, TEXT, _story, draft  # noqa: E402

# ---------------------------------------------------------------- the CLI's real error envelopes

_BASE = {"type": "result", "subtype": "success", "is_error": True, "duration_api_ms": 0, "num_turns": 1,
         "terminal_reason": "api_error", "total_cost_usd": 0}
ENVELOPES: dict[str, dict[str, Any]] = {
    # 21 Nov: the session record shows apiError "usage_limit_reached", error "rate_limit".
    "usage_limit": {**_BASE, "api_error_status": 429, "api_error": "usage_limit_reached",
                    "result": "You've hit your weekly limit · resets Nov 24, 10pm (Europe/Kyiv)"},
    "usage_limit_no_status": {**_BASE, "api_error_status": None, "api_error": "usage_limit_reached",
                              "result": "You've hit your weekly limit · resets Nov 24, 10pm (Europe/Kyiv)"},
    "connection": {**_BASE, "api_error_status": None, "api_error": "connection_failed",
                   "result": "API Error: Connection refused — a firewall or proxy may be blocking it (ECONNREFUSED)"},
    "s429": {**_BASE, "api_error_status": 429, "api_error_type": "rate_limit_error",
             "result": "API Error: Request rejected (429) · rate limited"},
    "s529": {**_BASE, "api_error_status": 529, "api_error_type": "overloaded_error",
             "result": "API Error: 529 Overloaded. This is a server-side issue, usually temporary"},
    "s500": {**_BASE, "api_error_status": 500, "api_error_type": "api_error",
             "result": "API Error: 500 Internal server error. This is a server-side issue, usually temporary"},
    # Not infrastructure: configuration / authentication.
    "auth401": {**_BASE, "api_error_status": 401, "api_error_type": "authentication_error",
                "result": "Failed to authenticate. API Error: 401 invalid x-api-key"},
    "nologin": {**_BASE, "api_error_status": None, "result": "Not logged in · Please run /login"},
    "s400": {**_BASE, "api_error_status": 400, "api_error_type": "invalid_request_error",
             "result": "API Error: 400 model: claude-nonexistent"},
}
UNAVAILABLE = {"usage_limit": "usage_limit", "usage_limit_no_status": "usage_limit", "connection": "network",
               "s429": "rate_limit", "s529": "overloaded", "s500": "server_error"}
NOT_UNAVAILABLE = ("auth401", "nologin", "s400", "garbage", "badjson", "exit2")


class FakeCli:
    """A `claude` executable whose behaviour is set by a mode file."""

    def __init__(self, tmp: Path, mode: str = "ok") -> None:
        self.dir = tmp / "bin"
        self.dir.mkdir(parents=True, exist_ok=True)
        self.path, self.modefile, self.log = self.dir / "claude", tmp / "cli.mode", tmp / "cli.calls"
        self.set(mode)
        self.install()

    def install(self) -> None:
        envs = json.dumps(ENVELOPES)
        ok = json.dumps({"type": "result", "subtype": "success", "is_error": False, "result": json.dumps(GOOD)})
        self.path.write_text(f"""#!{sys.executable}
import json, os, signal, sys, time
mode = open({str(self.modefile)!r}).read().strip()
sys.stdin.read()
with open({str(self.log)!r}, "a") as fh:
    fh.write(mode + "\\n")
envs = json.loads({envs!r})
if mode == "ok":
    print({ok!r}); sys.exit(0)
if mode == "sleep":
    time.sleep(30); sys.exit(0)
if mode == "kill":
    os.kill(os.getpid(), signal.SIGKILL)
if mode == "garbage":
    print("segfault-ish noise", file=sys.stderr); sys.exit(1)
if mode == "exit2":
    print("error: unknown option '--exclude-dynamic-system-prompt-sections'", file=sys.stderr); sys.exit(2)
if mode == "badjson":
    print(json.dumps({{"type": "result", "subtype": "success", "is_error": False, "result": "no json here"}})); sys.exit(0)
if mode.startswith("exit0:"):
    print(json.dumps(envs[mode[6:]])); sys.exit(0)
print(json.dumps(envs[mode])); sys.exit(1)
""")
        self.path.chmod(0o755)

    def set(self, mode: str) -> None:
        self.modefile.write_text(mode)

    def calls(self) -> int:
        return len(self.log.read_text().splitlines()) if self.log.exists() else 0

    def provider(self, timeout: int = 20) -> ClaudeCliProvider:
        return ClaudeCliProvider(binary=str(self.path), timeout_seconds=timeout, oauth_env_file=None)


def _ask(p: ClaudeCliProvider) -> dict[str, Any]:
    return p.generate_json("system", "user", schema={"type": "object"})


# ---------------------------------------------------------------- provider classification

def test_a_missing_writer_executable_is_unavailable(tmp_path: Path) -> None:
    with pytest.raises(ProviderUnavailable) as e:
        ClaudeCliProvider(binary=str(tmp_path / "no-such-claude"), oauth_env_file=None)
    assert e.value.kind == "missing" and isinstance(e.value, RuntimeError)   # old `except RuntimeError` still works


@pytest.mark.parametrize("breakage", ["not_executable", "exec_format"])
def test_a_writer_process_that_cannot_start_is_unavailable(tmp_path: Path, breakage: str) -> None:
    cli = FakeCli(tmp_path)
    p = cli.provider()                                       # resolved while it was fine
    if breakage == "not_executable":
        cli.path.chmod(0o644)
    else:
        cli.path.write_bytes(b"\x7fELF\x00garbage")          # ENOEXEC
    if os.geteuid() == 0 and breakage == "not_executable":
        pytest.skip("root ignores the missing execute bit")
    with pytest.raises(ProviderUnavailable) as e:
        _ask(p)
    assert e.value.kind == "spawn" and "could not start" in str(e.value)


@pytest.mark.parametrize("mode,kind", sorted(UNAVAILABLE.items()))
def test_a_temporarily_unavailable_provider_is_recognised(tmp_path: Path, mode: str, kind: str) -> None:
    p = FakeCli(tmp_path, mode).provider()
    with pytest.raises(ProviderUnavailable) as e:
        _ask(p)
    assert e.value.kind == kind and str(e.value).startswith("claude CLI exited 1: ")   # message unchanged


def test_an_error_envelope_with_exit_0_is_classified_the_same(tmp_path: Path) -> None:
    with pytest.raises(ProviderUnavailable) as e:
        _ask(FakeCli(tmp_path, "exit0:s529").provider())
    assert e.value.kind == "overloaded"
    with pytest.raises(RuntimeError) as r:
        _ask(FakeCli(tmp_path / "b", "exit0:nologin").provider())
    assert not isinstance(r.value, ProviderUnavailable)


def test_a_writer_timeout_is_unavailable(tmp_path: Path) -> None:
    with pytest.raises(ProviderUnavailable) as e:
        _ask(FakeCli(tmp_path, "sleep").provider(timeout=1))
    assert e.value.kind == "timeout" and "timed out after 1s" in str(e.value)


def test_a_writer_killed_by_a_signal_is_unavailable(tmp_path: Path) -> None:
    with pytest.raises(ProviderUnavailable) as e:
        _ask(FakeCli(tmp_path, "kill").provider())
    assert e.value.kind == "killed"


@pytest.mark.parametrize("mode", NOT_UNAVAILABLE)
def test_not_every_non_zero_exit_is_unavailability(tmp_path: Path, mode: str) -> None:
    """Authentication, configuration, unknown failures and bad answers stay plain errors."""
    with pytest.raises(RuntimeError) as e:
        _ask(FakeCli(tmp_path, mode).provider())
    assert not isinstance(e.value, ProviderUnavailable)
    assert E.writer_unavailable(e.value) == ""


def test_a_working_writer_answers(tmp_path: Path) -> None:
    assert _ask(FakeCli(tmp_path, "ok").provider())["en"]["hook"] == GOOD["en"]["hook"]


def test_anthropic_sdk_outages_are_recognised_and_auth_is_not() -> None:
    anthropic = pytest.importorskip("anthropic")
    req = httpx.Request("POST", "https://api.anthropic.test/v1/messages")

    def status(code: int) -> Any:
        return anthropic.APIStatusError("x", response=httpx.Response(code, request=req), body=None)
    assert E.writer_unavailable(anthropic.APIConnectionError(request=req)) == "network"
    assert E.writer_unavailable(anthropic.APITimeoutError(request=req)) == "timeout"
    assert E.writer_unavailable(status(529)) == "server_error"
    assert E.writer_unavailable(status(429)) == "rate_limit"
    for code in (400, 401, 403, 404):
        assert E.writer_unavailable(status(code)) == ""
    assert E.writer_unavailable(ValueError("bad draft")) == ""


# ---------------------------------------------------------------- publishing

def _editorial(tmp_path: Path, cli: FakeCli, *items: Any) -> E.Editorial:
    by_fp = {i.fingerprint: i for i in items}
    return E.Editorial(E.DraftStore(tmp_path / "threads_editorial.json"), provider_factory=lambda: cli.provider(1),
                       items=by_fp.get)


def _attempts(store: JobStore) -> dict[str, int]:
    return {j.job_id: j.attempts for j in tj(store)}


def test_the_21_november_outage_delays_the_post_instead_of_failing_it(tmp_path: Path) -> None:
    """Replay of s:d01005d492ca38: two runs at the daily limit, then the writer refuses
    every call for 8 runs two hours apart (old code: failed after 5), then recovers."""
    api, it = FakeThreads(), _story()
    cli = FakeCli(tmp_path, "usage_limit")
    store, src, d = world(tmp_path, api, it, editorial=_editorial(tmp_path, cli, it))
    full = [NOW - timedelta(hours=h) for h in (1, 2, 3)]
    for slot in ("en", "ua"):
        d[f"threads@{slot}"].accounts.update(slot, lambda a: setattr(a, "publications", [t.isoformat() for t in full]))
    go(store, src, d)
    assert cli.calls() == 0 and {j.last_error for j in tj(store)} >= {"threads@en: daily limit of 3 reached"}
    for slot in ("en", "ua"):
        d[f"threads@{slot}"].accounts.update(slot, lambda a: setattr(a, "publications", []))
    for h in range(2, 18, 2):                                    # 8 runs during the outage
        go(store, src, d, now=NOW + timedelta(hours=h))
    jobs = tj(store)
    assert {j.status for j in jobs} == {"retrying"} and set(_attempts(store).values()) == {0}
    assert all(j.last_error.startswith("editorial writer unavailable (usage_limit)") for j in jobs)
    assert all(j.error_category == "" for j in jobs)              # never recorded as a failure
    assert api.created() == [] and cli.calls() == 16              # one writer call per job per run
    cli.set("ok")                                                 # the limit resets
    go(store, src, d, now=NOW + timedelta(hours=18))
    assert {j.status for j in tj(store)} == {"published"} and len(api.posts) == 2
    assert set(_attempts(store).values()) == {1}                  # the only attempt is the one that posted


@pytest.mark.parametrize("mode", ["connection", "s529", "s500", "sleep", "kill", "missing", "spawn"])
def test_every_infrastructure_failure_waits_and_recovers(tmp_path: Path, mode: str) -> None:
    api, it = FakeThreads(), _story()
    cli = FakeCli(tmp_path, "ok" if mode in ("missing", "spawn") else mode)
    if mode == "missing":
        cli.path.unlink()
    if mode == "spawn":
        cli.path.chmod(0o644)
        if os.geteuid() == 0:
            pytest.skip("root ignores the missing execute bit")
    store, src, d = world(tmp_path, api, it, editorial=_editorial(tmp_path, cli, it))
    for h in range(0, 14, 2):                                     # 7 runs > max_attempts
        go(store, src, d, now=NOW + timedelta(hours=h))
    assert {j.status for j in tj(store)} == {"retrying"} and set(_attempts(store).values()) == {0}
    assert all("editorial writer unavailable" in j.last_error for j in tj(store))
    assert api.created() == []
    cli.install()                                                 # back: reinstalled / healthy
    cli.set("ok")
    go(store, src, d, now=NOW + timedelta(hours=14))
    assert {j.status for j in tj(store)} == {"published"} and len(api.posts) == 2
    assert len({p["text"] for p in api.posts}) == 2 and all(p["text"].startswith((GOOD["en"]["hook"], GOOD["ua"]["hook"]))
                                                              for p in api.posts)


def test_a_waiting_job_is_retried_after_the_bounded_delay(tmp_path: Path) -> None:
    api, it = FakeThreads(), _story()
    cli = FakeCli(tmp_path, "s529")
    store, src, d = world(tmp_path, api, it, editorial=_editorial(tmp_path, cli, it))
    go(store, src, d)
    for j in tj(store):
        assert j.next_attempt_at == (NOW + timedelta(seconds=1800)).isoformat()
    go(store, src, d, now=NOW + timedelta(minutes=10))            # not due yet: no writer call
    assert cli.calls() == 2


def test_a_prolonged_outage_still_expires_with_the_publication_window(tmp_path: Path) -> None:
    api, it = FakeThreads(), _story()                             # article published NOW - 2 h
    cli = FakeCli(tmp_path, "usage_limit")
    store, src, d = world(tmp_path, api, it, editorial=_editorial(tmp_path, cli, it))
    for h in range(0, 46, 4):                                     # 12 runs, all inside the 48 h window
        go(store, src, d, now=NOW + timedelta(hours=h))
    assert {j.status for j in tj(store)} == {"retrying"}
    calls = cli.calls()
    rep = go(store, src, d, now=NOW + timedelta(hours=46, minutes=30))   # window ended at NOW + 46 h
    assert {j.status for j in tj(store)} == {"cancelled"}
    assert all(j.last_error == "expired: article older than the publication window" for j in tj(store))
    assert sum("expired" in c["reason"] for c in rep.cancelled) == 2
    cli.set("ok")
    for h in (48, 60):
        go(store, src, d, now=NOW + timedelta(hours=h))
    assert cli.calls() == calls and api.posts == []               # nothing after expiry, no endless retry


@pytest.mark.parametrize("mode", ["auth401", "nologin", "badjson", "exit2"])
def test_authentication_configuration_and_bad_answers_still_spend_attempts(tmp_path: Path, mode: str) -> None:
    api, it = FakeThreads(), _story()
    cli = FakeCli(tmp_path, mode)
    store, src, d = world(tmp_path, api, it, editorial=_editorial(tmp_path, cli, it))
    for h in range(0, 48, 6):
        go(store, src, d, now=NOW + timedelta(hours=h, minutes=1))
    jobs = tj(store)
    assert {j.status for j in jobs} == {"failed"} and set(_attempts(store).values()) == {5}
    assert all(j.last_error.startswith("retries exhausted (5): editorial writer failed:") for j in jobs)
    assert api.created() == []


def test_an_editorial_gate_failure_still_fails_at_once(tmp_path: Path) -> None:
    api, it = FakeThreads(), _story()
    bad = draft(ua__what="Серед них BBC і CNN; код потрапив через Optimizely.").model_dump()

    class Writer:
        def generate_json(self, *a: Any, **k: Any) -> dict[str, Any]:
            return copy.deepcopy(bad)
    ed = E.Editorial(E.DraftStore(tmp_path / "d.json"), provider_factory=Writer, items={it.fingerprint: it}.get)
    store, src, d = world(tmp_path, api, it, editorial=ed)
    go(store, src, d)
    assert {j.status for j in tj(store)} == {"failed"} and all("editorial gate" in j.last_error for j in tj(store))


def test_an_uncertain_send_is_never_resent_during_or_after_an_outage(tmp_path: Path) -> None:
    api, it = FakeThreads(), _story()
    cli = FakeCli(tmp_path, "ok")
    store, src, d = world(tmp_path, api, it, editorial=_editorial(tmp_path, cli, it))
    api.script["publish"] = ["publish_then_timeout", "publish_then_timeout"]
    real = api._handle
    seen = {"n": 0}

    def flaky(req: httpx.Request) -> httpx.Response:            # each verification status call fails
        args = {k: v[0] for k, v in parse_qs(req.url.query.decode()).items()}
        if FakeThreads._key(req.method, req.url.path, args) == "status":
            seen["n"] += 1
            if seen["n"] % 2 == 0:
                raise httpx.ConnectError("refused")
        return real(req)
    api._handle = flaky
    go(store, src, d)
    unknown = [j for j in tj(store) if j.status == "outcome_unknown"]
    assert unknown, "the scenario needs an uncertain send"
    sent = len(api.posts)
    cli.set("usage_limit")                                        # the writer goes down
    for h in (2, 4, 6):
        go(store, src, d, now=NOW + timedelta(hours=h))
    assert len(api.posts) == sent and all(store.get(j.job_id).status == "outcome_unknown" for j in unknown)
    cli.set("ok")
    api._handle = real
    auto_reconcile(store, d, NOW + timedelta(hours=7))
    for h in (8, 10):
        go(store, src, d, now=NOW + timedelta(hours=h))
    by_user: dict[str, int] = {}
    for p in api.posts:
        by_user[p["user"]] = by_user.get(p["user"], 0) + 1
    assert all(n == 1 for n in by_user.values())                  # never a second post on an account


def test_a_resumed_container_needs_no_writer_and_is_never_duplicated(tmp_path: Path) -> None:
    api, it = FakeThreads(), _story()
    api.in_progress_polls = 5                                     # the container is slow
    cli = FakeCli(tmp_path, "ok")
    store, src, d = world(tmp_path, api, it, editorial=_editorial(tmp_path, cli, it))
    go(store, src, d)
    assert api.posts == [] and all(j.external_state.get("container_id") for j in tj(store))
    cli.set("usage_limit")                                        # writer down; the stored draft is enough
    api.in_progress_polls = 0
    go(store, src, d, now=NOW + timedelta(hours=2))
    assert {j.status for j in tj(store)} == {"published"} and len(api.posts) == 2 and len(api.created()) == 2
    assert cli.calls() == 1                                       # one draft, written before the outage


def test_published_failed_and_pending_jobs_keep_their_records(tmp_path: Path) -> None:
    api, a, b = FakeThreads(), _story(1), _story(2)
    b.title = "Optimizely bug let 178 sites serve malware, The Register reports"
    cli = FakeCli(tmp_path, "ok")
    store, src, d = world(tmp_path, api, a, b, editorial=_editorial(tmp_path, cli, a, b))
    go(store, src, d)                                             # one story per account per run
    published = {j.job_id: j.to_dict() for j in tj(store) if j.status == "published"}
    assert len(published) == 2
    legacy = next(j for j in tj(store) if j.status != "published")
    store.update(legacy.job_id, lambda j: (setattr(j, "status", "failed"), setattr(j, "attempts", 5),
                                           setattr(j, "last_error", "retries exhausted (5): editorial writer "
                                                                    "unavailable: RuntimeError: claude CLI exited 1")),
                 NOW)
    failed_before = store.get(legacy.job_id).to_dict()            # a record from before O66
    cli.set("usage_limit")
    for h in (2, 4):
        go(store, src, d, now=NOW + timedelta(hours=h))
    for jid, before in published.items():
        assert store.get(jid).to_dict() == before                 # untouched
    assert store.get(legacy.job_id).to_dict() == failed_before    # not resurrected, not rewritten
    pending = [j for j in tj(store) if j.job_id not in published and j.job_id != legacy.job_id]
    assert pending and all(j.status == "retrying" and j.attempts == 0 for j in pending)


def test_concurrent_planners_and_publishers_through_an_outage_post_once(tmp_path: Path) -> None:
    api, it = FakeThreads(), _story()
    cli = FakeCli(tmp_path, "s529")
    accounts = both(tmp_path, api)
    ed = _editorial(tmp_path, cli, it)
    store, src, d = world(tmp_path, api, it, accounts=accounts, editorial=ed)
    errors: list[BaseException] = []

    def planner(h: int) -> None:
        try:
            plan(src, JobStore(tmp_path / "jobs.json"), now=NOW + timedelta(hours=h), settings=settings(channels={}),
                 destinations=d, view=view(it), policy=PublishPolicy())
        except BaseException as exc:                              # noqa: BLE001
            errors.append(exc)

    def publisher(h: int) -> None:
        try:
            dd = {s: tdest(s, accounts, api, editorial=ed) for s in ("en", "ua")}
            run(src, JobStore(tmp_path / "jobs.json"), {f"threads@{k}": v for k, v in dd.items()},
                now=NOW + timedelta(hours=h), clock=lambda: NOW + timedelta(hours=h), rng=lambda: 0.5)
        except BaseException as exc:                              # noqa: BLE001
            errors.append(exc)

    for h, mode in ((1, "s529"), (3, "s529"), (5, "ok"), (7, "ok")):
        cli.set(mode)
        ts = [threading.Thread(target=f, args=(h,)) for f in (planner, publisher, planner, publisher)]
        for t in ts:
            t.start()
        for t in ts:
            t.join()
    assert errors == []
    assert sorted(j.job_id for j in tj(store)) == sorted({j.job_id for j in tj(store)})
    assert len(tj(store)) == 2 and {j.status for j in tj(store)} == {"published"}
    assert sorted(p["user"] for p in api.posts) == ["111", "222"]


def test_event_deduplication_holds_after_an_outage(tmp_path: Path) -> None:
    """Two planners each planned one report of the same event; both wait out the
    outage; on recovery the claim guard still lets exactly one through per account."""
    api, a, b = FakeThreads(), _story(1), _story(2)
    b.source = "The Hacker News"
    cli = FakeCli(tmp_path, "usage_limit")
    accounts = both(tmp_path, api)
    ed = _editorial(tmp_path, cli, a, b)
    d = {s: tdest(s.split("@")[1], accounts, api, editorial=ed) for s in ("threads@en", "threads@ua")}
    src = source_for(a, b)
    store = JobStore(tmp_path / "jobs.json")
    plan(source_for(a), store, now=NOW, settings=settings(channels={}), destinations=d, view=view(a),
         policy=PublishPolicy())
    other = JobStore(tmp_path / "other.json")
    plan(source_for(b), other, now=NOW, settings=settings(channels={}), destinations=d, view=view(b),
         policy=PublishPolicy())
    store.add_missing(other.all(), NOW)
    assert len(tj(store)) == 4 and all(j.event for j in tj(store))
    pol = PublishPolicy(threads_per_run=5)
    for h in (0, 2, 4):
        run(src, store, d, now=NOW + timedelta(hours=h), clock=lambda h=h: NOW + timedelta(hours=h), policy=pol,
            rng=lambda: 0.5)
    # The claim guard takes one report per event and account; the other stays scheduled.
    assert api.created() == [] and {j.status for j in tj(store)} <= {"retrying", "scheduled"}
    assert set(_attempts(store).values()) == {0}
    cli.set("ok")
    for h in (6, 8):
        run(src, store, d, now=NOW + timedelta(hours=h), clock=lambda h=h: NOW + timedelta(hours=h), policy=pol,
            rng=lambda: 0.5)
    assert sorted(p["user"] for p in api.posts) == ["111", "222"]
    cancelled = [j for j in tj(store) if j.status == "cancelled"]
    assert len(cancelled) == 2 and all("same event as" in j.last_error for j in cancelled)


def _telegram_run(tmp_path: Path, mode: str) -> tuple[list[tuple[str, str, int, str, str]], list[Any], set[str]]:
    api, bot, it = FakeThreads(), Bot(), _story()
    cli = FakeCli(tmp_path, mode)
    accounts = both(tmp_path, api)
    ed = _editorial(tmp_path, cli, it)
    d = {**dests(tmp_path, bot), "threads@en": tdest("en", accounts, api, editorial=ed),
         "threads@ua": tdest("ua", accounts, api, editorial=ed)}
    src = source_for(it)
    store = JobStore(tmp_path / "jobs.json")
    plan(src, store, now=NOW, settings=settings(), destinations=d, view=view(it), policy=PublishPolicy())
    run(src, store, d, now=NOW, clock=lambda: NOW, rng=lambda: 0.5)
    tg = sorted((j.job_id, j.status, j.attempts, j.last_error, j.external_id)
                for j in store.all() if j.destination == "telegram")
    return tg, bot.calls, {j.status for j in tj(store)}


def test_telegram_is_unaffected_by_a_threads_writer_outage(tmp_path: Path) -> None:
    down, down_calls, threads_down = _telegram_run(tmp_path / "down", "usage_limit")
    up, up_calls, threads_up = _telegram_run(tmp_path / "up", "ok")
    assert threads_down == {"retrying"} and threads_up == {"published"}
    assert down == up and down_calls == up_calls                  # same Telegram jobs, same Bot API calls
    assert any(status == "published" and attempts == 1 for _, status, attempts, _, _ in down)


def test_telegram_post_without_its_image_is_left_queued(tmp_path: Path) -> None:
    """A Telegram post whose image is missing is not claimed (O95): no attempt,
    no delay set, nothing sent. (Before O95 it was claimed and retried after the
    20-minute WAITING delay at every run, holding its channel's slot.)"""
    from tests.test_publication import item
    bot, it = Bot(), item(1)
    s = settings(require_illustration=True)
    d = dests(tmp_path, bot, s)
    src = source_for(it)
    for p in src.payloads.values():
        p.pop("media", None)                                      # no illustration yet
    store = JobStore(tmp_path / "jobs.json")
    plan(src, store, now=NOW, settings=s, destinations=d, view=view(it), policy=PublishPolicy())
    run(src, store, d, now=NOW, clock=lambda: NOW, rng=lambda: 0.5)
    tg = [j for j in store.all() if j.destination == "telegram"]
    assert tg and all(j.status == "scheduled" and j.attempts == 0 and not j.next_attempt_at for j in tg)
    assert bot.sent() == []


def test_the_site_generator_still_falls_back_when_the_cli_is_missing(tmp_path: Path) -> None:
    from cyberalertx.ai.config import AISettings
    from cyberalertx.ai.generator import build_default_generator, describe_mode
    cfg = AISettings(enable_llm=True, provider="claude_cli", claude_cli_bin=str(tmp_path / "missing"),
                     cache_enabled=False)
    assert describe_mode(build_default_generator(settings=cfg)) == "mode=rule-based (offline)"   # as before


def test_headline_fixture_is_the_optimizely_story() -> None:
    assert HEAD in _story().title and TEXT == _story().raw_content
