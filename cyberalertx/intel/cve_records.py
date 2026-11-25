"""Which CVE identifiers have a public record, and where a reader can open it.

25 Nov 2026: an article about two GeoServer flaws (The Hacker News) named
CVE-2026-120705 and CVE-2026-129243. The IDs were real as reported (assigned,
with advisories pending) but had no published record yet, so the NVD pages we
linked said "CVE ID Not Found". The site and Telegram linked every CVE-shaped
string to NVD without checking.

Now a CVE is linked only when we have checked that its record exists:

* ``nvd``      NVD has it                        -> nvd.nist.gov/vuln/detail/ID
* ``cve_org``  published at CVE.org, not in NVD  -> www.cve.org/CVERecord?id=ID
* ``missing``  neither has a record (reserved, not yet published, or a typo
               in the source)                    -> plain text, checked again later
* ``rejected`` the record was rejected           -> plain text, never again
* unchecked                                      -> plain text until checked

The ingest cycle checks the IDs its articles name (`refresh`); the API, the
website and Telegram only read the result (`load_records`, `link_for`).
Links fail closed: an ID we have not verified is shown, never linked.
"""
from __future__ import annotations

import contextlib
import fcntl
import json
import logging
import os
import re
import tempfile
import time
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Callable, Iterable, Iterator, Mapping, Sequence

logger = logging.getLogger(__name__)

CVE_RECORDS = "cve_records.json"
CVE_RE = re.compile(r"\bCVE-(\d{4})-(\d{4,7})\b", re.IGNORECASE)

NVD_API = "https://services.nvd.nist.gov/rest/json/cves/2.0"
CVE_ORG_API = "https://cveawg.mitre.org/api/cve/"

#: Statuses that are never checked again.
FINAL = frozenset({"nvd", "rejected"})
#: An ID nobody has published is checked again for this long after we first saw it.
RECHECK_FOR = timedelta(days=30)
#: Re-check spacing for `missing` / `cve_org`: 1 h, 2 h, 4 h ... at most a day.
_BACKOFF_MAX = timedelta(hours=24)


def normalize(cve: str) -> str:
    return (cve or "").strip().upper()


def cve_ids(text: str) -> list[str]:
    """CVE IDs in `text`, upper-cased, in order, without duplicates."""
    out: list[str] = []
    for m in CVE_RE.finditer(text or ""):
        cid = normalize(m.group(0))
        if cid not in out:
            out.append(cid)
    return out


def nvd_url(cve: str) -> str:
    return f"https://nvd.nist.gov/vuln/detail/{normalize(cve)}"


def cve_org_url(cve: str) -> str:
    return f"https://www.cve.org/CVERecord?id={normalize(cve)}"


def link_for(cve: str, records: Mapping[str, Mapping[str, Any]]) -> str:
    """The record page for `cve`, or "" when we have not verified one exists."""
    status = (records.get(normalize(cve)) or {}).get("status", "")
    if status == "nvd":
        return nvd_url(cve)
    if status == "cve_org":
        return cve_org_url(cve)
    return ""


def links_for(ids: Iterable[str], source_text: str, records: Mapping[str, Mapping[str, Any]]) -> dict[str, str]:
    """{ID: record URL} for the IDs a post may link.

    Two conditions, both required: the ID is named in the source article
    (never a link for an identifier the writer added), and its record exists."""
    allowed = set(cve_ids(source_text))
    out: dict[str, str] = {}
    for cid in ids:
        cid = normalize(cid)
        if cid in allowed and cid not in out:
            url = link_for(cid, records)
            if url:
                out[cid] = url
    return out


def payload_cve_ids(translations: Mapping[str, Mapping[str, Any]]) -> list[str]:
    """Every CVE ID a rendered post shows, in any locale, text or reference."""
    return cve_ids(json.dumps(translations, ensure_ascii=False))


# ---------------------------------------------------------------- the record file

def _now() -> datetime:
    return datetime.now(timezone.utc)


def _iso(t: datetime) -> str:
    return t.astimezone(timezone.utc).isoformat(timespec="seconds")


def _parse(s: str) -> datetime | None:
    try:
        return datetime.fromisoformat(s) if s else None
    except ValueError:
        return None


