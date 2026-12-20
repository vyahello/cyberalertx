"""Operator alerts (O108): the admin Overview's red items, sent on Telegram.

18-20 Dec 2026 Threads posted nothing for two days and nobody noticed until
the editor looked (O107); the Overview only helps when someone opens it. The
API now checks the same briefing every 15 minutes and sends the operator a
direct Telegram message when something is broken:

* every red to-do ("bad": posts that may not have gone out, a Threads account
  to reconnect, fetching stopped, no new articles, the website not answering,
  Threads posts stuck because the writer is not answering, ...);
* every red pulse (a part that has stopped: sources, writing, a channel
  quiet far beyond its normal gap, the website).

One message per check lists what is new. An item still open after 24 h is
sent again as a reminder; an item gone for two checks in a row is reported
as resolved (one check is not enough: a probe that flickers would otherwise
send open/resolved pairs). Yellow items stay on the Overview only.

Off unless `CYBERALERTX_ALERT_CHAT_ID` is set (the operator's own chat with
the bot). Sending uses the channel bot's token; nothing is posted to a
channel. State lives in `data/alerts_state.json`, so a restart neither
repeats nor forgets an alert.
"""
from __future__ import annotations

import contextlib
import html
import json
import logging
import os
import re
import tempfile
import threading
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Callable, Mapping, Sequence

from .readmodel import KYIV, parse_ts

logger = logging.getLogger(__name__)

CHECK_EVERY = timedelta(minutes=15)
REMIND_AFTER = timedelta(hours=24)
RESOLVED_AFTER = 2          # checks in a row without the item
STATE_FILE = "alerts_state.json"


@dataclass(frozen=True)
class Alert:
    key: str
    title: str
    detail: str
    href: str


def _key(kind: str, text: str) -> str:
    """Stable across checks: counts in a title ("3 posts ...") change, the problem does not."""
    return f"{kind}:" + re.sub(r"\d+", "#", text.strip().lower())


def current(pulses: Sequence[Any], todos: Sequence[Any]) -> list[Alert]:
    """The red items of one briefing, to-dos first (they say what to do)."""
    out = [Alert(_key("todo", t.title), t.title, t.detail, t.href) for t in todos if t.tone == "bad"]
    for p in pulses:
        if p.tone == "bad":
            out.append(Alert(_key("pulse", p.key), f"{p.label}: {p.state}", p.detail, p.href or "/admin/"))
    return out


def _span(delta: timedelta) -> str:
    h = delta.total_seconds() / 3600
    return f"{max(1, round(h * 60))} min" if h < 1 else f"{int(h)} h" if h < 48 else f"{int(h // 24)} days"


def step(state: Mapping[str, Any], alerts: Sequence[Alert], now: datetime, *, base_url: str,
         remind_after: timedelta = REMIND_AFTER) -> tuple[str, dict[str, Any]]:
    """One check: the message to send ("" = nothing) and the new state. Pure."""
    new: dict[str, Any] = {}
    opened, reminded, resolved = [], [], []
    for a in alerts:
        if a.key in new:
            continue
        prev = state.get(a.key)
        sent = parse_ts(prev.get("sent")) if prev else None
        since = (parse_ts(prev.get("since")) if prev else None) or now
        if prev is None:
            opened.append(a)
            sent = now
        elif sent is None or now - sent >= remind_after:
            reminded.append((a, since))
            sent = now
        new[a.key] = {"since": since.isoformat(), "sent": sent.isoformat(), "title": a.title, "gone": 0}
    for key, prev in state.items():
        if key in new:
            continue
        gone = int(prev.get("gone", 0)) + 1
        if gone >= RESOLVED_AFTER:
            began = parse_ts(prev.get("since"))
            resolved.append((str(prev.get("title", key)), now - began if began else None))
        else:
            new[key] = {**prev, "gone": gone}

    def link(a: Alert) -> str:
        url = base_url.rstrip("/") + a.href
        return f'<a href="{html.escape(url, quote=True)}">Open in admin</a>'
    parts: list[str] = []
    for a in opened:
        parts.append(f"🔴 <b>{html.escape(a.title)}</b>\n{html.escape(a.detail)}\n{link(a)}")
    for a, since in reminded:
        parts.append(f"🔴 <b>Still open since {since.astimezone(KYIV):%d %b %H:%M}:</b> {html.escape(a.title)}\n"
                     f"{html.escape(a.detail)}\n{link(a)}")
    for title, open_for in resolved:
        parts.append(f"✅ <b>Resolved:</b> {html.escape(title)}" + (f" (open {_span(open_for)})" if open_for else ""))
    if not parts:
        return "", new
    return "CyberAlertX\n\n" + "\n\n".join(parts), new


