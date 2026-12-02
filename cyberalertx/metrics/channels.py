"""Daily audience snapshot of the four social accounts (C3).

One record per (Kyiv local date, platform, edition):

    telegram  en | ua   members           Bot API getChatMemberCount
    threads   en | ua   followers         Threads Insights followers_count
                        views, likes, replies, reposts, quotes, clicks
                                          Insights for the PREVIOUS Kyiv day
                                          (a complete day; today's is partial)

Rules:
  * Idempotent: a date that already has a successful record is not fetched
    again. A failed or partial record may be retried, at most once per
    RETRY_AFTER (one hour), so a manual re-run cannot hammer the APIs.
  * A failure is stored as status "error" (or "partial") with the metric set
    to null and a short error category. Never as zero: zero would read as
    "everyone unfollowed".
  * Read only. Nothing here posts, edits or changes account settings. It uses
    the credentials already configured for publishing (the Telegram bot token
    and the Threads account tokens) and never prints or stores them; error
    texts are scrubbed of tokens before they are kept.

Runs at the end of the daily `python -m cyberalertx.tools.threads maintain`
timer (04:40 Kyiv), or by hand: `python -m cyberalertx.tools.channel_snapshot`.
Storage: `<data dir>/metrics/channel_snapshots.json`, kept RETENTION_DAYS.
"""
from __future__ import annotations

import contextlib
import fcntl
import json
import os
import re
import tempfile
from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta, timezone
from pathlib import Path
from typing import Any, Callable, Iterator, Mapping
from zoneinfo import ZoneInfo

KYIV = ZoneInfo("Europe/Kyiv")
RETENTION_DAYS = 730
RETRY_AFTER = timedelta(hours=1)
THREADS_DAY_METRICS = ("views", "likes", "replies", "reposts", "quotes", "clicks")
TELEGRAM_API = "https://api.telegram.org"

_TOKEN_IN_URL = re.compile(r"/bot[0-9]+:[A-Za-z0-9_-]+")
_SECRETISH = re.compile(r"(access_token|token|secret|key)=[^&\s]+", re.IGNORECASE)


class SnapshotError(RuntimeError):
    """A metric could not be read. `category`: auth | rate_limit | network |
    permission | not_found | unavailable | invalid_response | not_configured."""

    def __init__(self, category: str, message: str) -> None:
        super().__init__(scrub(message))
        self.category = category


def scrub(text: str) -> str:
    """Remove bot tokens and query-string secrets from an error text."""
    text = _TOKEN_IN_URL.sub("/bot[redacted]", str(text))
    return _SECRETISH.sub(r"\1=[redacted]", text)[:300]


def kyiv_date(now: datetime) -> date:
    return now.astimezone(KYIV).date()


def kyiv_day_window(day: date) -> tuple[int, int]:
    """[start, end) of a Kyiv calendar day as Unix seconds."""
    start = datetime.combine(day, time(0), tzinfo=KYIV)
    end = datetime.combine(day + timedelta(days=1), time(0), tzinfo=KYIV)
    return int(start.timestamp()), int(end.timestamp())


# ------------------------------------------------------------------ fetchers

def telegram_members(token: str, chat: str, *, http: Any) -> int:
    """Subscriber count of a channel (the bot must be a member)."""
    import httpx

    try:
        resp = http.get(f"{TELEGRAM_API}/bot{token}/getChatMemberCount", params={"chat_id": chat}, timeout=15.0)
    except httpx.HTTPError as exc:
        raise SnapshotError("network", f"{type(exc).__name__}") from exc
    try:
        body = resp.json()
    except ValueError:
        body = {}
    if resp.status_code == 429:
        raise SnapshotError("rate_limit", "HTTP 429")
    if resp.status_code in (401, 403):
        raise SnapshotError("auth", f"HTTP {resp.status_code}")
    if resp.status_code == 400 and "not found" in str(body.get("description", "")).lower():
        raise SnapshotError("not_found", "chat not found")
    if not isinstance(body, dict) or not body.get("ok") or not isinstance(body.get("result"), int):
        raise SnapshotError("invalid_response", f"HTTP {resp.status_code}: {str(body.get('description', ''))[:120]}")
    return int(body["result"])


def _total(row: Mapping[str, Any]) -> int | None:
    tv = row.get("total_value")
    if isinstance(tv, dict) and isinstance(tv.get("value"), (int, float)):
        return int(tv["value"])
    values = row.get("values")
    if isinstance(values, list) and values:
        nums = [v.get("value") for v in values if isinstance(v, dict)]
        if all(isinstance(n, (int, float)) for n in nums):
            return int(sum(nums))  # type: ignore[arg-type]
    links = row.get("link_total_values")
    if isinstance(links, list):
        nums = [v.get("value") for v in links if isinstance(v, dict)]
        if all(isinstance(n, (int, float)) for n in nums):
            return int(sum(nums))  # type: ignore[arg-type]   # no links clicked -> []: 0 is real
    return None


