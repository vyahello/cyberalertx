"""Aggregate counts of "follow us" clicks through the site's /go redirect.

What is stored, and nothing else:

    hour bucket (Europe/Kyiv local time) x platform x edition x placement
    x optional story id  ->  {requests, likely_human, crawler, prefetch, unverified}

No IP address, no user agent, no cookie, no referrer, no identifier of any kind
is stored or logged. The request headers that classify a click (method, user
agent, Sec-Fetch-*, prefetch purpose) are read once, reduced to one of the
classes below, and dropped.

Classes (every GET counts in `requests`; HEAD is not recorded at all):
    crawler       a known bot or link-preview fetcher, or no user agent
    prefetch      a speculative fetch the browser made before any click
    likely_human  a top-level navigation the user started (Sec-Fetch-User: ?1,
                  or Sec-Fetch-Mode: navigate + Sec-Fetch-Dest: document)
    unverified    none of the above (older browsers send no Sec-Fetch-*)

`likely_human` is an estimate, not a verified count: it filters the obvious
non-human traffic, it does not prove a person clicked.

Retention: RETENTION_DAYS (400) of hourly buckets; older buckets are deleted
on the next write. Storage: `<data dir>/metrics/follow_clicks.json`.
"""
from __future__ import annotations

import contextlib
import fcntl
import json
import os
import re
import tempfile
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Iterator, Mapping
from zoneinfo import ZoneInfo

KYIV = ZoneInfo("Europe/Kyiv")
PLATFORMS = frozenset({"telegram", "threads"})
EDITIONS = frozenset({"en", "ua"})
PLACEMENTS = frozenset({"header", "menu", "footer", "homepage", "article", "profile"})
CLASSES = ("likely_human", "unverified", "crawler", "prefetch")
RETENTION_DAYS = 400
_STORY = re.compile(r"^[0-9a-f]{16}$")

# Link-preview fetchers and crawlers. Matched case-insensitively as substrings
# of the user agent; nothing about the agent is kept. In-app browsers (Telegram,
# Instagram, LinkedIn, Threads) are people and are deliberately not listed:
# their preview fetchers identify as bots ("TelegramBot", "LinkedInBot", …).
_BOT_MARKERS = (
    "bot", "crawl", "spider", "slurp", "preview", "fetch", "scan", "monitor", "headless",
    "facebookexternalhit", "facebookcatalog", "meta-externalagent", "embedly", "whatsapp/",
    "skypeuripreview", "slack-imgproxy", "vkshare", "bitlybot",
    "curl", "wget", "python", "httpx", "aiohttp", "go-http-client", "okhttp", "java/",
    "libwww", "axios", "postman", "lighthouse",
)


class InvalidClick(ValueError):
    """A click record with a field outside the allowlist."""


@dataclass(frozen=True)
class Click:
    platform: str
    edition: str
    placement: str
    story: str = ""

    @classmethod
    def parse(cls, data: Mapping[str, Any]) -> "Click":
        platform = str(data.get("platform", ""))
        edition = str(data.get("edition", ""))
        placement = str(data.get("placement", ""))
        story = str(data.get("story") or "")
        if platform not in PLATFORMS:
            raise InvalidClick("platform")
        if edition not in EDITIONS:
            raise InvalidClick("edition")
        if placement not in PLACEMENTS:
            raise InvalidClick("placement")
        if story and not _STORY.match(story):
            raise InvalidClick("story")
        return cls(platform, edition, placement, story)

    def key(self) -> str:
        return "|".join((self.platform, self.edition, self.placement, self.story))


