"""The XML sitemap: inventory, builder, validator and last-known-good store.

Flow (`SitemapService.current()`):

    inventory  ->  build XML  ->  validate  ->  atomic replace of the stored copy
                                     |
                                  failure: keep serving the stored copy,
                                           record why (diagnostics file + log)

The stored copy lives in `<data dir>/seo/` (the persistent data directory, not
a release or a runtime cache), so it survives restarts and deploys and is
included in the nightly data backup. A sitemap is only ever replaced by one
that passed every check; there is no code path that serves a partial one.

Inventory rules (what an article URL needs to be listed):
  * the story is in the archive (items.json or Postgres) and survives the same
    per-edition duplicate collapsing the feed uses (one URL per story, not one
    per outlet that covered it), and
  * the locale has a publicly visible AI render: not withheld by review, not
    a rule-based placeholder translation, not a title in the wrong script.
    Exactly the gates `_PostService.render()` applies, evaluated on the
    cache only (building the sitemap never renders or generates anything).
  UA-sourced stories have no English edition, so they are listed once.

Checks before a new sitemap replaces the stored one:
  * the inventory is complete (archive and render cache both readable),
  * the XML parses and is a sitemap `urlset`,
  * the URL count equals the inventory (static pages + one per edition),
  * every URL is unique, on the site, and of a known shape,
  * every hreflang alternate is itself a listed URL,
  * protocol limits (50,000 URLs, 50 MB),
  * no sudden drop: fewer article URLs than (1 - max_drop) x the stored
    sitemap is refused (default max_drop 0.2, env CYBERALERTX_SITEMAP_MAX_DROP;
    an operator accepts an intended drop with `tools.sitemap build --allow-drop`).
"""
from __future__ import annotations

import contextlib
import fcntl
import hashlib
import json
import logging
import os
import re
import tempfile
import threading
import time
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Iterable, Iterator, Sequence
from xml.sax.saxutils import escape

from ..models import NewsItem

logger = logging.getLogger(__name__)

SITEMAP_NS = "http://www.sitemaps.org/schemas/sitemap/0.9"
XHTML_NS = "http://www.w3.org/1999/xhtml"
LOCALES: tuple[str, ...] = ("en", "ua")
HREFLANG = {"en": "en-US", "ua": "uk"}
TOPIC_SLUGS: tuple[str, ...] = ("vulnerabilities", "malware", "breaches", "phishing")
MAX_URLS = 50_000
MAX_BYTES = 50 * 1024 * 1024
DEFAULT_MAX_DROP = 0.2
DEFAULT_REFRESH_S = 3600.0
FAILURE_BACKOFF_S = 300.0

_ARTICLE_PATH = re.compile(r"^/(en|ua)/threat/[0-9a-f]{16}$")
_STATIC_PATH = re.compile(r"^/(en|ua)(/topic/(%s))?$" % "|".join(TOPIC_SLUGS))


class SitemapError(RuntimeError):
    """A sitemap could not be built or failed validation. `reason` is a short
    machine-readable code; the message is safe to log (no secrets)."""

    def __init__(self, reason: str, message: str) -> None:
        super().__init__(message)
        self.reason = reason


# ---------------------------------------------------------------- inventory

@dataclass(frozen=True)
class InventoryEntry:
    """One story. `lastmod` is the story's (the newest of its editions);
    `locale_lastmod` holds each edition's own, when it differs."""
    id: str
    locales: tuple[str, ...]
    published_at: datetime
    lastmod: datetime
    locale_lastmod: tuple[tuple[str, datetime], ...] = ()

    def path(self, locale: str) -> str:
        return f"/{locale}/threat/{self.id}"

    def lastmod_for(self, locale: str) -> datetime:
        return dict(self.locale_lastmod).get(locale, self.lastmod)

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "locales": list(self.locales),
            "paths": {loc: self.path(loc) for loc in self.locales},
            "published_at": _iso(self.published_at),
            "lastmod": _iso(self.lastmod),
            "lastmod_by_locale": {loc: _iso(self.lastmod_for(loc)) for loc in self.locales},
        }


