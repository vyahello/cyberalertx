"""/admin/: the editor's overview, from `ops.briefing.Brief`.

Reading order is the order of the questions an editor brings to the page:
is anything broken (status band), what needs me (to-do), what went out
today, is the audience growing, and who has been in the admin. Engineering
detail (pipeline stages, destination matrix, event log) lives on System
health, one click away.

Pure function of the brief; everything that came from outside goes through
`esc`. Charts are inline SVG, so the page still runs under `script-src 'none'`.
"""
from __future__ import annotations

from datetime import date, datetime
from typing import Sequence

from ...ops.briefing import (
    PLACEMENT_LABEL, PLATFORM_LABEL, Brief, ChannelAudience, FollowClicks, Output, SentStory, Security, Todo,
)
from ...ops.readmodel import KYIV
from .ui import dot, esc, num, page

_TONE_WORD = {"ok": "Running", "warn": "Attention", "bad": "Problem", "neutral": "Unknown"}


def _ago(at: datetime | None, now: datetime) -> str:
    if at is None:
        return '<span class="faint">never</span>'
    s = max(0.0, (now - at).total_seconds())
    text = ("just now" if s < 90 else f"{int(s // 60)} min ago" if s < 3600 else
            f"{int(s // 3600)} h ago" if s < 48 * 3600 else f"{int(s // 86400)} days ago")
    local = at.astimezone(KYIV)
    return f'<time datetime="{esc(at.isoformat())}" title="{local:%d %b %H:%M} Kyiv">{text}</time>'


def _kyiv_time(at: datetime) -> str:
    local = at.astimezone(KYIV)
    return f'<time datetime="{esc(at.isoformat())}">{local:%H:%M}</time>'


def _signed(n: int | None, unit: str = "") -> str:
    if n is None:
        return '<span class="chg flat">no 7-day comparison yet</span>'
    cls = "up" if n > 0 else "down" if n < 0 else "flat"
    text = f"+{n}" if n > 0 else str(n) if n < 0 else "no change"
    return f'<span class="chg {cls}">{esc(text)}{esc(unit) if n else ""}</span>'


def _short_num(n: int) -> str:
    return f"{n / 1000:.1f}k" if n >= 10_000 else num(n)


# ---------------------------------------------------------------- charts (inline SVG)

def sparkline(series: Sequence[int | None], *, width: int = 132, height: int = 34, label: str = "") -> str:
    """A line over the known points; gaps where a day has no snapshot."""
    known = [v for v in series if v is not None]
    if len(known) < 2:
        return f'<svg class="spark" width="{width}" height="{height}" aria-hidden="true"></svg>'
    lo, hi = min(known), max(known)
    span = (hi - lo) or 1
    step = width / max(1, len(series) - 1)
    pad = 3

    def y(v: int) -> float:
        return height - pad - (v - lo) / span * (height - 2 * pad) if hi != lo else height / 2

    runs: list[list[str]] = [[]]
    for i, v in enumerate(series):
        if v is None:
            if runs[-1]:
                runs.append([])
            continue
        runs[-1].append(f"{i * step:.1f},{y(v):.1f}")
    lines = "".join(f'<polyline points="{" ".join(r)}"/>' for r in runs if len(r) > 1)
    last_i = max(i for i, v in enumerate(series) if v is not None)
    last_v = series[last_i]
    assert last_v is not None
    end = f'<circle cx="{last_i * step:.1f}" cy="{y(last_v):.1f}" r="2.6"/>'
    return (f'<svg class="spark" width="{width}" height="{height}" viewBox="0 0 {width} {height}" role="img" '
            f'aria-label="{esc(label)}">{lines}{end}</svg>')