def _threads_error(exc: Exception) -> SnapshotError:
    category = getattr(exc, "category", "") or "unavailable"
    mapping = {"auth": "auth", "rate_limit": "rate_limit", "network": "network",
               "permission": "permission", "temporary": "unavailable", "unknown_outcome": "network"}
    return SnapshotError(mapping.get(category, "unavailable"), f"{type(exc).__name__}: {exc}")


def threads_metrics(client: Any, user_id: str, token: str, day: date) -> tuple[dict[str, int | None], dict[str, str]]:
    """(metrics, errors). followers_count is current; the rest cover `day`."""
    metrics: dict[str, int | None] = {"followers": None, **{m: None for m in THREADS_DAY_METRICS}}
    errors: dict[str, str] = {}
    try:
        rows = client.user_insights(user_id, token, ["followers_count"])
        value = next((_total(r) for r in rows if r.get("name") == "followers_count"), None)
        if value is None:
            errors["followers"] = "invalid_response"
        metrics["followers"] = value
    except Exception as exc:  # noqa: BLE001 - every failure becomes a stored category
        errors["followers"] = _threads_error(exc).category
    since, until = kyiv_day_window(day)
    try:
        rows = client.user_insights(user_id, token, list(THREADS_DAY_METRICS), since_unix=since, until_unix=until)
        by_name = {str(r.get("name")): r for r in rows}
        for m in THREADS_DAY_METRICS:
            if m in by_name:
                metrics[m] = _total(by_name[m])
                if metrics[m] is None:
                    errors[m] = "invalid_response"
            else:
                errors[m] = "unavailable"
    except Exception as exc:  # noqa: BLE001
        cat = _threads_error(exc).category
        for m in THREADS_DAY_METRICS:
            errors[m] = cat
    return metrics, errors


# ------------------------------------------------------------------ store

@dataclass
class Target:
    platform: str
    edition: str
    account: str                    # public handle, e.g. @cyberalertx_ua
    fetch: Callable[[date], tuple[dict[str, int | None], dict[str, str]]] = field(repr=False)

    def key(self, day: date) -> str:
        return f"{day.isoformat()}|{self.platform}|{self.edition}"


class SnapshotStore:
    def __init__(self, directory: Path) -> None:
        self.dir = Path(directory)
        self.path = self.dir / "channel_snapshots.json"
        self.lock_path = self.dir / "channel_snapshots.lock"

    @contextlib.contextmanager
    def locked(self) -> Iterator[None]:
        self.dir.mkdir(parents=True, exist_ok=True)
        with open(self.lock_path, "a") as fh:
            fcntl.flock(fh, fcntl.LOCK_EX)
            try:
                yield
            finally:
                fcntl.flock(fh, fcntl.LOCK_UN)

    def read(self) -> dict[str, Any]:
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
        except FileNotFoundError:
            return {"version": 1, "retention_days": RETENTION_DAYS, "records": {}}
        if not isinstance(data, dict) or not isinstance(data.get("records"), dict):
            raise ValueError("channel_snapshots.json is not a snapshot store")
        return data

    def write(self, data: dict[str, Any]) -> None:
        fd, tmp = tempfile.mkstemp(prefix=".channel_snapshots.", dir=str(self.dir))
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as fh:
                json.dump(data, fh, indent=1, sort_keys=True, ensure_ascii=False)
            os.replace(tmp, self.path)
        except BaseException:
            with contextlib.suppress(OSError):
                os.unlink(tmp)
            raise


def run_snapshot(store: SnapshotStore, targets: list[Target], now: datetime, *,
                 force: bool = False) -> list[dict[str, Any]]:
    """Take today's (Kyiv) snapshot for each target that still needs one.
    Returns the records written or kept, one per target."""
    today = kyiv_date(now)
    out: list[dict[str, Any]] = []
    with store.locked():
        data = store.read()
        records: dict[str, Any] = data["records"]
        cutoff = (today - timedelta(days=RETENTION_DAYS)).isoformat()
        for k in [k for k in records if k.split("|", 1)[0] < cutoff]:
            del records[k]
        for t in targets:
            key = t.key(today)
            prev = records.get(key)
            if prev and not force:
                if prev.get("status") == "ok":
                    out.append({**prev, "action": "kept"})
                    continue
                try:
                    last = datetime.fromisoformat(str(prev.get("taken_at")))
                except ValueError:
                    last = None
                if last is not None and now - last < RETRY_AFTER:
                    out.append({**prev, "action": "kept (retry later)"})
                    continue
            try:
                metrics, errors = t.fetch(today)
            except SnapshotError as exc:
                metrics, errors = {}, {"all": exc.category}
            except Exception as exc:  # noqa: BLE001 - never crash the timer
                metrics, errors = {}, {"all": f"unexpected:{type(exc).__name__}"}
            got = [v for v in metrics.values() if v is not None]
            status = "ok" if metrics and not errors else ("partial" if got else "error")
            rec = {
                "date": today.isoformat(), "platform": t.platform, "edition": t.edition,
                "account": t.account, "taken_at": now.astimezone(timezone.utc).isoformat(timespec="seconds"),
                "status": status, "metrics": metrics, "errors": errors,
                "source": "platform-reported",
            }
            if t.platform == "threads":
                rec["window"] = {"metrics": list(THREADS_DAY_METRICS),
                                 "kyiv_date": (today - timedelta(days=1)).isoformat(),
                                 "followers": "current total at taken_at"}
            records[key] = rec
            out.append({**rec, "action": "recorded"})
        data["retention_days"] = RETENTION_DAYS
        store.write(data)
    return out