_READ_CACHE: dict[str, tuple[tuple[int, int, int], dict[str, dict[str, Any]]]] = {}


def load_records(path: Path) -> dict[str, dict[str, Any]]:
    """{ID: record}. A missing or unreadable file means "nothing verified"
    (every CVE shown as plain text), never an error. Cached by file identity:
    every write is an atomic replace, so a new inode means new content."""
    try:
        st = path.stat()
    except OSError:
        return {}
    mtime = (st.st_ino, st.st_size, st.st_mtime_ns)
    hit = _READ_CACHE.get(str(path))
    if hit and hit[0] == mtime:
        return hit[1]
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
        records = raw.get("records", {}) if isinstance(raw, dict) else {}
        records = {normalize(k): v for k, v in records.items() if isinstance(v, dict) and CVE_RE.fullmatch(k)}
    except (OSError, ValueError) as exc:
        logger.warning("cve records unreadable (%s): no CVE is linked until it is fixed", exc)
        records = {}
    _READ_CACHE[str(path)] = (mtime, records)
    return records


@contextlib.contextmanager
def _locked(path: Path) -> Iterator[None]:
    with open(path.with_suffix(".lock"), "a") as fh:
        fcntl.flock(fh, fcntl.LOCK_EX)
        try:
            yield
        finally:
            fcntl.flock(fh, fcntl.LOCK_UN)


def _write(path: Path, records: Mapping[str, Any]) -> None:
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump({"version": 1, "records": dict(sorted(records.items()))}, fh, ensure_ascii=False, indent=1)
        os.chmod(tmp, 0o644)
        os.replace(tmp, path)
    except BaseException:
        with contextlib.suppress(OSError):
            os.unlink(tmp)
        raise


def _due(rec: Mapping[str, Any] | None, now: datetime) -> bool:
    if not rec:
        return True
    if rec.get("status") in FINAL:
        return False
    nxt = _parse(str(rec.get("next_check") or ""))
    return nxt is not None and nxt <= now


# ---------------------------------------------------------------- checking

class LookupError_(RuntimeError):
    """A registry could not answer (network, rate limit, server error): try later."""


@dataclass
class Fetch:
    """Minimal HTTP GET returning (status, json-or-None). Injected in tests."""
    get: Callable[[str, Mapping[str, str]], tuple[int, Any]]


def http_fetch(timeout: float = 10.0) -> Fetch:
    import httpx

    client = httpx.Client(timeout=timeout, headers={"User-Agent": "cyberalertx-cve-check/1.0"},
                          follow_redirects=True)

    def get(url: str, headers: Mapping[str, str]) -> tuple[int, Any]:
        try:
            r = client.get(url, headers=dict(headers))
        except httpx.HTTPError as exc:
            raise LookupError_(f"{type(exc).__name__}") from exc
        try:
            body = r.json()
        except ValueError:
            body = None
        return r.status_code, body

    return Fetch(get)


def check_one(cve: str, fetch: Fetch, *, nvd_key: str = "") -> tuple[str, str]:
    """(status, detail) for one ID. NVD first (the page we link), then CVE.org
    to tell "published, NVD not caught up" from "no record at all"."""
    cid = normalize(cve)
    code, body = fetch.get(f"{NVD_API}?cveId={cid}", {"apiKey": nvd_key} if nvd_key else {})
    if code != 200 or not isinstance(body, dict):
        raise LookupError_(f"NVD answered {code}")
    if int(body.get("totalResults") or 0) > 0:
        vuln = ((body.get("vulnerabilities") or [{}])[0] or {}).get("cve") or {}
        nvd_status = str(vuln.get("vulnStatus") or "")
        return ("rejected" if nvd_status.lower() == "rejected" else "nvd"), f"NVD: {nvd_status or 'listed'}"
    code, body = fetch.get(CVE_ORG_API + cid, {})
    if code == 404:
        return "missing", "no record at NVD or CVE.org"
    if code != 200 or not isinstance(body, dict):
        raise LookupError_(f"CVE.org answered {code}")
    state = str((body.get("cveMetadata") or {}).get("state") or "").upper()
    if state == "PUBLISHED":
        return "cve_org", "published at CVE.org; not in NVD yet"
    if state == "REJECTED":
        return "rejected", "rejected at CVE.org"
    return "missing", f"CVE.org state {state or 'unknown'}"