@dataclass
class Inventory:
    entries: list[InventoryEntry]
    complete: bool
    problems: list[str] = field(default_factory=list)
    stories_considered: int = 0

    @property
    def article_urls(self) -> int:
        return sum(len(e.locales) for e in self.entries)

    def per_locale(self) -> dict[str, int]:
        return {loc: sum(1 for e in self.entries if loc in e.locales) for loc in LOCALES}

    def digest(self) -> str:
        h = hashlib.sha256()
        for e in self.entries:
            stamps = ",".join(f"{loc}={_iso(e.lastmod_for(loc))}" for loc in e.locales)
            h.update(f"{e.id}:{stamps}\n".encode())
        return h.hexdigest()[:16]


def _iso(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def render_locales(item: NewsItem) -> tuple[str, ...]:
    """Locales `_PostService.render()` would try for this story."""
    return ("ua",) if item.language == "ua" else ("en", "ua")


def locale_post(cache: Any, item: NewsItem, locale: str) -> Any | None:
    """The cached render readers may see for (story, locale), or None.

    Mirrors the gates in `_PostService.render()` on the cache alone: publicly
    visible, not a rule-based translation, title in the locale's script."""
    from ..ai.review import is_publicly_visible
    from ..ai.validation import _wrong_script_for_language

    if locale not in render_locales(item):
        return None
    post = cache.get(item.fingerprint, locale)
    if post is None or not is_publicly_visible(post):
        return None
    source = "ua" if item.language == "ua" else "en"
    if locale != source and getattr(post, "generated_by", "") == "rule_based":
        return None
    if _wrong_script_for_language(getattr(post, "title", "") or "", locale):
        return None
    return post


def _feed_filter(items: Iterable[NewsItem], locale: str) -> list[NewsItem]:
    """The same source-language rule as `/posts?language=`."""
    if locale == "en":
        return [i for i in items if (i.language or "en") == "en"]
    return [i for i in items if (i.language or "en") in ("en", "ua")]


def _post_time(post: Any, attr: str) -> datetime | None:
    raw = str(getattr(post, attr, "") or "")
    if not raw:
        return None
    try:
        dt = datetime.fromisoformat(raw.replace("Z", "+00:00"))
    except ValueError:
        return None
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def edition_lastmod(item: NewsItem, post: Any, now: datetime) -> datetime:
    """When this edition's page last changed in substance: the latest of the
    story's publication, the edition's AI render (`rendered_at`, so a page
    that appears or is re-rendered later says so) and an editor's decision
    (`reviewed_at`). Never in the future. Posts cached before `rendered_at`
    existed keep the publication time, so nothing changes for them."""
    stamps = [item.published_at] + [d for a in ("rendered_at", "reviewed_at")
                                     if (d := _post_time(post, a)) is not None]
    return min(max(stamps), now)


def build_inventory(
    items: Sequence[NewsItem],
    *,
    post_for: Callable[[NewsItem, str], Any | None],
    dedupe: Callable[[list[NewsItem], str], list[NewsItem]],
    now: datetime | None = None,
) -> Inventory:
    """Every indexable article URL, newest first.

    `post_for(item, locale)` is the visibility gate (`locale_post` bound to the
    render cache); `dedupe(items, locale)` the feed's story collapsing.
    """
    now = now or datetime.now(timezone.utc)
    by_id = {i.fingerprint: i for i in items}
    keep: set[str] = set()
    for locale in LOCALES:
        pool = sorted(_feed_filter(items, locale), key=lambda i: i.published_at, reverse=True)
        keep.update(i.fingerprint for i in dedupe(pool, locale))
    entries: list[InventoryEntry] = []
    for fp in keep:
        item = by_id[fp]
        if item.published_at > now:
            continue                                  # never list a page from the future
        posts = {loc: p for loc in LOCALES if (p := post_for(item, loc)) is not None}
        if not posts:
            continue
        per_locale = {loc: edition_lastmod(item, p, now) for loc, p in posts.items()}
        locales = tuple(loc for loc in LOCALES if loc in posts)
        entries.append(InventoryEntry(id=fp, locales=locales, published_at=item.published_at,
                                      lastmod=max(per_locale.values()),
                                      locale_lastmod=tuple((loc, per_locale[loc]) for loc in locales)))
    entries.sort(key=lambda e: (e.published_at, e.id), reverse=True)
    return Inventory(entries=entries, complete=True, stories_considered=len(items))


# ---------------------------------------------------------------- XML

def _url_block(loc: str, lastmod: datetime, alternates: dict[str, str], *,
               changefreq: str, priority: str) -> str:
    links = "".join(
        f'<xhtml:link rel="alternate" hreflang="{escape(lang)}" href="{escape(href)}"/>'
        for lang, href in alternates.items()
    )
    return (f"<url><loc>{escape(loc)}</loc><lastmod>{_iso(lastmod)}</lastmod>"
            f"<changefreq>{changefreq}</changefreq><priority>{priority}</priority>{links}</url>")


def static_paths() -> list[str]:
    out = [f"/{loc}" for loc in LOCALES]
    out += [f"/{loc}/topic/{slug}" for slug in TOPIC_SLUGS for loc in LOCALES]
    return out


def build_xml(inv: Inventory, *, base_url: str, now: datetime | None = None) -> bytes:
    """The sitemap document for an inventory. Static pages carry the newest
    article's date as lastmod (they change when a story is added); each
    article URL carries its own edition's (`edition_lastmod`)."""
    base = base_url.rstrip("/")
    now = now or datetime.now(timezone.utc)
    newest = max((e.lastmod for e in inv.entries), default=now)
    parts = [
        '<?xml version="1.0" encoding="UTF-8"?>\n',
        f'<urlset xmlns="{SITEMAP_NS}" xmlns:xhtml="{XHTML_NS}">\n',
    ]

    def pair(suffix: str) -> dict[str, str]:
        return {HREFLANG["en"]: f"{base}/en{suffix}", HREFLANG["ua"]: f"{base}/ua{suffix}",
                "x-default": f"{base}/en{suffix}"}

    for loc in LOCALES:
        parts.append(_url_block(f"{base}/{loc}", newest, pair(""), changefreq="hourly", priority="1.0") + "\n")
    for slug in TOPIC_SLUGS:
        for loc in LOCALES:
            parts.append(_url_block(f"{base}/{loc}/topic/{slug}", newest, pair(f"/topic/{slug}"),
                                    changefreq="hourly", priority="0.8") + "\n")
    for e in inv.entries:
        # Alternates only between editions that both exist (and are listed);
        # a single-edition story declares none, matching the page's own head.
        alts = {HREFLANG[loc]: f"{base}{e.path(loc)}" for loc in e.locales} if len(e.locales) > 1 else {}
        for loc in e.locales:
            parts.append(_url_block(f"{base}{e.path(loc)}", e.lastmod_for(loc), alts,
                                    changefreq="weekly", priority="0.7") + "\n")
    parts.append("</urlset>\n")
    return "".join(parts).encode("utf-8")


@dataclass
class Summary:
    url_count: int
    article_urls: int
    static_urls: int
    per_locale: dict[str, int]
    sha256: str
    size: int

    def to_dict(self) -> dict[str, Any]:
        return {"url_count": self.url_count, "article_urls": self.article_urls,
                "static_urls": self.static_urls, "per_locale": self.per_locale,
                "sha256": self.sha256, "bytes": self.size}


def parse_sitemap(xml: bytes, *, base_url: str) -> Summary:
    """Structural validation of a sitemap document. Raises SitemapError."""
    base = base_url.rstrip("/")
    if len(xml) > MAX_BYTES:
        raise SitemapError("too_large", f"{len(xml)} bytes is over the 50 MB protocol limit")
    try:
        root = ET.fromstring(xml)
    except ET.ParseError as exc:
        raise SitemapError("invalid_xml", f"not well-formed XML: {exc}") from exc
    if root.tag != f"{{{SITEMAP_NS}}}urlset":
        raise SitemapError("invalid_xml", f"root element is {root.tag!r}, not a sitemap urlset")
    locs: list[str] = []
    alternates: list[str] = []
    per_locale = {loc: 0 for loc in LOCALES}
    articles = static = 0
    for url in root.findall(f"{{{SITEMAP_NS}}}url"):
        loc_el = url.find(f"{{{SITEMAP_NS}}}loc")
        loc = (loc_el.text or "").strip() if loc_el is not None else ""
        if not loc:
            raise SitemapError("invalid_xml", "a <url> without <loc>")
        if not loc.startswith(base + "/"):
            raise SitemapError("foreign_url", f"URL outside the site: {loc[:120]}")
        path = loc[len(base):]
        if _ARTICLE_PATH.match(path):
            articles += 1
            per_locale[path.split("/")[1]] += 1
        elif _STATIC_PATH.match(path):
            static += 1
        else:
            raise SitemapError("unknown_url", f"unexpected URL shape: {path[:120]}")
        if url.find(f"{{{SITEMAP_NS}}}lastmod") is None:
            raise SitemapError("invalid_xml", f"no <lastmod> for {path}")
        locs.append(loc)
        alternates += [a.get("href", "") for a in url.findall(f"{{{XHTML_NS}}}link")]
    if not locs:
        raise SitemapError("empty", "the sitemap lists no URLs")
    if len(locs) > MAX_URLS:
        raise SitemapError("too_many_urls", f"{len(locs)} URLs is over the 50,000 protocol limit")
    if len(set(locs)) != len(locs):
        dupes = len(locs) - len(set(locs))
        raise SitemapError("duplicate_urls", f"{dupes} duplicate URL(s)")
    listed = set(locs)
    stray = [a for a in alternates if a not in listed]
    if stray:
        raise SitemapError("dangling_alternate", f"{len(stray)} hreflang alternate(s) not listed, e.g. {stray[0][:120]}")
    return Summary(url_count=len(locs), article_urls=articles, static_urls=static,
                   per_locale=per_locale, sha256=hashlib.sha256(xml).hexdigest(), size=len(xml))


def validate(xml: bytes, inv: Inventory, *, base_url: str, previous: dict[str, Any] | None,
             max_drop: float, allow_drop: bool = False) -> Summary:
    """Every check a new sitemap must pass before it may replace the stored one."""
    if not inv.complete:
        raise SitemapError("incomplete_inventory", "; ".join(inv.problems) or "inventory incomplete")
    summary = parse_sitemap(xml, base_url=base_url)
    expected_static = len(static_paths())
    if summary.static_urls != expected_static:
        raise SitemapError("count_mismatch", f"{summary.static_urls} static URLs, expected {expected_static}")
    if summary.article_urls != inv.article_urls:
        raise SitemapError("count_mismatch",
                           f"{summary.article_urls} article URLs in the XML, {inv.article_urls} in the inventory")
    if summary.per_locale != inv.per_locale():
        raise SitemapError("count_mismatch", f"per-edition counts {summary.per_locale} != {inv.per_locale()}")
    if previous and not allow_drop:
        before = int(previous.get("article_urls") or 0)
        floor = before * (1.0 - max_drop)
        if before and summary.article_urls < floor:
            raise SitemapError(
                "inventory_drop",
                f"article URLs fell from {before} to {summary.article_urls} "
                f"(more than {max_drop:.0%}); refusing to replace the stored sitemap. "
                "If the drop is intended, run `python -m cyberalertx.tools.sitemap build --allow-drop`.")
    return summary


# ---------------------------------------------------------------- storage

class SitemapStore:
    """The last-known-good sitemap on disk, replaced atomically.

    sitemap.xml        the document served
    sitemap.json       its summary (counts, sha256, built_at, inventory digest)
    last_attempt.json  the most recent build attempt, successful or not
    sitemap.lock       serializes builders across processes
    """

    def __init__(self, directory: Path) -> None:
        self.dir = Path(directory)
        self.xml_path = self.dir / "sitemap.xml"
        self.meta_path = self.dir / "sitemap.json"
        self.attempt_path = self.dir / "last_attempt.json"
        self.lock_path = self.dir / "sitemap.lock"

    def _ensure(self) -> None:
        self.dir.mkdir(parents=True, exist_ok=True)

    def _atomic_write(self, path: Path, data: bytes) -> None:
        self._ensure()
        fd, tmp = tempfile.mkstemp(prefix=f".{path.name}.", dir=str(self.dir))
        try:
            with os.fdopen(fd, "wb") as fh:
                fh.write(data)
                fh.flush()
                os.fsync(fh.fileno())
            os.chmod(tmp, 0o644)
            os.replace(tmp, path)
        except BaseException:
            with contextlib.suppress(OSError):
                os.unlink(tmp)
            raise
        with contextlib.suppress(OSError):          # make the rename itself durable
            dfd = os.open(str(self.dir), os.O_RDONLY)
            try:
                os.fsync(dfd)
            finally:
                os.close(dfd)

    def load(self, *, base_url: str) -> tuple[bytes, dict[str, Any]] | None:
        """The stored sitemap and its summary, or None when there is no valid one.
        The document is re-validated on load, so a damaged file is never served."""
        try:
            xml = self.xml_path.read_bytes()
        except OSError:
            return None
        try:
            meta = json.loads(self.meta_path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            meta = {}
        if meta.get("sha256") != hashlib.sha256(xml).hexdigest():
            # Interrupted between the two renames, or edited by hand: trust the
            # document only if it still validates, and describe it afresh.
            try:
                summary = parse_sitemap(xml, base_url=base_url)
            except SitemapError as exc:
                logger.error("stored sitemap is invalid (%s); not serving it", exc)
                return None
            meta = {**summary.to_dict(), "built_at": _file_time(self.xml_path), "recovered": True}
        return xml, meta

    def save(self, xml: bytes, meta: dict[str, Any]) -> None:
        self._atomic_write(self.xml_path, xml)
        self._atomic_write(self.meta_path, json.dumps(meta, indent=2, sort_keys=True).encode())

    def record_attempt(self, attempt: dict[str, Any]) -> None:
        try:
            self._atomic_write(self.attempt_path, json.dumps(attempt, indent=2, sort_keys=True).encode())
        except OSError as exc:
            logger.warning("could not record the sitemap attempt (%s)", exc)

    def last_attempt(self) -> dict[str, Any] | None:
        try:
            data = json.loads(self.attempt_path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return None
        return data if isinstance(data, dict) else None

    @contextlib.contextmanager
    def lock(self, *, blocking: bool) -> Iterator[bool]:
        self._ensure()
        with open(self.lock_path, "a") as fh:
            try:
                fcntl.flock(fh, fcntl.LOCK_EX | (0 if blocking else fcntl.LOCK_NB))
            except BlockingIOError:
                yield False
                return
            try:
                yield True
            finally:
                fcntl.flock(fh, fcntl.LOCK_UN)


def _file_time(path: Path) -> str:
    try:
        return _iso(datetime.fromtimestamp(path.stat().st_mtime, tz=timezone.utc))
    except OSError:
        return ""


def public_base_url() -> str:
    """The public site origin (same setting the publishers use for links)."""
    return (os.getenv("CYBERALERTX_PUBLIC_BASE_URL") or "https://cyberalertx.com").strip().rstrip("/")


def max_drop_from_env() -> float:
    raw = os.getenv("CYBERALERTX_SITEMAP_MAX_DROP", "").strip()
    try:
        value = float(raw) if raw else DEFAULT_MAX_DROP
    except ValueError:
        value = DEFAULT_MAX_DROP
    return min(max(value, 0.0), 1.0)


# ---------------------------------------------------------------- service

@dataclass
class Served:
    xml: bytes | None
    meta: dict[str, Any]
    status: str          # fresh | stale | rebuilt | unavailable


class SitemapService:
    """Serve the stored sitemap; rebuild it when it is older than `refresh_s`.

    A stale stored copy is returned at once while a background thread builds
    the next one; only the very first build (nothing stored yet) runs in the
    request. Failures are retried at most every FAILURE_BACKOFF_S.
    """

    def __init__(self, store: SitemapStore, inventory: Callable[[], Inventory], *,
                 base_url: str, refresh_s: float = DEFAULT_REFRESH_S,
                 max_drop: float | None = None,
                 clock: Callable[[], datetime] = lambda: datetime.now(timezone.utc)) -> None:
        self.store = store
        self._inventory = inventory
        self.base_url = base_url.rstrip("/")
        self.refresh_s = refresh_s
        self.max_drop = max_drop_from_env() if max_drop is None else max_drop
        self._clock = clock
        self._thread: threading.Thread | None = None
        self._guard = threading.Lock()
        self._last_failure: float = 0.0

    # -- building

    def build(self, *, allow_drop: bool = False, dry_run: bool = False) -> dict[str, Any]:
        """Build, validate and (unless dry_run) store a new sitemap. Returns the
        new summary. Raises SitemapError; the stored copy is untouched then."""
        started = time.monotonic()
        now = self._clock()
        attempt: dict[str, Any] = {"at": _iso(now), "ok": False}
        try:
            with self.store.lock(blocking=True):
                current = self.store.load(base_url=self.base_url)
                previous = current[1] if current else None
                try:
                    inv = self._inventory()
                except SitemapError:
                    raise
                except Exception as exc:  # noqa: BLE001 - archive / cache failure
                    raise SitemapError("inventory_failed", f"{type(exc).__name__}: {str(exc)[:200]}") from exc
                xml = build_xml(inv, base_url=self.base_url, now=now)
                summary = validate(xml, inv, base_url=self.base_url, previous=previous,
                                   max_drop=self.max_drop, allow_drop=allow_drop)
                meta = {**summary.to_dict(), "built_at": _iso(now), "inventory_digest": inv.digest(),
                        "stories_considered": inv.stories_considered,
                        "build_seconds": round(time.monotonic() - started, 2)}
                if not dry_run:
                    self.store.save(xml, meta)
                attempt.update(ok=True, summary=meta, dry_run=dry_run)
                return meta
        except SitemapError as exc:
            attempt.update(reason=exc.reason, error=str(exc)[:500],
                           build_seconds=round(time.monotonic() - started, 2))
            logger.error("sitemap build refused (%s): %s — keeping the stored sitemap", exc.reason, exc)
            raise
        finally:
            if not dry_run:
                self.store.record_attempt(attempt)

    def _background(self) -> None:
        try:
            self.build()
        except SitemapError:
            self._last_failure = time.monotonic()
        except Exception:  # noqa: BLE001 - never kill the server thread silently
            self._last_failure = time.monotonic()
            logger.exception("sitemap background build crashed")

    def _start_background(self) -> None:
        with self._guard:
            if self._thread is not None and self._thread.is_alive():
                return
            if self._last_failure and time.monotonic() - self._last_failure < FAILURE_BACKOFF_S:
                return
            self._thread = threading.Thread(target=self._background, name="sitemap-build", daemon=True)
            self._thread.start()

    # -- serving

    def _age_s(self, meta: dict[str, Any]) -> float:
        try:
            built = datetime.fromisoformat(str(meta.get("built_at", "")).replace("Z", "+00:00"))
        except ValueError:
            return float("inf")
        return (self._clock() - built).total_seconds()

    def current(self) -> Served:
        stored = self.store.load(base_url=self.base_url)
        if stored is not None:
            xml, meta = stored
            if self._age_s(meta) < self.refresh_s:
                return Served(xml, meta, "fresh")
            self._start_background()
            return Served(xml, meta, "stale")
        # Nothing stored yet: build in the request, once per backoff window.
        if self._last_failure and time.monotonic() - self._last_failure < FAILURE_BACKOFF_S:
            return Served(None, {"reason": "backoff"}, "unavailable")
        try:
            with self._guard:
                meta = self.build()
        except SitemapError as exc:
            self._last_failure = time.monotonic()
            return Served(None, {"reason": exc.reason}, "unavailable")
        stored = self.store.load(base_url=self.base_url)
        if stored is None:
            return Served(None, {"reason": "not_stored"}, "unavailable")
        return Served(stored[0], meta, "rebuilt")

    def status(self) -> dict[str, Any]:
        stored = self.store.load(base_url=self.base_url)
        return {
            "stored": stored[1] if stored else None,
            "age_seconds": round(self._age_s(stored[1])) if stored else None,
            "last_attempt": self.store.last_attempt(),
            "refresh_seconds": self.refresh_s,
            "max_drop": self.max_drop,
        }


__all__ = [
    "Inventory", "InventoryEntry", "SitemapError", "SitemapService", "SitemapStore", "Served",
    "build_inventory", "build_xml", "edition_lastmod", "locale_post", "parse_sitemap", "public_base_url", "render_locales",
    "static_paths", "validate",
]
