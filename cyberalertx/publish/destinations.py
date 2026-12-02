"""Destination adapters: the small contract every publication target meets.

    prepare(job, payload) -> Prepared     build the destination's own content
                                          and media from the post payload;
                                          raises DeliveryError on bad content
    deliver(prepared, on_sending) -> Delivery
                                          execute; call `on_sending()` right
                                          before anything leaves the process
                                          (so a crash after it is treated as
                                          "may have been delivered")

Errors are `DeliveryError(category, retry_after)` with the categories the
orchestrator understands (see `RETRYABLE` / `OPERATOR`). Threads (Phase 5)
adds one more class here; nothing else needs to change.

Two destinations exist now:

* `WebsiteDestination` — the site is a read model over the API: an edition is
  live the moment it is rendered and passes review. "Publishing" it therefore
  means validating the edition, fixing its canonical URL and social card, and
  recording that delivery (content hash for update detection). No external
  call; fully idempotent.
* `TelegramDestination` — wraps the existing `TelegramPublisher`, message and
  caption renderers and Media Engine card URL. It also reads and writes the
  existing publish ledger, so the legacy `publish-telegram` command and the
  job worker can never send the same story twice to a channel.
"""
from __future__ import annotations

import hashlib
import json
import logging
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Protocol

from .config import TelegramSettings
from .format import deep_link, format_problem, notify, quality_problem, render_buttons, render_caption
from .ledger import PublishLedger
from .telegram import TelegramError
from ..media.assets import edition_illustration

logger = logging.getLogger(__name__)

#: Worth trying again later, automatically.
RETRYABLE = frozenset({"network", "rate_limit", "temporary"})
#: Needs a person: retrying cannot succeed (and auth loops get accounts banned).
OPERATOR = frozenset({"auth", "permission"})
#: Never resend automatically — reconcile first.
UNKNOWN = "unknown_outcome"
#: The job must never be sent (e.g. the article predates Telegram activation):
#: the orchestrator cancels it instead of failing or retrying.
INELIGIBLE = "ineligible"


def before_activation(settings: Any, published_at: Any) -> bool:
    """True when the article was published before Telegram was activated."""
    cutoff = getattr(settings, "activated_at", None)
    if cutoff is None or not published_at:
        return False
    if isinstance(published_at, str):
        try:
            published_at = datetime.fromisoformat(published_at.replace("Z", "+00:00"))
        except ValueError:
            return False
    if published_at.tzinfo is None:
        published_at = published_at.replace(tzinfo=timezone.utc)
    return bool(published_at < cutoff)
#: Not ready yet (e.g. the story's illustration is still being rendered):
#: deferred without spending an attempt; expires with the publication window.
WAITING = "waiting"


class DeliveryError(RuntimeError):
    def __init__(self, message: str, *, category: str, retry_after: float = 0.0) -> None:
        super().__init__(message)
        self.category = category
        self.retry_after = retry_after


@dataclass
class Prepared:
    destination: str
    locale: str
    target: str                     # chat id, or "site"
    url: str                        # canonical article URL
    text: str = ""
    media_url: str = ""
    content_hash: str = ""
    members: list[str] = field(default_factory=list)   # fingerprints of the story
    extra: dict[str, Any] = field(default_factory=dict)

    def preview(self) -> dict[str, Any]:
        return {"destination": self.destination, "locale": self.locale, "target": self.target,
                "url": self.url, "media_url": self.media_url, "content_hash": self.content_hash,
                "text": self.text, **self.extra}


@dataclass
class Delivery:
    external_id: str
    url: str
    media_url: str = ""
    content_hash: str = ""
    note: str = ""
    #: Merged into the job's `external_state` (Telegram: the caption and buttons sent).
    state: dict[str, Any] = field(default_factory=dict)


class Destination(Protocol):
    name: str

    def enabled(self, locale: str) -> bool: ...
    def prepare(self, job: Any, payload: dict[str, Any]) -> Prepared: ...
    def deliver(self, prepared: Prepared, on_sending: Callable[[], None]) -> Delivery: ...


# ---------------------------------------------------------------- shared

