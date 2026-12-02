"""The article archive: every story we ever stored, not only the newest 200.

`items.json` keeps the newest `CYBERALERTX_MAX_ITEMS` (200, about two weeks)
because the pipeline re-reads it every cycle. Postgres `news_items` is written
in the same transaction path (dual-write) and is never pruned, so it is the
archive. Before this module the API read only `items.json`: an article older
than two weeks answered "not found" although its AI render was still cached
and Telegram posts and search results still linked to it.

Reads only. Nothing here writes to Postgres or to `items.json`.

`items.json` wins for a story present in both (it is the authoritative,
newest copy); Postgres supplies the rest. When Postgres is not configured
(local development, tests) the archive is simply the JSON store. When it is
configured but unreachable, callers get `ArchiveUnavailable`, never a
silently shorter list: a short list would read as "these articles are gone".

The JSON-only API override (`CYBERALERTX_STORAGE_BACKEND=json` with a
Postgres URL still set, OPERATIONS.md §9) means "the API must not touch
Postgres": archive reads then raise `ArchiveUnavailable` without connecting.
An archived article answers 503 (retry) rather than a false 404, and the
sitemap keeps its last good copy until the override is reverted.
"""
from __future__ import annotations

import logging
import os
import threading
import time
from typing import Any, Callable, Iterable

from ..models import NewsItem

logger = logging.getLogger(__name__)

_FINGERPRINT_LEN = 16
_ALL_TTL_S = 600.0


class ArchiveUnavailable(RuntimeError):
    """The archive is configured but could not be read (diagnostic text only;
    never includes the connection URL)."""


def _pg_configured() -> bool:
    return bool(os.getenv("CYBERALERTX_PG_URL", "").strip())


def _json_only_override() -> bool:
    return os.getenv("CYBERALERTX_STORAGE_BACKEND", "json").strip().lower() == "json"


def _pg_all() -> list[NewsItem]:
    from ..storage.pg.news_store import PgNewsStore

    return PgNewsStore().all()


def _pg_get(fingerprint: str) -> NewsItem | None:
    from sqlalchemy import select

    from ..storage.pg.engine import get_engine
    from ..storage.pg.news_store import _live_columns
    from ..storage.pg.schema import news_items
    from ..storage.pg.serializers import row_to_news_item

    with get_engine().connect() as conn:
        live = _live_columns(conn)
        cols = [c for c in news_items.c if c.name in live]
        row = conn.execute(select(*cols).where(news_items.c.fingerprint == fingerprint)).first()
    return row_to_news_item(dict(row._mapping)) if row is not None else None


def _describe(exc: BaseException) -> str:
    """Exception class and a short, URL-free message for logs and diagnostics."""
    text = str(exc).splitlines()[0] if str(exc) else ""
    for marker in ("postgresql://", "postgres://", "postgresql+psycopg://"):
        if marker in text:
            text = text.split(marker, 1)[0] + "<database url>"
    return f"{type(exc).__name__}: {text[:160]}"


class ArchiveSource:
    """Union of the live JSON store and the Postgres archive.

    `live` returns the current `items.json` items (the API's mtime-cached
    store). `pg_all` / `pg_get` are injectable for tests; `None` with no
    `CYBERALERTX_PG_URL` means "no archive configured".
    """

    def __init__(
        self,
        live: Callable[[], Iterable[NewsItem]],
        *,
        pg_all: Callable[[], list[NewsItem]] | None = None,
        pg_get: Callable[[str], NewsItem | None] | None = None,
        enabled: bool | None = None,
        blocked: bool | None = None,
        ttl_s: float = _ALL_TTL_S,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._live = live
        self._enabled = _pg_configured() if enabled is None else enabled
        # The override is read from the environment only when the archive
        # itself is (production); an explicit `enabled` (tests) means unblocked.
        if blocked is None:
            blocked = enabled is None and self._enabled and _json_only_override()
        self._blocked = blocked
        self._pg_all = pg_all or _pg_all
        self._pg_get = pg_get or _pg_get
        self._ttl = ttl_s
        self._clock = clock
        self._lock = threading.Lock()
        self._cached: list[NewsItem] | None = None
        self._cached_at = 0.0

    @property
    def enabled(self) -> bool:
        return self._enabled

    def _archived(self) -> list[NewsItem]:
        if self._blocked:
            raise ArchiveUnavailable("archive reads are off (JSON-only API override)")
        with self._lock:
            now = self._clock()
            if self._cached is not None and now - self._cached_at < self._ttl:
                return self._cached
        try:
            rows = list(self._pg_all())
        except Exception as exc:  # noqa: BLE001 - any driver/network failure
            raise ArchiveUnavailable(_describe(exc)) from exc
        with self._lock:
            self._cached, self._cached_at = rows, self._clock()
        return rows

    def all(self) -> list[NewsItem]:
        """Every stored story, JSON copy first. Raises ArchiveUnavailable."""
        live = list(self._live())
        if not self._enabled:
            return live
        seen = {i.fingerprint for i in live}
        out = list(live)
        for item in self._archived():
            fp = item.fingerprint
            if fp not in seen:
                seen.add(fp)
                out.append(item)
        return out

    def get(self, fingerprint: str) -> NewsItem | None:
        """One story by id: JSON first, then the archive. None when it does not
        exist anywhere. Raises ArchiveUnavailable when the archive cannot be
        asked (so the caller answers 503, not a false 404)."""
        for item in self._live():
            if item.fingerprint == fingerprint:
                return item
        if not self._enabled or len(fingerprint) != _FINGERPRINT_LEN:
            return None
        if self._blocked:
            raise ArchiveUnavailable("archive reads are off (JSON-only API override)")
        with self._lock:
            cached = self._cached if self._cached is not None and \
                self._clock() - self._cached_at < self._ttl else None
        if cached is not None:
            return next((i for i in cached if i.fingerprint == fingerprint), None)
        try:
            return self._pg_get(fingerprint)
        except Exception as exc:  # noqa: BLE001
            raise ArchiveUnavailable(_describe(exc)) from exc

    def is_live(self, fingerprint: str) -> bool:
        return any(i.fingerprint == fingerprint for i in self._live())

    def stats(self) -> dict[str, Any]:
        return {"archive_enabled": self._enabled, "archive_blocked": self._blocked,
                "archive_cached": None if self._cached is None else len(self._cached)}


__all__ = ["ArchiveSource", "ArchiveUnavailable"]
