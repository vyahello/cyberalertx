"""The admin overview's read model: what an editor needs to know at a glance.

The overview answers four questions, in this order, and nothing else:

1. **Is anything broken?** One pulse per moving part (sources, writing,
   Telegram, Threads, website), each judged against how that part normally
   behaves.
2. **What needs me?** A short to-do list. Only things a person can act on are
   listed, each with the page where it is done.
3. **What went out?** Today's posts by story and channel, plus the 7-day
   rhythm.
4. **Is the audience growing?** Members and followers as the platforms
   report them, the change over 7 days, and the follow clicks from the site.

Rules that keep the numbers honest:

* **A quality check holding a post back is not a failure.** A job that
  failed with `error_category == "invalid_content"` was refused by a gate
  (`quality gate:` for Telegram, `editorial gate:` for Threads). That is the
  product protecting readers, so it is counted as "held back", never as a
  delivery problem.
* **Every count has a window.** "Today" is the Kyiv editorial day, "7 days"
  is a rolling week. All-time totals never appear in this view.
* **Each post is counted once.** Telegram sends are counted from publication
  jobs. The legacy ledger records the same sends a second time, so it is used
  only when no Telegram job exists at all (the pre-worker setup).
* **No record means unknown, never healthy.**

Pure functions over plain inputs: the app gathers the stores, tests pass
fixtures.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from typing import Any, Callable, Mapping, Sequence

from ..publish.jobs import writer_waits
from .readmodel import KYIV, kyiv_day, parse_ts

#: `PublicationJob.error_category` of a post a quality gate refused.
HELD_CATEGORY = "invalid_content"

#: Normal publishing rhythm, measured over 30 Nov – 14 Dec 2026. Telegram
#: posts every two hours with a night pause, so its longest normal gap is
#: 12 h. Threads posts 3–6 times a day across both accounts, with gaps of up
#: to 36 h. A pulse turns amber past the first value and red past the second.
QUIET_AFTER = {"telegram": (timedelta(hours=14), timedelta(hours=26)),
               "threads": (timedelta(hours=48), timedelta(hours=96))}
#: Fetch cycles run every 30 minutes.
FETCH_LATE, FETCH_STOPPED = timedelta(minutes=45), timedelta(hours=2)
#: Briefs are written after each fetch that brings new articles.
WRITE_LATE, WRITE_STOPPED = timedelta(hours=3), timedelta(hours=12)
#: Newest stored article.
FEED_SLOW, FEED_STALE = timedelta(hours=12), timedelta(hours=48)
ERROR_WINDOW = timedelta(days=7)
FEEDBACK_WINDOW = timedelta(days=14)
LOGIN_NOISE = 10
#: The Threads writer (Claude) did not answer this many times in WRITER_WINDOW:
#: the posts are waiting, and nothing else on the page says why (O107).
WRITER_STALLS = 3
WRITER_WINDOW = timedelta(hours=12)

CHANNELS: tuple[tuple[str, str], ...] = (("telegram", "en"), ("telegram", "ua"), ("threads", "en"), ("threads", "ua"))
PLATFORM_LABEL = {"telegram": "Telegram", "threads": "Threads"}
#: What each platform reports as its audience.
AUDIENCE_METRIC = {"telegram": "members", "threads": "followers"}


def platform_of(destination: str) -> str:
    """`threads@en` → `threads`; `telegram` → `telegram`; `website` stays."""
    return destination.split("@", 1)[0]


def is_held(job: Any) -> bool:
    return bool(job.status == "failed" and job.error_category == HELD_CATEGORY)


def _imported(job: Any) -> bool:
    return "imported" in " ".join(str(h.get("event", "")) for h in (job.history or []))


def _done_at(job: Any) -> datetime | None:
    return parse_ts(job.completed_at)


def _changed_at(job: Any) -> datetime | None:
    return parse_ts(job.updated_at) or parse_ts(job.last_attempt_at) or parse_ts(job.created_at)


def delivery_errors(jobs: Sequence[Any], now: datetime, window: timedelta = ERROR_WINDOW) -> list[Any]:
    """Failed sends a person may want to retry: not gate refusals, recent."""
    out = [j for j in jobs if j.status == "failed" and not is_held(j)
           and (t := _changed_at(j)) is not None and now - t <= window]
    out.sort(key=lambda j: str(j.updated_at), reverse=True)
    return out


def held_back(jobs: Sequence[Any], since: datetime) -> list[Any]:
    return [j for j in jobs if is_held(j) and (t := _changed_at(j)) is not None and t >= since]


# ---------------------------------------------------------------- data shapes

@dataclass(frozen=True)
class Pulse:
    """One moving part: tone `ok` / `warn` / `bad` / `neutral`."""
    key: str
    label: str
    tone: str
    state: str          # "Running", "Quiet for 15 h", "Not answering"
    detail: str         # one plain sentence
    at: datetime | None = None
    href: str = ""


@dataclass(frozen=True)
class Todo:
    tone: str           # "bad" (broken / readers affected) or "warn"
    title: str
    detail: str         # plain text; the renderer escapes it
    href: str
    action: str


@dataclass(frozen=True)
class Delivery:
    platform: str
    edition: str
    url: str


@dataclass
class SentStory:
    key: str
    title: str
    first_at: datetime
    deliveries: list[Delivery] = field(default_factory=list)


@dataclass(frozen=True)
class ChannelAudience:
    platform: str
    edition: str
    account: str
    metric: str                      # members | followers
    value: int | None
    change_7d: int | None
    series: tuple[int | None, ...]   # 14 Kyiv days, oldest first
    views_7d: int | None             # Threads only
    views_prev_7d: int | None
    sent_7d: int
    last_sent: datetime | None


@dataclass(frozen=True)
class FollowClicks:
    available: bool
    by_platform: dict[str, tuple[int, int]]      # platform -> (last 7 d, previous 7 d), people only
    placements: list[tuple[str, int]]            # last 7 d, most first


@dataclass(frozen=True)
class SignIn:
    address: str
    last_at: datetime
    days: int
    current: bool


@dataclass(frozen=True)
class Security:
    failed_24h: int
    failed_addresses: int
    locked_now: int
    signins: list[SignIn]


@dataclass(frozen=True)
class Output:
    day: date
    stories_today: int
    articles_today: int
    stories_7d_avg: float
    sent_today: dict[str, int]                   # platform -> posts
    sent_7d_avg: float
    held_today: int
    held_7d: int
    daily_sent: tuple[int, ...]                  # 14 Kyiv days, oldest first, every social post


@dataclass(frozen=True)
class Brief:
    now: datetime
    tone: str
    headline: str
    pulses: list[Pulse]
    todos: list[Todo]
    output: Output
    sent: list[SentStory]
    audience: list[ChannelAudience]
    clicks: FollowClicks
    votes_30d: tuple[int, int]
    security: Security


# ---------------------------------------------------------------- deliveries

def _social_published(jobs: Sequence[Any], ledger: Sequence[Mapping[str, Any]]) -> list[tuple[datetime, str, str, Any]]:
    """(when, platform, edition, job-or-ledger-row) for every social post, each once."""
    out: list[tuple[datetime, str, str, Any]] = []
    has_tg_jobs = any(platform_of(j.destination) == "telegram" for j in jobs)
    for j in jobs:
        p = platform_of(j.destination)
        if p in PLATFORM_LABEL and j.status == "published" and not _imported(j) and (t := _done_at(j)):
            out.append((t, p, j.locale, j))
    if not has_tg_jobs:
        for r in ledger:
            if (t := parse_ts(r.get("timestamp"))):
                out.append((t, "telegram", str(r.get("locale", "")), r))
    return out


def _day_index(t: datetime, today: date) -> int:
    return (today - t.astimezone(KYIV).date()).days


def sent_stories(jobs: Sequence[Any], start: datetime, end: datetime,
                 title_for: Callable[[str, str], str]) -> list[SentStory]:
    """Today's posts grouped by story, newest story first."""
    stories: dict[str, SentStory] = {}
    for j in jobs:
        p = platform_of(j.destination)
        t = _done_at(j)
        if p not in PLATFORM_LABEL or j.status != "published" or _imported(j) or t is None or not start <= t < end:
            continue
        key = j.story_key or j.fingerprint
        s = stories.get(key)
        if s is None:
            title = title_for(j.fingerprint, "en") or title_for(j.fingerprint, j.locale) or key
            s = stories[key] = SentStory(key=key, title=title, first_at=t)
        s.first_at = min(s.first_at, t)
        s.deliveries.append(Delivery(p, j.locale, j.published_url or ""))
    order = {c: i for i, c in enumerate(CHANNELS)}
    for s in stories.values():
        s.deliveries.sort(key=lambda d: order.get((d.platform, d.edition), 99))
    return sorted(stories.values(), key=lambda s: s.first_at, reverse=True)