def edition_hash(payload: dict[str, Any], locale: str) -> str:
    """Hash of what a reader sees in one edition (text + severity + card art)."""
    content = (payload.get("translations") or {}).get(locale) or {}
    blob = {"content": content, "level": payload.get("threat_level"),
            "art": edition_illustration(payload, locale).get("asset_id", "")}
    return hashlib.sha256(json.dumps(blob, sort_keys=True, ensure_ascii=False).encode()).hexdigest()[:16]


def card_for(payload: dict[str, Any], locale: str, variant: str) -> str:
    """The edition's Media Engine card URL (versioned), or "" without one."""
    from ..media.cards import card_inputs, card_url, content_hash

    inputs = card_inputs(payload, locale)
    return card_url(locale, str(payload["id"]), variant, "png", content_hash(inputs)) if inputs else ""


def _required_text(payload: dict[str, Any], locale: str) -> dict[str, Any]:
    c = (payload.get("translations") or {}).get(locale) or {}
    if not str(c.get("title") or "").strip():
        raise DeliveryError(f"no {locale} title", category="invalid_content")
    if not (str(c.get("plain_summary") or "").strip() or str(c.get("short_summary") or "").strip()):
        raise DeliveryError(f"no {locale} summary", category="invalid_content")
    return c


# ---------------------------------------------------------------- website

class WebsiteDestination:
    name = "website"

    def __init__(self, base_url: str) -> None:
        self.base_url = base_url.rstrip("/")

    def enabled(self, locale: str) -> bool:
        return locale in ("en", "ua")

    def prepare(self, job: Any, payload: dict[str, Any]) -> Prepared:
        _required_text(payload, job.locale)
        if job.locale not in (payload.get("available_locales") or [job.locale]):
            raise DeliveryError(f"edition {job.locale} not available", category="invalid_content")
        return Prepared(
            destination="website", locale=job.locale, target="site",
            url=deep_link(self.base_url, job.locale, str(payload["id"])),
            media_url=card_for(payload, job.locale, "og"),
            content_hash=edition_hash(payload, job.locale),
            extra={"source": payload.get("source", ""), "source_url": payload.get("source_url", "")},
        )

    def deliver(self, prepared: Prepared, on_sending: Callable[[], None]) -> Delivery:
        # Nothing leaves the process: the API already serves this edition.
        fingerprint = prepared.url.rsplit("/", 1)[-1]
        return Delivery(external_id=fingerprint, url=prepared.url, media_url=prepared.media_url,
                        content_hash=prepared.content_hash)


# ---------------------------------------------------------------- telegram

_UPDATE_PREFIX = {"en": "🔄 <b>Update</b>", "ua": "🔄 <b>Оновлення</b>"}


def _log_photo(stage: str, prepared: Prepared, **fields: Any) -> None:
    """One structured line per photo step (preflight, sent, refused): job,
    story, locale, asset and the step's facts. Never a token or a query string."""
    rec = {"stage": stage, "job_id": prepared.extra.get("job_id", ""), "story": prepared.extra.get("story_key", ""),
           "locale": prepared.locale, "asset": prepared.extra.get("asset_id", ""), **fields}
    logger.info("telegram photo %s", json.dumps(rec, ensure_ascii=False, sort_keys=True))