# ------------------------------------------------------------------ wiring

def default_targets(env: Mapping[str, str], *, http: Any, threads_client: Any = None,
                    threads_accounts: Any = None, threads_slots: Mapping[str, str] | None = None) -> list[Target]:
    """Targets from the existing configuration. A missing credential gives an
    'error / not_configured' record rather than no record."""
    targets: list[Target] = []
    token = env.get("CYBERALERTX_TELEGRAM_BOT_TOKEN", "").strip()
    for ed in ("en", "ua"):
        chat = env.get(f"CYBERALERTX_TELEGRAM_CHANNEL_{ed.upper()}", "").strip()

        def tg(day: date, chat: str = chat) -> tuple[dict[str, int | None], dict[str, str]]:
            if not token or not chat:
                raise SnapshotError("not_configured", "Telegram bot token or channel not configured")
            return {"members": telegram_members(token, chat, http=http)}, {}
        targets.append(Target("telegram", ed, chat or f"telegram:{ed}", tg))

    slots = dict(threads_slots or {})
    for ed in ("en", "ua"):
        slot = next((s for s, loc in slots.items() if loc == ed), "")

        def th(day: date, slot: str = slot) -> tuple[dict[str, int | None], dict[str, str]]:
            if not slot or threads_accounts is None or threads_client is None:
                raise SnapshotError("not_configured", "no Threads account configured for this edition")
            acc = threads_accounts.get(slot)
            if not acc.threads_user_id or not threads_accounts.has_token(slot):
                raise SnapshotError("not_configured", "Threads account not connected")
            try:
                tok = threads_accounts.token(slot)
            except Exception as exc:  # noqa: BLE001
                raise SnapshotError("auth", type(exc).__name__) from exc
            return threads_metrics(threads_client, acc.threads_user_id, tok, day - timedelta(days=1))

        handle = ""
        if slot and threads_accounts is not None:
            with contextlib.suppress(Exception):
                handle = threads_accounts.get(slot).username or ""
        targets.append(Target("threads", ed, f"@{handle}" if handle else f"threads:{ed}", th))
    return targets


def snapshot_from_env(data_dir: Path, now: datetime, *, force: bool = False,
                      http: Any = None, threads_client: Any = None) -> list[dict[str, Any]]:
    """Production entry point: existing credentials, existing account registry."""
    import httpx

    own_http = http is None
    http = http or httpx.Client(timeout=15.0)
    own_tc = threads_client is None
    accounts = slots = None
    try:
        try:
            from ..threads.accounts import ACCOUNTS_PATH, AccountStore
            from ..threads.config import ThreadsSettings
            ts = ThreadsSettings.from_env()
            accounts = AccountStore(ACCOUNTS_PATH, key=ts.token_key, mapping=ts.accounts, env_tokens=ts.env_tokens)
            slots = dict(ts.accounts)
            if threads_client is None:
                from ..threads.client import ThreadsClient
                threads_client = ThreadsClient()
        except Exception:  # noqa: BLE001 - Threads not configured: records say so
            accounts = None
        targets = default_targets(os.environ, http=http, threads_client=threads_client,
                                  threads_accounts=accounts, threads_slots=slots)
        return run_snapshot(SnapshotStore(Path(data_dir) / "metrics"), targets, now, force=force)
    finally:
        if own_http:
            http.close()
        if own_tc and threads_client is not None:
            with contextlib.suppress(Exception):
                threads_client.close()


def summarize(records: list[dict[str, Any]]) -> list[str]:
    """One line per record, safe for logs (no tokens; metrics and categories only)."""
    lines = []
    for r in records:
        m = r.get("metrics") or {}
        shown = ", ".join(f"{k}={'n/a' if v is None else v}" for k, v in m.items()) or "no metrics"
        err = r.get("errors") or {}
        tail = f" errors={err}" if err else ""
        lines.append(f"{r.get('date')} {r.get('platform')}/{r.get('edition')} {r.get('account')}: "
                     f"{r.get('status')} ({r.get('action')}) {shown}{tail}")
    return lines


__all__ = ["RETENTION_DAYS", "SnapshotError", "SnapshotStore", "Target", "default_targets", "kyiv_date",
           "kyiv_day_window", "run_snapshot", "scrub", "snapshot_from_env", "summarize", "telegram_members",
           "threads_metrics"]