@dataclass
class RefreshReport:
    checked: dict[str, str] = field(default_factory=dict)      # ID -> status
    errors: dict[str, str] = field(default_factory=dict)       # ID -> reason
    skipped_budget: int = 0

    def summary(self) -> dict[str, Any]:
        by: dict[str, int] = {}
        for s in self.checked.values():
            by[s] = by.get(s, 0) + 1
        return {"checked": len(self.checked), "by_status": by, "errors": len(self.errors),
                "left_for_next_run": self.skipped_budget}


def due_ids(ids: Sequence[str], records: Mapping[str, Mapping[str, Any]], now: datetime) -> list[str]:
    """IDs to check now, never-checked first, in the given (newest-first) order."""
    ids = [normalize(i) for i in dict.fromkeys(ids)]
    new = [i for i in ids if i not in records]
    again = [i for i in ids if i in records and _due(records[i], now)]
    return new + again


def refresh(path: Path, ids: Sequence[str], *, fetch: Fetch | None = None, now: datetime | None = None,
            max_lookups: int = 25, nvd_key: str | None = None, sleep: Callable[[float], None] | None = None,
            dry_run: bool = False) -> RefreshReport:
    """Check the due IDs among `ids` (at most `max_lookups`) and record the result.

    Never raises for a registry being down: the ID stays unverified (plain
    text) and is tried on the next run. A rate limit ends this run early.
    """
    now = now or _now()
    key = (os.getenv("CYBERALERTX_NVD_API_KEY") or "").strip() if nvd_key is None else nvd_key
    # NVD without a key allows 5 requests per 30 s; with one, 50.
    pace = 0.7 if key else 6.5
    records = load_records(path)
    todo = due_ids(ids, records, now)
    report = RefreshReport(skipped_budget=max(0, len(todo) - max_lookups))
    todo = todo[:max_lookups]
    if not todo:
        return report
    fetch = fetch or http_fetch()
    sleep = sleep or time.sleep
    results: dict[str, dict[str, Any]] = {}
    for n, cid in enumerate(todo):
        if n:
            sleep(pace)
        try:
            status, detail = check_one(cid, fetch, nvd_key=key)
        except LookupError_ as exc:
            report.errors[cid] = str(exc)
            if "429" in str(exc) or "403" in str(exc):
                report.skipped_budget += len(todo) - n - 1
                break                               # rate limited: the rest waits for the next run
            continue
        prev = records.get(cid) or {}
        first = _parse(str(prev.get("first_seen") or "")) or now
        checks = int(prev.get("checks") or 0) + 1
        nxt = ""
        if status not in FINAL and now - first < RECHECK_FOR:
            nxt = _iso(now + min(_BACKOFF_MAX, timedelta(hours=2 ** min(checks - 1, 5))))
        results[cid] = {"status": status, "detail": detail, "first_seen": _iso(first), "checked_at": _iso(now),
                        "checks": checks, "next_check": nxt}
        report.checked[cid] = status
    if results and not dry_run:
        with _locked(path):
            current = dict(load_records(path))
            current.update(results)
            _write(path, current)
    return report


def ids_from_items(items: Iterable[Any]) -> list[str]:
    """CVE IDs the articles name (title and body), newest article first."""
    out: list[str] = []
    for it in sorted(items, key=lambda i: getattr(i, "published_at", None) or datetime.min.replace(tzinfo=timezone.utc),
                     reverse=True):
        for cid in cve_ids(f"{getattr(it, 'title', '')}\n{getattr(it, 'raw_content', '') or ''}"):
            if cid not in out:
                out.append(cid)
    return out


__all__ = ["CVE_RECORDS", "CVE_RE", "check_one", "cve_ids", "due_ids", "http_fetch", "ids_from_items",
           "link_for", "links_for", "load_records", "payload_cve_ids", "refresh", "Fetch", "RefreshReport"]