class TelegramDestination:
    name = "telegram"

    def __init__(self, settings: TelegramSettings, *, ledger_path: Path,
                 publisher_factory: Callable[[], Any] | None = None,
                 photo_fetch: Callable[[str], Any] | None = None) -> None:
        self.settings = settings
        self.ledger_path = Path(ledger_path)
        self._factory = publisher_factory
        self._publisher: Any = None
        # The photo preflight's GET (publish/photo_check.py). None = no
        # preflight (the publisher wires the real one when enabled).
        self._photo_fetch = photo_fetch if settings.photo_preflight else None

    def enabled(self, locale: str) -> bool:
        return bool(self.settings.chat_id_for(locale))

    def _client(self) -> Any:
        if self._publisher is None:
            if self._factory is not None:
                self._publisher = self._factory()
            else:
                from .telegram import TelegramPublisher
                if not self.settings.bot_token:
                    raise DeliveryError("no bot token configured", category="auth")
                # No inline sleeping on 429: the job is rescheduled instead.
                self._publisher = TelegramPublisher(self.settings.bot_token, api_base=self.settings.api_base,
                                                    timeout_seconds=self.settings.request_timeout_seconds,
                                                    max_retry_after_seconds=0)
        return self._publisher

    def close(self) -> None:
        if self._publisher is not None and hasattr(self._publisher, "close"):
            self._publisher.close()
        self._publisher = None

    def prepare(self, job: Any, payload: dict[str, Any]) -> Prepared:
        chat = self.settings.chat_id_for(job.locale)
        if not chat:
            raise DeliveryError(f"no Telegram channel for {job.locale}", category="permission")
        # Last guard before anything is sent: never an article from before activation.
        if job.publication_type == "initial" and before_activation(
                self.settings, getattr(job, "article_published_at", "") or payload.get("published_at")):
            raise DeliveryError("article published before Telegram activation", category=INELIGIBLE)
        _required_text(payload, job.locale)
        problem = quality_problem(payload, locale=job.locale)
        if problem:
            raise DeliveryError(f"quality gate: {problem}", category="invalid_content")
        base = self.settings.public_base_url
        illustration = edition_illustration(payload, job.locale).get("asset_id", "")
        if self.settings.require_illustration and not illustration:
            raise DeliveryError("waiting for the story's illustration", category=WAITING)
        try:
            # The canonical illustration — the same asset the website shows —
            # as its 1200x675 Telegram derivative. Else (only when the
            # requirement is off) the branded card, if enabled.
            if illustration:
                photo = f"{base}/media/{illustration}/telegram.png"
            else:
                photo = card_for(payload, job.locale, "telegram") if self.settings.attach_images else ""
            # An update marker counts towards the caption limit, so it is
            # passed in rather than prepended afterwards.
            prefix = _UPDATE_PREFIX.get(job.locale, _UPDATE_PREFIX["en"]) \
                if job.publication_type == "breaking_update" else ""
            # Photo caption and text fallback are the same post.
            text = render_caption(payload, locale=job.locale, base_url=base, prefix=prefix)
            caption = text if photo else ""
            buttons = render_buttons(payload, locale=job.locale, base_url=base)
            plain_buttons = render_buttons(payload, locale=job.locale, base_url=base, track=False)
        except (KeyError, ValueError) as exc:
            raise DeliveryError(f"format failed: {exc}", category="invalid_content") from exc
        problem = format_problem(caption or text)
        if problem:
            raise DeliveryError(f"format check: {problem}", category="invalid_content")
        return Prepared(
            destination="telegram", locale=job.locale, target=chat,
            url=deep_link(base, job.locale, str(payload["id"])), text=text, media_url=photo,
            content_hash=edition_hash(payload, job.locale),
            members=list(payload.get("_story_members") or [payload["id"]]),
            extra={"caption": caption, "buttons": buttons, "plain_buttons": plain_buttons,
                   "silent": not notify(payload),
                   "publication_type": job.publication_type,
                   "photo_required": bool(self.settings.require_illustration),
                   "job_id": str(getattr(job, "job_id", "")), "story_key": str(getattr(job, "story_key", "")),
                   "asset_id": illustration},
        )

    def _preflight(self, prepared: Prepared) -> Any:
        """The photo preflight for this send, logged; None when it is off."""
        if self._photo_fetch is None:
            return None
        from .photo_check import check_photo
        check = check_photo(prepared.media_url, self._photo_fetch)
        _log_photo("preflight", prepared, **check.log_fields())
        if check.kind == "permanent":
            logger.error("OPERATOR ACTION NEEDED: telegram photo %s is unusable (%s) for %s",
                         check.url_path, check.reason, prepared.extra.get("job_id", ""))
        return check

    def _send_photo(self, client: Any, prepared: Prepared, check: Any, silent: bool,
                    photo_required: bool) -> tuple[int | None, str]:
        """sendPhoto by URL; when Telegram cannot fetch a URL the preflight just
        verified, upload those bytes in the same attempt (a refused photo posted
        nothing, so this cannot duplicate). Returns (message id or None, media)."""
        caption, buttons = prepared.extra["caption"], prepared.extra.get("buttons")
        upload = check is not None and check.ok and bool(check.data) and self.settings.photo_upload_fallback

        def by_upload() -> int:
            return int(client.send_photo_file(prepared.target, check.data, caption,
                                              filename=f"{prepared.extra.get('asset_id') or 'photo'}.{check.image_format}",
                                              content_type=check.content_type.split(";")[0] or "image/png",
                                              disable_notification=silent, reply_markup=buttons))
        error: TelegramError | None = None
        transport = "upload" if upload and check.upload_only else "url"
        try:
            if transport == "upload":
                message_id = by_upload()
            else:
                message_id = client.send_photo(prepared.target, prepared.media_url, caption,
                                               disable_notification=silent, reply_markup=buttons)
            _log_photo("sent", prepared, transport=transport, message_id=message_id)
            return message_id, prepared.media_url
        except TelegramError as exc:
            error = exc
        _log_photo("refused", prepared, transport=transport, error_category=error.category,
                   error=error.description[:160])
        if error.category not in ("missing_media", "invalid_content"):
            raise DeliveryError(str(error), category=error.category, retry_after=error.retry_after) from error
        if error.category == "missing_media" and upload and transport == "url":
            try:
                message_id = by_upload()
                _log_photo("sent", prepared, transport="upload", message_id=message_id)
                return message_id, prepared.media_url
            except TelegramError as exc:
                _log_photo("refused", prepared, transport="upload", error_category=exc.category,
                           error=exc.description[:160])
                if exc.category not in ("missing_media", "invalid_content"):
                    raise DeliveryError(str(exc), category=exc.category, retry_after=exc.retry_after) from exc
                error = exc
        if photo_required:
            # Nothing was posted; retry later rather than post without the image.
            raise DeliveryError(f"photo refused: {error}", category="temporary") from error
        # Telegram refused the photo itself — nothing was posted, so the
        # text post is a safe fallback (never after an unknown outcome).
        logger.warning("sendPhoto refused (%s) — falling back to text", error)
        return None, ""

    def _already_sent(self, prepared: Prepared) -> bool:
        ledger = PublishLedger(self.ledger_path)          # fresh read: another process may have sent it
        return any(ledger.is_published(fp, prepared.locale) for fp in prepared.members)

    def deliver(self, prepared: Prepared, on_sending: Callable[[], None]) -> Delivery:
        initial = prepared.extra.get("publication_type", "initial") == "initial"
        if initial and self._already_sent(prepared):
            return Delivery(external_id="", url=prepared.url, note="already in the publish ledger; not resent")
        client = self._client()
        silent = bool(prepared.extra.get("silent"))
        message_id: int | None = None
        media_used = ""
        photo_required = bool(prepared.extra.get("photo_required"))
        if prepared.media_url and prepared.extra.get("caption"):
            check = self._preflight(prepared)
            if check is not None and not check.ok:
                if photo_required:
                    # Nothing was sent: wait (no attempt spent) and look again next run.
                    raise DeliveryError(f"photo preflight {check.kind}: {check.reason}", category=WAITING,
                                        retry_after=1200 if check.kind == "temporary" else 3600)
                logger.warning("photo preflight failed (%s) — sending text", check.reason)
            else:
                on_sending()
                message_id, media_used = self._send_photo(client, prepared, check, silent, photo_required)
        if message_id is None:
            on_sending()
            try:
                # The photo-less fallback: no link preview (the button carries
                # the article link), so the post never shows a second image.
                message_id = client.send_message(prepared.target, prepared.text, preview_url=None,
                                                 disable_notification=silent,
                                                 reply_markup=prepared.extra.get("buttons"))
            except TelegramError as exc:
                raise DeliveryError(str(exc), category=exc.category, retry_after=exc.retry_after) from exc
        PublishLedger(self.ledger_path).record(fingerprint=prepared.url.rsplit("/", 1)[-1],
                                               locale=prepared.locale, channel=prepared.target,
                                               message_id=message_id)
        # What is live now, for a later edit-caption (publish/edit.py): the exact
        # caption (or text) and inline keyboard this message was sent with.
        sent = (prepared.extra.get("caption") or prepared.text) if media_used else prepared.text
        return Delivery(external_id=str(message_id), url=prepared.url, media_url=media_used,
                        content_hash=prepared.content_hash,
                        state={"caption": sent, "buttons": prepared.extra.get("buttons") or {}})


__all__ = ["DeliveryError", "Delivery", "Destination", "INELIGIBLE", "OPERATOR", "before_activation", "Prepared", "RETRYABLE",
           "TelegramDestination", "UNKNOWN", "WAITING", "WebsiteDestination", "card_for", "edition_hash"]