def classify(method: str, headers: Mapping[str, str]) -> str | None:
    """'likely_human' | 'unverified' | 'crawler' | 'prefetch', or None for a
    request that is not a click at all (HEAD, OPTIONS, …)."""
    if method.upper() != "GET":
        return None
    h = {k.lower(): str(v) for k, v in headers.items()}
    ua = h.get("user-agent", "").lower()
    if not ua or any(m in ua for m in _BOT_MARKERS):
        return "crawler"
    purpose = " ".join(h.get(k, "") for k in ("purpose", "sec-purpose", "x-purpose", "x-moz")).lower()
    if "prefetch" in purpose or "prerender" in purpose or h.get("next-router-prefetch"):
        return "prefetch"
    if h.get("sec-fetch-user") == "?1":
        return "likely_human"
    if h.get("sec-fetch-mode") == "navigate" and h.get("sec-fetch-dest") == "document":
        return "likely_human"
    return "unverified"


def bucket(now: datetime) -> str:
    """Kyiv local hour, e.g. '2026-12-02T18'."""
    return now.astimezone(KYIV).strftime("%Y-%m-%dT%H")


class FollowStore:
    def __init__(self, directory: Path) -> None:
        self.dir = Path(directory)
        self.path = self.dir / "follow_clicks.json"
        self.lock_path = self.dir / "follow_clicks.lock"

    @contextlib.contextmanager
    def _locked(self) -> Iterator[None]:
        self.dir.mkdir(parents=True, exist_ok=True)
        with open(self.lock_path, "a") as fh:
            fcntl.flock(fh, fcntl.LOCK_EX)
            try:
                yield
            finally:
                fcntl.flock(fh, fcntl.LOCK_UN)

    def _read(self) -> dict[str, Any]:
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
        except FileNotFoundError:
            return {"version": 1, "retention_days": RETENTION_DAYS, "buckets": {}}
        if not isinstance(data, dict) or not isinstance(data.get("buckets"), dict):
            raise ValueError("follow_clicks.json is not a click aggregate")
        return data

    def _write(self, data: dict[str, Any]) -> None:
        fd, tmp = tempfile.mkstemp(prefix=".follow_clicks.", dir=str(self.dir))
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as fh:
                json.dump(data, fh, sort_keys=True, separators=(",", ":"))
            os.replace(tmp, self.path)
        except BaseException:
            with contextlib.suppress(OSError):
                os.unlink(tmp)
            raise

    def record(self, click: Click, cls: str, now: datetime) -> None:
        if cls not in CLASSES:
            raise InvalidClick("class")
        cutoff = bucket(now - timedelta(days=RETENTION_DAYS))
        with self._locked():
            data = self._read()
            buckets: dict[str, dict[str, dict[str, int]]] = data["buckets"]
            for old in [b for b in buckets if b < cutoff]:
                del buckets[old]
            row = buckets.setdefault(bucket(now), {}).setdefault(click.key(), {})
            row["requests"] = row.get("requests", 0) + 1
            row[cls] = row.get(cls, 0) + 1
            data["retention_days"] = RETENTION_DAYS
            self._write(data)

    def summary(self, *, since: datetime | None = None) -> dict[str, Any]:
        """Totals per platform/edition/placement (and per day), for reports."""
        try:
            data = self._read()
        except (OSError, ValueError):
            return {"available": False}
        start = bucket(since) if since else ""
        totals: dict[str, dict[str, int]] = {}
        days: dict[str, dict[str, int]] = {}
        for b, rows in sorted(data["buckets"].items()):
            if b < start:
                continue
            for key, counts in rows.items():
                platform, edition, placement, _story = (key.split("|") + ["", "", "", ""])[:4]
                for group, k in ((totals, f"{platform}|{edition}|{placement}"), (days, f"{b[:10]}|{platform}|{edition}")):
                    agg = group.setdefault(k, {})
                    for name, n in counts.items():
                        agg[name] = agg.get(name, 0) + int(n)
        return {"available": True, "totals": totals, "days": days, "retention_days": RETENTION_DAYS}


def now_utc() -> datetime:
    return datetime.now(timezone.utc)


__all__ = ["CLASSES", "Click", "EDITIONS", "FollowStore", "InvalidClick", "PLACEMENTS", "PLATFORMS",
           "RETENTION_DAYS", "bucket", "classify", "now_utc"]