def output(*, jobs: Sequence[Any], ledger: Sequence[Mapping[str, Any]], items: Sequence[Any],
           story_first_seen: Sequence[datetime], now: datetime) -> Output:
    start, end, day = kyiv_day(now)
    posts = _social_published(jobs, ledger)
    daily = [0] * 14
    sent_today: dict[str, int] = {p: 0 for p in PLATFORM_LABEL}
    for t, p, _loc, _row in posts:
        i = _day_index(t, day)
        if 0 <= i < 14:
            daily[13 - i] += 1
        if start <= t < end:
            sent_today[p] += 1
    stories_by_day = [0] * 8
    for t in story_first_seen:
        i = _day_index(t, day)
        if 0 <= i < 8:
            stories_by_day[i] += 1
    week_start = start - timedelta(days=7)
    return Output(
        day=day,
        stories_today=stories_by_day[0],
        articles_today=sum(1 for i in items if start <= i.fetched_at < end),
        stories_7d_avg=sum(stories_by_day[1:8]) / 7,
        sent_today=sent_today,
        sent_7d_avg=sum(daily[6:13]) / 7,
        held_today=len(held_back(jobs, start)),
        held_7d=len(held_back(jobs, week_start)),
        daily_sent=tuple(daily),
    )


# ---------------------------------------------------------------- audience