def day_bars(values: Sequence[int], days: Sequence[str], *, width: int = 420, height: int = 78) -> str:
    """Posts sent per day; today (the last bar) highlighted. The SVG stretches
    to the panel, so its labels are HTML below it, where text keeps its shape."""
    n = len(values)
    top = max(values) if values and max(values) > 0 else 0
    gap = 4
    bw = (width - gap * (n - 1)) / n
    bars = []
    for i, v in enumerate(values):
        h = 0 if v == 0 or not top else max(2.0, v / top * (height - 2))
        cls = ' class="today"' if i == n - 1 else ""
        bars.append(f'<rect{cls} x="{i * (bw + gap):.1f}" y="{height - h:.1f}" width="{bw:.1f}" height="{h:.1f}">'
                    f'<title>{esc(days[i])}: {v} posts</title></rect>')
    summary = ", ".join(f"{d} {v}" for d, v in zip(days, values))
    svg = (f'<svg class="bars" viewBox="0 0 {width} {height}" preserveAspectRatio="none" role="img" '
           f'aria-label="Posts sent per day over 14 days: {esc(summary)}">'
           f'<line x1="0" x2="{width}" y1="{height - .5}" y2="{height - .5}"/>{"".join(bars)}</svg>')
    busiest = f"<span>busiest day {top}</span>" if top else "<span>no posts yet</span>"
    return f'{svg}<div class="axis"><span>{esc(days[0])}</span>{busiest}<span>today</span></div>'


# ---------------------------------------------------------------- sections

def _status(brief: Brief) -> str:
    items = "".join(
        f'<li><a class="pulse {esc(p.tone)}" href="{esc(p.href)}">'
        f'<span class="pl">{dot(p.tone)}{esc(p.label)}</span><b>{esc(p.state)}</b>'
        f'<small>{esc(p.detail)}</small></a></li>'
        for p in brief.pulses)
    return (f'<section class="status {esc(brief.tone)}" aria-labelledby="status-h">'
            f'<h2 id="status-h"><span class="sr">{esc(_TONE_WORD.get(brief.tone, ""))}: </span>{esc(brief.headline)}</h2>'
            f'<ul class="pulses">{items}</ul></section>')


def _todos(todos: Sequence[Todo]) -> str:
    if not todos:
        body = (f'<p class="clear">{dot("ok")}<span><b>Nothing needs you right now.</b> '
                'Anything that does will appear here first.</span></p>')
    else:
        body = '<ol class="todos">' + "".join(
            f'<li class="{esc(t.tone)}"><span class="mark" aria-hidden="true"></span>'
            f'<div><p class="t">{esc(t.title)}</p><p class="d">{esc(t.detail)}</p></div>'
            f'<a class="go" href="{esc(t.href)}">{esc(t.action)} <span aria-hidden="true">→</span></a></li>'
            for t in todos) + "</ol>"
    count = f"<small>{len(todos)}</small>" if todos else ""
    return f'<section class="panel needs" aria-labelledby="todo-h"><h2 id="todo-h">Needs you{count}</h2>{body}</section>'


def _today(o: Output, now: datetime) -> str:
    sent = sum(o.sent_today.values())
    split = " · ".join(f"{PLATFORM_LABEL[p]} {num(n)}" for p, n in o.sent_today.items())
    days = [date.fromordinal(o.day.toordinal() - 13 + i).strftime("%d %b") for i in range(14)]
    stats = (
        f'<div class="stat"><span class="k">New stories</span><b>{num(o.stories_today)}</b>'
        f'<small>from {num(o.articles_today)} articles · usually {o.stories_7d_avg:.0f} a day</small></div>'
        f'<div class="stat"><span class="k">Posts sent</span><b>{num(sent)}</b>'
        f'<small>{esc(split)} · usually {o.sent_7d_avg:.0f} a day</small></div>'
        f'<div class="stat"><span class="k">Held back</span><b>{num(o.held_today)}</b>'
        f'<small>by quality checks · {num(o.held_7d)} in 7 days</small></div>'
    )
    return (f'<section class="panel" aria-labelledby="today-h"><h2 id="today-h">Today'
            f'<small>{o.day:%a %d %b}, Kyiv day so far</small></h2>'
            f'<div class="stats">{stats}</div>'
            f'<figure class="chart"><figcaption>Posts sent per day, Telegram and Threads, both editions</figcaption>'
            f'{day_bars(o.daily_sent, days)}</figure></section>')


