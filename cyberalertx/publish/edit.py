"""Correct an already published Telegram photo post in place (editMessageCaption).

    python -m cyberalertx.tools.publish edit-caption JOB                 dry run (default)
    python -m cyberalertx.tools.publish edit-caption JOB --apply --reason "why"

The caption is re-rendered from the story's current, approved edition (the
cached render: no AI call), exactly as a send would render it today, with the
same "Read the full analysis" button. Nothing is reposted and no job is created.

Where things live (no new store):
* the publication ledger (data/telegram_published.jsonl) proves which message
  this integration sent: fingerprint, locale, channel, message_id. An edit does
  not change that identity, so the ledger is read, never written;
* the job record carries the message id (`external_id`), and in
  `external_state` the caption and buttons that are live now (recorded at send
  time since this version; after a successful edit, the edited ones);
* the job history records every edit attempt: `edited`, `edit_unknown`
  (uncertain answer: re-running is safe, an edit sets the caption, it never
  adds a post) or `edit_failed`.
"""
from __future__ import annotations

import difflib
import hashlib
import html
import json
import re
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any, Callable, Mapping

from .format import CAPTION_LIMIT, format_problem, visible_length

EDIT_EVENTS = ("edited", "edit_unknown", "edit_failed")


@dataclass
class EditPlan:
    job_id: str
    locale: str = ""
    story_key: str = ""
    chat: str = ""
    message_id: int | None = None
    proposed_caption: str = ""
    proposed_buttons: dict[str, Any] = field(default_factory=dict)
    content_hash: str = ""
    existing_caption: str | None = None          # None = not known
    existing_buttons: dict[str, Any] | None = None
    existing_source: str = ""                    # "recorded" | "live channel page" | ""
    refusals: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    @property
    def eligible(self) -> bool:
        return not self.refusals

    @property
    def unchanged(self) -> bool:
        return (self.existing_caption is not None and self.existing_caption == self.proposed_caption
                and self.existing_buttons == self.proposed_buttons)


def ledger_records(path: Path, fingerprint: str, locale: str) -> list[dict[str, Any]]:
    """Every ledger line for this article and locale (the ledger is append-only)."""
    out: list[dict[str, Any]] = []
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except OSError:
        return out
    for line in lines:
        try:
            rec = json.loads(line)
        except ValueError:
            continue
        if isinstance(rec, dict) and rec.get("fingerprint") == fingerprint and rec.get("locale") == locale:
            out.append(rec)
    return out