def audience(records: Mapping[str, Mapping[str, Any]], jobs: Sequence[Any], ledger: Sequence[Mapping[str, Any]],
             now: datetime) -> list[ChannelAudience]:
    today = now.astimezone(KYIV).date()
    posts = _social_published(jobs, ledger)
    out = []
    for platform, edition in CHANNELS:
        metric = AUDIENCE_METRIC[platform]
        by_day: dict[date, Mapping[str, Any]] = {}
        account = ""
        for rec in records.values():
            if rec.get("platform") != platform or rec.get("edition") != edition or rec.get("status") != "ok":
                continue
            try:
                d = date.fromisoformat(str(rec.get("date")))
            except ValueError:
                continue
            by_day[d] = rec.get("metrics") or {}
            account = str(rec.get("account") or account)

        def value(d: date, name: str = metric) -> int | None:
            v = by_day.get(d, {}).get(name)
            return int(v) if isinstance(v, (int, float)) else None

        series = tuple(value(today - timedelta(days=13 - i)) for i in range(14))
        latest_day = max((d for d in by_day if value(d) is not None), default=None)
        current = value(latest_day) if latest_day else None
        week_before = None
        if latest_day is not None:
            # the closest snapshot at least 7 days older than the latest one
            older = [d for d in by_day if d <= latest_day - timedelta(days=7) and value(d) is not None]
            week_before = value(max(older)) if older else None
        views: int | None = None
        views_prev: int | None = None
        if platform == "threads":
            last7 = [value(today - timedelta(days=i), "views") for i in range(7)]
            prev7 = [value(today - timedelta(days=i), "views") for i in range(7, 14)]
            views = sum(v for v in last7 if v is not None) if any(v is not None for v in last7) else None
            views_prev = sum(v for v in prev7 if v is not None) if any(v is not None for v in prev7) else None
        mine = [t for t, p, loc, _ in posts if p == platform and loc == edition]
        out.append(ChannelAudience(
            platform=platform, edition=edition, account=account, metric=metric, value=current,
            change_7d=(current - week_before) if current is not None and week_before is not None else None,
            series=series, views_7d=views, views_prev_7d=views_prev,
            sent_7d=sum(1 for t in mine if now - t <= timedelta(days=7)),
            last_sent=max(mine, default=None),
        ))
    return out