def _sent(stories: Sequence[SentStory], now: datetime) -> str:
    if not stories:
        body = '<p class="empty">Nothing has been posted today yet.</p>'
    else:
        rows = []
        for s in stories[:12]:
            chips = "".join(
                (f'<a class="chip {esc(d.platform)}" href="{esc(d.url)}" target="_blank" rel="noopener noreferrer">'
                 if d.url.startswith("https://") else f'<span class="chip {esc(d.platform)}">')
                + f"{esc(PLATFORM_LABEL[d.platform])} {esc(d.edition.upper())}"
                + ("</a>" if d.url.startswith("https://") else "</span>")
                for d in s.deliveries)
            rows.append(f'<li><span class="when">{_kyiv_time(s.first_at)}</span>'
                        f'<div><a class="title" href="/admin/stories?q={esc(s.key)}">{esc(s.title)}</a>'
                        f'<span class="chips">{chips}</span></div></li>')
        more = (f'<p class="more"><a href="/admin/publishing?status=published">'
                f'{len(stories) - 12} more in Publications →</a></p>') if len(stories) > 12 else ""
        body = f'<ol class="sent">{"".join(rows)}</ol>{more}'
    return (f'<section class="panel" aria-labelledby="sent-h"><h2 id="sent-h">Sent today'
            f'<small><a href="/admin/publishing">All publications</a></small></h2>{body}</section>')


def _audience_card(a: ChannelAudience, now: datetime) -> str:
    plat = PLATFORM_LABEL[a.platform]
    value = "—" if a.value is None else num(a.value)
    if a.platform == "threads":
        if a.views_7d is None:
            foot = "No view counts reported yet"
        else:
            prev = (f" (week before: {_short_num(a.views_prev_7d)})" if a.views_prev_7d is not None else "")
            foot = f"{_short_num(a.views_7d)} post views in 7 days{prev}"
    else:
        foot = (f"{num(a.sent_7d)} posts in 7 days · last {_ago(a.last_sent, now)}" if a.sent_7d
                else f"No posts in 7 days · last {_ago(a.last_sent, now)}" if a.last_sent else "Nothing posted yet")
    label = f"{plat} {a.edition.upper()} {a.metric}, last 14 days"
    return (f'<article class="aud {esc(a.platform)}"><header><span class="plat">{esc(plat)}</span>'
            f'<span class="ed">{esc(a.edition.upper())}</span>'
            f'<span class="acct">{esc(a.account)}</span></header>'
            f'<div class="fig"><b>{value}</b><span>{esc(a.metric)}</span></div>'
            f'<div class="trend">{_signed(a.change_7d)}'
            + ('<span class="faint"> in 7 days</span>' if a.change_7d is not None else "")
            + f'{sparkline(a.series, label=label)}</div>'
            f'<footer>{foot}</footer></article>')


def _clicks(c: FollowClicks, votes: tuple[int, int]) -> str:
    if not c.available:
        clicks = "Follow clicks are not recorded on this host."
    else:
        parts = []
        for p, (now7, prev7) in c.by_platform.items():
            parts.append(f"<b>{esc(PLATFORM_LABEL[p])} {num(now7)}</b> "
                         f'<span class="faint">(week before: {num(prev7)})</span>')
        total = sum(n for _, n in c.placements) or 1
        top = ", ".join(f"{esc(PLACEMENT_LABEL.get(k, k))} {n * 100 / total:.0f}%" for k, n in c.placements[:3])
        clicks = ("People who clicked a follow link on the site, last 7 days: " + " · ".join(parts)
                  + (f'. <span class="faint">Most from: {top}.</span>' if c.placements else "."))
    up, down = votes
    vote_line = (f"Reader votes on articles, last 30 days: 👍 {num(up)} · 👎 {num(down)}"
                 + (' <span class="faint">(too few to judge)</span>' if up + down < 20 else ""))
    return f'<div class="notes"><p>{clicks}</p><p>{vote_line} · <a href="/admin/feedback">Feedback</a></p></div>'


