"""tools.media_fetches: which /media requests came from Telegram around a job's attempts (read-only)."""
from __future__ import annotations

import gzip
import json
from datetime import datetime, timezone
from pathlib import Path

import pytest

from cyberalertx.publish.jobs import JobStore, PublicationJob
from cyberalertx.tools import media_fetches as M


def rec(t: str, u: str, ua: str, ip: str, st: str = "200") -> str:
    return json.dumps({"t": t, "u": u, "ua": ua, "ip": ip, "st": st, "bs": "100", "rt": "0.3", "ray": "x-AMS"})


@pytest.mark.parametrize("ua,ip,who", [
    ("TelegramBot (like TwitterBot)", "149.154.161.233", "telegram"),
    ("Mozilla/5.0", "91.108.6.12", "telegram"),                  # Telegram address range, other agent
    ("cyberalertx-telegram-preflight/1.0", "2a01:4f8::1", "preflight"),
    ("facebookexternalhit/1.1", "2a03:2880::1", "meta"),
    ("curl/8.5.0", "203.0.113.5", "other"),
])
def test_requesters_are_classified(ua: str, ip: str, who: str) -> None:
    assert M.who({"ua": ua, "ip": ip}) == who


def test_a_failed_attempt_with_no_telegram_request_is_visible(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    log = tmp_path / "access.jsonl"
    log.write_text("\n".join([
        rec("2026-11-25T06:17:45+02:00", "/media/484e4359836c412c/telegram.png", "facebookexternalhit/1.1", "2a03:2880::1"),
        rec("2026-11-26T12:16:36+02:00", "/media/7b7d726c75f4fe91/telegram.png", "TelegramBot (like TwitterBot)",
            "149.154.161.233"),
    ]) + "\n")
    with gzip.open(tmp_path / "access.jsonl.2.gz", "wt") as fh:      # rotated files are read too
        fh.write(rec("2026-11-25T06:16:30+02:00", "/media/aaaa/preview.png", "curl/8.5.0", "203.0.113.5") + "\n")
    store = JobStore(tmp_path / "jobs.json")
    j = PublicationJob(job_id="s:x:en:telegram:initial", story_key="s:x", fingerprint="f", locale="en",
                       destination="telegram")
    j.history = [{"at": "2026-11-25T04:17:07+00:00", "event": "retrying"},
                 {"at": "2026-11-26T10:16:36+00:00", "event": "published"}]
    store.add_missing([j], datetime.now(timezone.utc))
    assert M.main(["--job", j.job_id, "--log", str(log), "--jobs", str(tmp_path / "jobs.json"), "--window", "120"]) == 0
    out = capsys.readouterr().out
    assert "retrying: 2 /media request(s) within 120s, 0 from Telegram" in out
    assert "published: 1 /media request(s) within 120s, 1 from Telegram" in out
    assert M.main(["--asset", "484e4359836c412c", "--log", str(log)]) == 0
    assert "1 request(s)" in capsys.readouterr().out