#: `metrics.follow.PLACEMENTS`, in words.
PLACEMENT_LABEL = {
    "header": "site header", "menu": "site menu", "footer": "site footer", "homepage": "home page",
    "article": "end of an article", "profile": "our own profiles",
}


def follow_clicks(last_14d: Mapping[str, Any], last_7d: Mapping[str, Any], now: datetime) -> FollowClicks:
    """People-only clicks (`likely_human`) on the site's follow links."""
    if not last_14d.get("available") or not last_7d.get("available"):
        return FollowClicks(False, {}, [])
    today = now.astimezone(KYIV).date()
    cut = (today - timedelta(days=6)).isoformat()
    by_platform: dict[str, list[int]] = {p: [0, 0] for p in PLATFORM_LABEL}
    for key, counts in (last_14d.get("days") or {}).items():
        d, platform, _edition = (str(key).split("|") + ["", "", ""])[:3]
        if platform not in by_platform:
            continue
        by_platform[platform][0 if d >= cut else 1] += int(counts.get("likely_human", 0))
    placements: dict[str, int] = {}
    for key, counts in (last_7d.get("totals") or {}).items():
        placement = (str(key).split("|") + ["", "", ""])[2]
        n = int(counts.get("likely_human", 0))
        if n:
            placements[placement] = placements.get(placement, 0) + n
    return FollowClicks(True, {p: (v[0], v[1]) for p, v in by_platform.items()},
                        sorted(placements.items(), key=lambda kv: (-kv[1], kv[0])))


# ---------------------------------------------------------------- pulses

def _age(at: datetime | None, now: datetime) -> str:
    if at is None:
        return "never"
    s = max(0.0, (now - at).total_seconds())
    if s < 90:
        return "just now"
    if s < 3600:
        return f"{int(s // 60)} min ago"
    if s < 48 * 3600:
        return f"{int(s // 3600)} h ago"
    return f"{int(s // 86400)} days ago"


def _span(delta: timedelta) -> str:
    h = delta.total_seconds() / 3600
    return f"{int(h)} h" if h < 48 else f"{int(h // 24)} days"