def _audience(rows: Sequence[ChannelAudience], c: FollowClicks, votes: tuple[int, int], now: datetime) -> str:
    cards = "".join(_audience_card(a, now) for a in rows)
    return (f'<section class="panel" aria-labelledby="aud-h"><h2 id="aud-h">Audience'
            f'<small>members and followers as Telegram and Threads report them, once a day</small></h2>'
            f'<div class="auds">{cards}</div>{_clicks(c, votes)}</section>')


def _security(s: Security, now: datetime) -> str:
    if s.signins:
        who = "".join(
            f'<li><span class="mono">{esc(x.address)}</span>{" <b>this device</b>" if x.current else ""}'
            f' <span class="faint">· last {_ago(x.last_at, now)} · on {x.days} day{"s" if x.days != 1 else ""}</span></li>'
            for x in s.signins[:5])
        others = [x for x in s.signins if not x.current]
        note = (f'<p class="faint">If you don\'t recognise an address, change the admin key '
                f'(<span class="mono">CYBERALERTX_ADMIN_TOKEN</span>) and restart the API.</p>') if others else ""
        signed = f'<ul class="who">{who}</ul>{note}'
    else:
        signed = '<p class="faint">No sign-in recorded yet.</p>'
    failed = (f"{num(s.failed_24h)} in 24 h from {num(s.failed_addresses)} "
              f"address{'es' if s.failed_addresses != 1 else ''}"
              + (f" · {num(s.locked_now)} locked out now" if s.locked_now else "")) if s.failed_24h \
        else "None in the last 24 h"
    return (f'<section class="panel" aria-labelledby="sec-h"><h2 id="sec-h">Admin access'
            f'<small><a href="/admin/system#audit">Audit log</a></small></h2><div class="body sec">'
            f'<div><h3>Signed in, last 7 days</h3>{signed}</div>'
            f'<div><h3>Failed admin logins</h3><p>{failed}</p></div>'
            f'<div><h3>Protection</h3><p class="faint">One 256-bit key over HTTPS. Five wrong tries lock an '
            f'address out for 15 minutes. Every change made here is written to the audit log.</p></div>'
            f'</div></section>')


_HOW = (
    '<details class="how"><summary>How these numbers are counted</summary><ul>'
    "<li><b>Today</b> is the Kyiv calendar day; “usually” is the average of the 7 days before it.</li>"
    "<li><b>Posts sent</b> counts each Telegram or Threads post once. Website pages are not posts.</li>"
    "<li><b>Held back</b> is a post a quality check refused to send (a wrong figure, an unsupported name, "
    "too long). That is the product protecting readers, not a failure; the reasons are in Publications.</li>"
    "<li><b>Failed to send</b> means the channel refused or timed out after every retry.</li>"
    "<li><b>Audience</b> numbers are what Telegram and Threads report in the daily snapshot. "
    "Follow clicks count people only; link previews and crawlers are left out.</li>"
    "<li>Pipeline stages, destinations and the event log are on <a href=\"/admin/system\">System health</a>.</li>"
    "</ul></details>"
)


def render_overview(brief: Brief) -> str:
    now = brief.now
    body = (
        _status(brief)
        + _todos(brief.todos)
        + f'<div class="pair">{_today(brief.output, now)}{_sent(brief.sent, now)}</div>'
        + _audience(brief.audience, brief.clicks, brief.votes_30d, now)
        + _security(brief.security, now)
        + _HOW
    )
    local = now.astimezone(KYIV)
    return page(active="overview", title="Overview", body=body, now=now,
                subtitle=f"{local:%A %d %B}. What's running, what needs you, and how the channels are growing.")


__all__ = ["day_bars", "render_overview", "sparkline"]
