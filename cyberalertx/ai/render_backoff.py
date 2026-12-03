"""Retry backoff for AI renders that keep failing (the generate command).

`generate --limit 1` renders the newest story that still lacks an edition. A
render rejected by validation (or a provider error) is not cached, so before
this the next hourly run picked the same story again: one Ukrainian brief was
retried 13 hours in a row (e886e3341b3e3f53/ua, 29 Nov 2026) and another 10
(3ad75a77859c274a/ua, 1-2 Dec), about 32 of 157 runs in a week, while older
stories waited two days for their page.

Now a failed (fingerprint, locale) waits before it is tried again, and the hour
goes to the next story:

  after failure 1   6 h        after failure 3   24 h
  after failure 2   12 h       after failure 4   no automatic retry

`generate --ignore-backoff` tries everything again (an editor fixed the cause,
or a prompt changed). A success clears the entry. Entries for stories nobody
has tried for 14 days are dropped, so the file stays small.

The schedule changes neither how often generate runs nor how many stories one
run renders. Stored in `data/ai_render_backoff.json`: fingerprint, locale,
counts, times and a short reason, never provider output.
"""
from __future__ import annotations

import contextlib
import json
import os
import tempfile
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

#: Wait after the n-th consecutive failure (index n-1). After the last one,
#: no automatic retry.
DELAYS: tuple[timedelta, ...] = (timedelta(hours=6), timedelta(hours=12), timedelta(hours=24))
MAX_ATTEMPTS = len(DELAYS) + 1
FORGET_AFTER = timedelta(days=14)
FILE_NAME = "ai_render_backoff.json"


def _iso(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def _parse(raw: object) -> datetime | None:
    try:
        dt = datetime.fromisoformat(str(raw).replace("Z", "+00:00"))
    except ValueError:
        return None
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


@dataclass(frozen=True)
class Waiting:
    failures: int
    retry_at: datetime | None  # None: no automatic retry left
    reason: str


class RenderBackoff:
    def __init__(self, directory: Path) -> None:
        self.path = Path(directory) / FILE_NAME
        self._entries: dict[str, dict[str, Any]] = self._load()

    @staticmethod
    def _key(fingerprint: str, locale: str) -> str:
        return f"{fingerprint}:{locale}"

    def _load(self) -> dict[str, dict[str, Any]]:
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}
        entries = data.get("entries") if isinstance(data, dict) else None
        return {k: v for k, v in (entries or {}).items() if isinstance(v, dict)}

    def waiting(self, fingerprint: str, locale: str, now: datetime) -> Waiting | None:
        """The backoff that keeps this pair from being tried now, or None."""
        e = self._entries.get(self._key(fingerprint, locale))
        if not e:
            return None
        failures = int(e.get("failures") or 0)
        reason = str(e.get("reason") or "")
        if failures >= MAX_ATTEMPTS:
            return Waiting(failures, None, reason)
        last = _parse(e.get("last_failure"))
        if failures < 1 or last is None:
            return None
        retry_at = last + DELAYS[min(failures, len(DELAYS)) - 1]
        return Waiting(failures, retry_at, reason) if now < retry_at else None

    def record_failure(self, fingerprint: str, locale: str, now: datetime, reason: str) -> Waiting:
        key = self._key(fingerprint, locale)
        e = self._entries.get(key) or {"first_failure": _iso(now), "failures": 0}
        e["failures"] = int(e.get("failures") or 0) + 1
        e["last_failure"] = _iso(now)
        e["reason"] = (reason or "not cached")[:200]
        self._entries[key] = e
        w = self.waiting(fingerprint, locale, now)
        return w or Waiting(e["failures"], now, e["reason"])

    def record_success(self, fingerprint: str, locale: str) -> None:
        self._entries.pop(self._key(fingerprint, locale), None)

    def prune(self, now: datetime) -> None:
        for key in [k for k, e in self._entries.items()
                    if (t := _parse(e.get("last_failure"))) is None or now - t > FORGET_AFTER]:
            del self._entries[key]

    def entries(self) -> dict[str, dict[str, Any]]:
        return {k: dict(v) for k, v in self._entries.items()}

    def save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        body = json.dumps({"version": 1, "entries": self._entries}, indent=2, sort_keys=True).encode()
        fd, tmp = tempfile.mkstemp(prefix=f".{self.path.name}.", dir=str(self.path.parent))
        try:
            with os.fdopen(fd, "wb") as fh:
                fh.write(body)
                fh.flush()
                os.fsync(fh.fileno())
            os.replace(tmp, self.path)
        except BaseException:
            with contextlib.suppress(OSError):
                os.unlink(tmp)
            raise


__all__ = ["DELAYS", "FILE_NAME", "MAX_ATTEMPTS", "RenderBackoff", "Waiting"]