def pulses(*, now: datetime, last_cycle: datetime | None, sources_total: int, sources_failing: Sequence[str],
           newest_article: datetime | None, last_brief: datetime | None, audience_rows: Sequence[ChannelAudience],
           telegram_enabled: bool, threads_enabled: bool, threads_states: Mapping[str, str],
           website: tuple[str, str]) -> list[Pulse]:
    out: list[Pulse] = []

    # sources
    if last_cycle is None:
        out.append(Pulse("sources", "Sources", "neutral", "No record", "No fetch cycle has been recorded yet.",
                         None, "/admin/sources"))
    else:
        gap = now - last_cycle
        tone = "bad" if gap > FETCH_STOPPED or sources_failing else "warn" if gap > FETCH_LATE else "ok"
        state = ("Stopped" if gap > FETCH_STOPPED else f"{len(sources_failing)} failing" if sources_failing
                 else "Late" if gap > FETCH_LATE else "Fetching")
        newest = f"newest article {_age(newest_article, now)}" if newest_article else "no article stored"
        if newest_article and now - newest_article > FEED_SLOW and tone == "ok":
            tone = "warn"
        out.append(Pulse("sources", "Sources", tone, state,
                         f"{sources_total} sources checked {_age(last_cycle, now)} · {newest}", last_cycle,
                         "/admin/sources"))

    # writing
    if last_brief is None:
        out.append(Pulse("writing", "Writing", "neutral", "No record", "No brief has been written yet.", None,
                         "/admin/review"))
    else:
        gap = now - last_brief
        tone = "bad" if gap > WRITE_STOPPED else "warn" if gap > WRITE_LATE else "ok"
        state = "Stopped" if gap > WRITE_STOPPED else f"Quiet for {_span(gap)}" if gap > WRITE_LATE else "Writing"
        out.append(Pulse("writing", "Writing", tone, state, f"Last brief written {_age(last_brief, now)}",
                         last_brief, "/admin/review"))

    # channels
    for platform, enabled in (("telegram", telegram_enabled), ("threads", threads_enabled)):
        rows = [a for a in audience_rows if a.platform == platform]
        last = max((a.last_sent for a in rows if a.last_sent), default=None)
        label = PLATFORM_LABEL[platform]
        href = "/admin/publishing?destination=telegram" if platform == "telegram" else "/admin/threads"
        broken = [slot.upper() for slot, st in sorted(threads_states.items()) if st == "needs_reconnect"] \
            if platform == "threads" else []
        if not enabled:
            out.append(Pulse(platform, label, "neutral", "Off", f"{label} publishing is switched off.", last, href))
            continue
        if broken:
            out.append(Pulse(platform, label, "bad", "Reconnect needed",
                             f"{', '.join(broken)} account needs to be reconnected", last, href))
            continue
        warn, bad = QUIET_AFTER[platform]
        if last is None:
            out.append(Pulse(platform, label, "neutral", "No post yet", "Nothing has been posted yet", None, href))
            continue
        quiet = now - last
        tone = "bad" if quiet > bad else "warn" if quiet > warn else "ok"
        state = f"Quiet for {_span(quiet)}" if quiet > warn else "Posting"
        out.append(Pulse(platform, label, tone, state, f"Last post {_age(last, now)}", last, href))

    # website
    status, detail = website
    tone = {"healthy": "ok", "critical": "bad", "warning": "warn"}.get(status, "neutral")
    state = {"healthy": "Up", "critical": "Not answering", "warning": "Degraded"}.get(status, "Not checked")
    out.append(Pulse("website", "Website", tone, state,
                     "Home page answers" if status == "healthy" else detail or "No probe configured",
                     None, "/admin/system"))
    return out


# ---------------------------------------------------------------- to-do

def _short(text: str, limit: int = 140) -> str:
    text = " ".join(str(text).split())
    return text if len(text) <= limit else text[: limit - 1].rstrip() + "…"


def _channel(destination: str, locale: str) -> str:
    return f"{PLATFORM_LABEL.get(platform_of(destination), destination.title())} {locale.upper()}"


def writer_stalls(jobs: Sequence[Any], now: datetime, window: timedelta = WRITER_WINDOW) -> list[tuple[datetime, Any]]:
    """Times the Threads writer did not answer in `window`, newest first, with the job."""
    out = [(t, j) for j in jobs if platform_of(j.destination) == "threads"
           for t in writer_waits(j) if timedelta(0) <= now - t <= window]
    out.sort(key=lambda x: x[0], reverse=True)
    return out