def plan_edit(job: Any, *, ledger: list[dict[str, Any]], configured_chat: str,
              prepare: Callable[[], Any] | None) -> EditPlan:
    """What an edit of `job` would do, and every reason it must not be done.
    `prepare` renders the post as a send would (TelegramDestination.prepare on
    the current edition); None when the edition is not available."""
    p = EditPlan(job_id=getattr(job, "job_id", ""))
    if job is None:
        p.refusals.append("no such job")
        return p
    p.locale, p.story_key = job.locale, job.story_key
    if job.destination != "telegram":
        p.refusals.append(f"wrong destination: {job.destination} (this command edits Telegram posts only)")
        return p
    if job.status != "published":
        state = "uncertain (outcome_unknown: reconcile it first)" if job.status == "outcome_unknown" else job.status
        p.refusals.append(f"the job is not published: {state}")
    if job.phase:
        p.refusals.append(f"the job is mid-send (phase {job.phase!r}): its state is uncertain")
    ext = str(job.external_id or "")
    if not ext.isdigit():
        p.refusals.append("no Telegram message id recorded for this job"
                          + (" (it was recorded from the legacy ledger, not sent by this engine)"
                             if any(h.get("event") == "imported from ledger" for h in job.history) else ""))
    else:
        p.message_id = int(ext)
    if not job.media_url:
        p.refusals.append("the post was sent as a text message; editMessageCaption edits photo posts only")
    # Ownership and target: this integration's ledger line for exactly this message.
    mine = [r for r in ledger if p.message_id is not None and r.get("message_id") == p.message_id]
    chats = sorted({str(r.get("channel", "")) for r in mine})
    if p.message_id is not None and not mine:
        p.refusals.append(f"message {p.message_id} is not in this integration's publication ledger "
                          f"(not owned by it)")
    elif len(chats) > 1:
        p.refusals.append(f"ambiguous target: message {p.message_id} is recorded for several channels {chats}")
    elif chats:
        p.chat = chats[0]
        if configured_chat and p.chat != configured_chat:
            p.refusals.append(f"the post is in {p.chat}, but this integration now publishes {job.locale} to "
                              f"{configured_chat}")
    if len({r.get("message_id") for r in ledger}) > 1:
        p.warnings.append(f"the ledger has {len(ledger)} records for this article and locale; editing only "
                          f"message {p.message_id}")
    if job.history and job.history[-1].get("event") == "edit_unknown":
        p.warnings.append("the last edit had an uncertain outcome; repeating it is safe (it sets the caption)")
    # The caption as a send would render it now.
    if prepare is None:
        p.refusals.append("the edition is not available (not rendered, or withheld by review)")
    else:
        try:
            prepared = prepare()
        except Exception as exc:              # a gate that refuses the post refuses the edit too
            p.refusals.append(f"the current edition cannot be rendered: {exc}")
        else:
            p.proposed_caption = prepared.extra.get("caption") or prepared.text
            # A correction changes the caption, never the post's link: the
            # untagged button (as every post before campaign tagging was
            # sent), or below, the buttons this post was recorded with.
            p.proposed_buttons = dict(prepared.extra.get("plain_buttons") or prepared.extra.get("buttons") or {})
            p.content_hash = prepared.content_hash
            problem = format_problem(p.proposed_caption)
            if problem or visible_length(p.proposed_caption) > CAPTION_LIMIT:
                p.refusals.append(f"the caption breaks Telegram's limits: {problem or 'over the caption limit'}")
    state = getattr(job, "external_state", {}) or {}
    if "caption" in state:
        p.existing_caption, p.existing_source = str(state["caption"]), "recorded"
        p.existing_buttons = dict(state.get("buttons") or {})
        if p.existing_buttons and p.proposed_buttons:
            p.proposed_buttons = dict(p.existing_buttons)
    return p


def apply_edit(plan: EditPlan, job_store: Any, client: Any, now: datetime, reason: str) -> tuple[str, str]:
    """Send the edit and record it. Returns (outcome, detail); outcome is
    "edited", "unchanged", "unknown" or "rejected". Never posts anything new."""
    from .jobs import PublicationJob
    from .telegram import TelegramError

    if not plan.eligible:
        raise ValueError("refused: " + "; ".join(plan.refusals))
    if plan.unchanged:
        return "unchanged", "the live caption and buttons already match; nothing sent"
    digest = hashlib.sha256(plan.proposed_caption.encode("utf-8")).hexdigest()[:12]
    base = {"message_id": plan.message_id, "chat": plan.chat, "locale": plan.locale, "reason": reason[:200]}

    def note(event: str, **extra: Any) -> Callable[[PublicationJob], None]:
        def f(j: PublicationJob) -> None:
            j.note(now, event, **base, **extra)
        return f
    try:
        client.edit_caption(plan.chat, int(plan.message_id or 0), plan.proposed_caption,
                            reply_markup=plan.proposed_buttons or None)
        result = "edited"
    except TelegramError as exc:
        if "message is not modified" in exc.description.lower():
            result = "unchanged"                      # Telegram already shows exactly this
        elif exc.category == "unknown_outcome":       # sent, answer lost: may or may not be applied
            job_store.update(plan.job_id, note("edit_unknown", error=str(exc)[:200]), now)
            return "unknown", f"{exc} — the edit may or may not have been applied; re-running is safe"
        else:
            job_store.update(plan.job_id, note("edit_failed", error=str(exc)[:200], category=exc.category), now)
            return "rejected", str(exc)

    def done(j: PublicationJob) -> None:
        j.external_state = {**j.external_state, "caption": plan.proposed_caption,
                            "buttons": plan.proposed_buttons, "caption_edited_at": now.isoformat(timespec="seconds")}
        j.content_hash = plan.content_hash or j.content_hash
        j.note(now, "edited", **base, caption_sha=digest, **({"result": "not modified"} if result == "unchanged" else {}))
    job_store.update(plan.job_id, done, now)
    return result, (f"message {plan.message_id} in {plan.chat} edited" if result == "edited"
                    else "Telegram already showed this caption; recorded it")