def read_state(path: Path) -> dict[str, Any]:
    try:
        data = json.loads(path.read_text())
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def write_state(path: Path, state: Mapping[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.")
    try:
        with os.fdopen(fd, "w") as fh:
            json.dump(state, fh, indent=1, sort_keys=True)
        os.chmod(tmp, 0o600)
        os.replace(tmp, path)
    except BaseException:
        with contextlib.suppress(OSError):
            os.unlink(tmp)
        raise


def check_once(*, briefing: Callable[[], tuple[Sequence[Any], Sequence[Any]]], send: Callable[[str], Any],
               state_path: Path, base_url: str, now: datetime | None = None) -> str:
    """Run one check. The state is saved only after a send succeeds, so a
    failed send is tried again at the next check."""
    now = now or datetime.now(timezone.utc)
    pulses, todos = briefing()
    first = not state_path.exists()
    text, new = step(read_state(state_path), current(pulses, todos), now, base_url=base_url)
    if first:      # the first check ever says hello, so the operator knows the chat is wired
        hello = ("CyberAlertX alerts are on. You will get a message here when something on the admin "
                 "Overview turns red, and again when it is resolved.")
        text = hello + ("\n\n" + text.removeprefix("CyberAlertX\n\n") if text else "")
    if text:
        send(text)
    write_state(state_path, new)
    return text


@dataclass(frozen=True)
class AlertConfig:
    chat_id: str
    bot_token: str
    api_base: str
    base_url: str

    @classmethod
    def from_env(cls) -> "AlertConfig | None":
        """None (alerts off) unless both the operator's chat id and the bot token are set."""
        from ..publish.config import build_telegram_settings
        chat = (os.getenv("CYBERALERTX_ALERT_CHAT_ID") or "").strip()
        if not chat:
            return None
        tg = build_telegram_settings()
        if not tg.bot_token:
            logger.warning("alerts: CYBERALERTX_ALERT_CHAT_ID is set but there is no Telegram bot token; alerts off")
            return None
        return cls(chat_id=chat, bot_token=tg.bot_token, api_base=tg.api_base, base_url=tg.public_base_url)


class Monitor:
    """A daemon thread that runs `check_once` every CHECK_EVERY. Never raises."""

    def __init__(self, cfg: AlertConfig, briefing: Callable[[], tuple[Sequence[Any], Sequence[Any]]],
                 state_path: Path, *, every: timedelta = CHECK_EVERY) -> None:
        self.cfg, self._briefing, self._state_path, self._every = cfg, briefing, state_path, every
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._loop, name="cyberalertx-alerts", daemon=True)

    def _send(self, text: str) -> None:
        from ..publish.telegram import TelegramPublisher
        tg = TelegramPublisher(self.cfg.bot_token, api_base=self.cfg.api_base)
        try:
            tg.send_message(self.cfg.chat_id, text, parse_mode="HTML")
        finally:
            tg.close()

    def _loop(self) -> None:
        # The first check waits a minute: the API has just started and the
        # website probe would report the frontend restarting alongside it.
        if self._stop.wait(60):
            return
        while True:
            try:
                sent = check_once(briefing=self._briefing, send=self._send, state_path=self._state_path,
                                  base_url=self.cfg.base_url)
                if sent:
                    logger.info("alerts: sent %d characters to the operator", len(sent))
            except Exception as exc:          # an alert problem must never touch the API
                msg = str(exc).replace(self.cfg.bot_token, "<bot-token>")       # never log the token
                logger.warning("alerts: check failed: %s: %s", type(exc).__name__, msg)
            if self._stop.wait(self._every.total_seconds()):
                return

    def start(self) -> "Monitor":
        self._thread.start()
        return self

    def stop(self) -> None:
        self._stop.set()


__all__ = ["Alert", "AlertConfig", "CHECK_EVERY", "Monitor", "REMIND_AFTER", "STATE_FILE", "check_once", "current",
           "read_state", "step", "write_state"]