def todos(*, now: datetime, jobs: Sequence[Any], pending: Sequence[Any], review_mode: str,
          ingest_stopped: bool, last_cycle: datetime | None, sources_failing: Sequence[str],
          newest_article: datetime | None, website: tuple[str, str], threads_accounts: Mapping[str, Any],
          threads_enabled: bool, down_votes: Sequence[Mapping[str, Any]], title_for: Callable[[str, str], str],
          failed_logins_24h: int, failed_addresses: int) -> list[Todo]:
    out: list[Todo] = []

    unknown = [j for j in jobs if j.status == "outcome_unknown"]
    if unknown:
        n = len(unknown)
        out.append(Todo("bad", f"{n} post{'s' if n != 1 else ''} may or may not have gone out",
                        f"{_channel(unknown[0].destination, unknown[0].locale)} did not confirm delivery. "
                        "Check the channel, then mark each one as delivered or not, so nothing is posted twice.",
                        "/admin/publishing?status=outcome_unknown", "Resolve"))

    errors = delivery_errors(jobs, now)
    if errors:
        n = len(errors)
        first = errors[0]
        out.append(Todo("warn", f"{n} post{'s' if n != 1 else ''} failed to send in the last 7 days",
                        f"Latest: {_channel(first.destination, first.locale)}: {_short(first.last_error, 110)}",
                        "/admin/publishing?status=failed", "Retry or cancel"))

    stalls = writer_stalls(jobs, now) if threads_enabled else []
    if len(stalls) >= WRITER_STALLS:
        n = len(stalls)
        last_post = max((t for j in jobs if platform_of(j.destination) == "threads" and j.status == "published"
                         and (t := _done_at(j)) is not None), default=None)
        quiet = last_post is None or now - last_post > timedelta(hours=24)
        out.append(Todo("bad" if quiet else "warn", "Threads posts are stuck: the writer is not answering",
                        f"Claude, which writes the Threads posts, did not answer {n} times in the last "
                        f"{int(WRITER_WINDOW.total_seconds() // 3600)} hours, so those posts are waiting. "
                        f"Last Threads post: {_age(last_post, now)}. Usually Claude is slow or its usage "
                        "limit is reached; the publisher log says which.",
                        "/admin/publishing?status=retrying", "See waiting posts"))

    for slot, acc in sorted(threads_accounts.items()):
        status = str(getattr(acc, "status", ""))
        name = f"@{acc.username}" if getattr(acc, "username", "") else f"the {slot.upper()} account"
        if status == "needs_reconnect":
            out.append(Todo("bad" if threads_enabled else "warn", f"Threads {slot.upper()} needs to be reconnected",
                            f"Posting to {name} has stopped until you reconnect it.", "/admin/threads", "Reconnect"))
        elif status == "connected" and (exp := parse_ts(getattr(acc, "expires_at", ""))) and exp - now < timedelta(days=7):
            out.append(Todo("warn", f"Threads {slot.upper()} access expires {exp.astimezone(KYIV):%d %b}",
                            f"Reconnect {name} before then to keep posting.", "/admin/threads", "Reconnect"))

    if ingest_stopped:
        out.append(Todo("bad", "Fetching has stopped",
                        f"The last fetch cycle ran {_age(last_cycle, now)}. Check cyberalertx-run.service.",
                        "/admin/sources", "Open sources"))
    elif sources_failing:
        n = len(sources_failing)
        names = ", ".join(sources_failing[:3]) + (f" and {n - 3} more" if n > 3 else "")
        out.append(Todo("warn", f"{n} source{'s' if n != 1 else ''} failing", f"{names}. Their stories are missing "
                        "until the feed answers again.", "/admin/sources", "Open sources"))
    if newest_article is None or now - newest_article > FEED_STALE:
        out.append(Todo("bad", "No new articles",
                        f"The newest stored article is from {_age(newest_article, now)}." if newest_article
                        else "No article has been stored yet.", "/admin/sources", "Open sources"))
    elif now - newest_article > FEED_SLOW:
        out.append(Todo("warn", "The feed is slowing down",
                        f"The newest stored article is from {_age(newest_article, now)}.", "/admin/sources",
                        "Open sources"))

    if website[0] == "critical":
        out.append(Todo("bad", "The website is not answering", f"Health probe: {website[1]}.", "/admin/system",
                        "System health"))

    if pending:
        n = len(pending)
        oldest = min((t for p in pending if (t := parse_ts((p.quality or {}).get("scored_at"))) is not None),
                     default=None)
        wait = f" The oldest has waited {_span(now - oldest)}." if oldest else ""
        if review_mode == "hold":
            out.append(Todo("bad", f"{n} post{'s' if n != 1 else ''} held back until you approve them",
                            "Readers can't see them yet." + wait, "/admin/review", "Review"))
        else:
            out.append(Todo("warn", f"{n} post{'s' if n != 1 else ''} to check",
                            "They are live already; the automatic scorecard asked for a second look. "
                            "Approve or reject each one." + wait, "/admin/review", "Review"))

    recent_down = [r for r in down_votes if (t := parse_ts(r.get("timestamp"))) and now - t <= FEEDBACK_WINDOW]
    if recent_down:
        n = len(recent_down)
        r = recent_down[0]
        title = title_for(str(r.get("id", "")), str(r.get("locale", ""))) or str(r.get("id", ""))
        reason = f" ({r.get('reason_label') or r.get('reason')})" if r.get("reason") else ""
        out.append(Todo("warn", f"Readers marked {n} post{'s' if n != 1 else ''} unhelpful in 14 days",
                        f"Latest: “{_short(title, 90)}”{reason}.", "/admin/feedback", "Read feedback"))

    if failed_logins_24h >= LOGIN_NOISE:
        out.append(Todo("warn", "Someone is trying admin passwords",
                        f"{failed_logins_24h} failed attempts in 24 h from {failed_addresses} "
                        f"address{'es' if failed_addresses != 1 else ''}. Each address is locked out after "
                        "5 wrong tries.", "/admin/system", "See details"))

    out.sort(key=lambda t: 0 if t.tone == "bad" else 1)
    return out