# ---------------------------------------------------------------- presentation

def visible_text(caption: str) -> str:
    """The caption as a reader sees it (tags removed, entities decoded)."""
    return html.unescape(re.sub(r"<[^>]+>", "", caption or ""))


def links(caption: str) -> list[str]:
    return re.findall(r'<a href="([^"]+)"', caption or "")


def caption_diff(old: str, new: str) -> list[str]:
    a, b = visible_text(old).splitlines(), visible_text(new).splitlines()
    out = [ln for ln in difflib.unified_diff(a, b, "live", "proposed", lineterm="", n=1)]
    la, lb = links(old), links(new)
    out += [f"- link {u}" for u in la if u not in lb] + [f"+ link {u}" for u in lb if u not in la]
    return out


def button_urls(markup: Mapping[str, Any] | None) -> list[str]:
    rows = (markup or {}).get("inline_keyboard") or []
    return [f"{b.get('text', '')} -> {b.get('url', '')}" for row in rows for b in row]


def live_post(channel: str, message_id: int, fetch: Callable[[str], str]) -> tuple[str, dict[str, Any]] | None:
    """Best effort, read-only: the post's text (as HTML with links) and buttons from
    the public channel page t.me/s/<channel>/<id>. None when not public or not found."""
    if not channel.startswith("@"):
        return None
    name, page, i = channel[1:], "", -1
    # The page shows a window of about 20 posts that does not always include the one
    # asked for; `before=<id+1>` ends the window at it.
    # t.me sometimes answers with a bare contact page: one more try before giving up.
    for url in (f"https://t.me/s/{name}/{message_id}", f"https://t.me/s/{name}?before={message_id + 1}",
                f"https://t.me/s/{name}/{message_id}"):
        page = fetch(url)
        i = page.find(f'data-post="{name}/{message_id}"')
        if i >= 0:
            break
    if i < 0:
        return None
    block = page[i:]
    j = block.find('data-post="', 20)
    block = block[: j if j > 0 else len(block)]
    m = re.search(r'<div class="tgme_widget_message_text[^"]*"[^>]*>(.*?)</div>', block, re.S)
    if not m:
        return None
    text = re.sub(r"<br\s*/?>", "\n", m.group(1))
    # The page's own decoration, not part of the caption: emoji images, hashtag search links.
    text = re.sub(r'<i class="emoji"[^>]*>\s*(?:<b>)?(.*?)(?:</b>)?\s*</i>', r"\1", text, flags=re.S)
    text = re.sub(r'<a href="\?q=%23[^"]*"[^>]*>(#[^<]*)</a>', r"\1", text)
    text = re.sub(r'<a href="([^"]+)"[^>]*>', r'<a href="\1">', text)
    text = re.sub(r"<(?!/?(?:a|b|i|code)\b)[^>]+>", "", text)
    buttons = [{"text": html.unescape(re.sub(r"<[^>]+>", "", t)).strip(), "url": html.unescape(u)}
               for u, t in re.findall(r'<a class="tgme_widget_message_inline_button[^"]*"[^>]*href="([^"]+)"[^>]*>(.*?)</a>',
                                      block, re.S)]
    return text.strip(), ({"inline_keyboard": [buttons]} if buttons else {})


__all__ = ["EDIT_EVENTS", "EditPlan", "apply_edit", "button_urls", "caption_diff", "ledger_records", "live_post",
           "plan_edit", "visible_text"]