# ---------------------------------------------------------------- security

def signins(entries: Sequence[Mapping[str, Any]], now: datetime, current: str,
            window: timedelta = timedelta(days=7)) -> list[SignIn]:
    """Distinct addresses that opened the admin in `window`, newest first."""
    seen: dict[str, tuple[datetime, set[date]]] = {}
    for e in entries:
        t = parse_ts(e.get("at"))
        if t is None or now - t > window:
            continue
        addr = str(e.get("address") or "unknown")
        last, days = seen.get(addr, (t, set()))
        days.add(t.astimezone(KYIV).date())
        seen[addr] = (max(last, t), days)
    rows = [SignIn(a, last, len(days), a == current) for a, (last, days) in seen.items()]
    rows.sort(key=lambda s: s.last_at, reverse=True)
    return rows


# ---------------------------------------------------------------- headline

def headline(pulse_rows: Sequence[Pulse], todo_rows: Sequence[Todo]) -> tuple[str, str]:
    """(tone, one sentence): the worst thing first, then how much is waiting."""
    broken = [p.label for p in pulse_rows if p.tone == "bad"]
    bad_todos = [t for t in todo_rows if t.tone == "bad"]
    n = len(todo_rows)
    needs = f"{n} thing{'s' if n != 1 else ''} need{'s' if n == 1 else ''} you"
    if broken or bad_todos:
        lead = (f"{', '.join(broken)}: not working normally" if broken else bad_todos[0].title)
        rest = n - (0 if broken else 1)
        return "bad", lead + (f" · {needs}" if broken and n else f" · {rest} more thing{'s' if rest != 1 else ''} "
                              f"need{'s' if rest == 1 else ''} you" if rest else "")
    late = [p.label for p in pulse_rows if p.tone == "warn"]
    if late or n:
        lead = f"Running, but {', '.join(late)} slower than usual" if late else "Everything is running"
        return "warn", lead + (f" · {needs}" if n else "")
    return "ok", "Everything is running · nothing needs you"


def votes(records_up_down: Sequence[tuple[datetime, str]], now: datetime) -> tuple[int, int]:
    """(👍, 👎) cast in the last 30 days."""
    recent = [v for t, v in records_up_down if now - t <= timedelta(days=30)]
    return sum(1 for v in recent if v == "up"), sum(1 for v in recent if v == "down")


__all__ = [
    "AUDIENCE_METRIC", "Brief", "CHANNELS", "ChannelAudience", "Delivery", "FollowClicks", "HELD_CATEGORY",
    "Output", "PLACEMENT_LABEL", "PLATFORM_LABEL", "Pulse", "SentStory", "Security", "SignIn", "Todo",
    "audience", "delivery_errors", "follow_clicks", "headline", "held_back", "is_held", "output", "platform_of",
    "pulses", "sent_stories", "signins", "todos", "votes",
]
