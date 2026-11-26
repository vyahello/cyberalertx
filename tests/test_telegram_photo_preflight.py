"""Telegram photo delivery: preflight, upload fallback, diagnostics (26 Nov 2026).

Inception's photo failed three times with "Bad Request: failed to get HTTP URL
content" while the image was served to everyone else; the access log shows
Telegram's fetches never reached the origin (its successful ones do). Before
every photo send the publisher now fetches the exact URL itself; a missing,
broken or unreachable image waits without spending an attempt, and a URL
Telegram still cannot fetch is uploaded from the verified bytes in the same
attempt. No test here touches the network.
"""
from __future__ import annotations

import json
import logging
import struct
import zlib
from datetime import timedelta
from pathlib import Path
from typing import Any

import httpx
import pytest

from cyberalertx.publish import photo_check as P
from cyberalertx.publish.destinations import TelegramDestination
from cyberalertx.publish.telegram import TelegramPublisher
from tests.test_publication import BASE, NOW, _with_illustration, go, item, settings, setup, statuses

ASSET = "ab12cd34ef56ab78"
URL = f"{BASE}/media/{ASSET}/telegram.png"
JOB = "s:0001:en:telegram:initial"


def png(width: int = 1200, height: int = 675, pad: int = 64) -> bytes:
    def chunk(kind: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0))
            + chunk(b"IDAT", b"\x00" * pad) + chunk(b"IEND", b""))


def webp(body: bytes = b"VP8 " + b"\x00" * 30) -> bytes:
    return b"RIFF" + struct.pack("<I", 4 + len(body)) + b"WEBP" + body


def response(status: int = 200, body: bytes = b"", ctype: str = "image/png", **headers: str) -> httpx.Response:
    h = {"content-type": ctype, "content-length": str(len(body)), **{k.replace("_", "-"): v for k, v in headers.items()}}
    return httpx.Response(status, content=body, headers=h, request=httpx.Request("GET", URL))


def fetch_returning(resp: httpx.Response | Exception) -> Any:
    calls: list[str] = []

    def get(url: str) -> httpx.Response:
        calls.append(url)
        if isinstance(resp, Exception):
            raise resp
        return resp
    get.calls = calls  # type: ignore[attr-defined]
    return get


# ---------------------------------------------------------------- the check itself

def test_a_valid_png_passes_and_records_cache_headers() -> None:
    c = P.check_photo(URL, fetch_returning(response(body=png(), cf_cache_status="HIT", age="120",
                                                     cf_ray="a608-AMS", cache_control="public, max-age=86400")))
    assert c.ok and c.kind == "ok" and c.image_format == "png" and (c.width, c.height) == (1200, 675)
    f = c.log_fields()
    assert f["cache"] == "HIT" and f["age"] == "120" and f["cf_ray"] == "a608-AMS" and f["path"] == f"/media/{ASSET}/telegram.png"
    assert "data" not in f                                                # the bytes are never logged


def test_a_valid_webp_and_jpeg_pass() -> None:
    assert P.check_photo(URL, fetch_returning(response(body=webp(), ctype="image/webp"))).ok
    jpeg = b"\xff\xd8\xff\xe0" + b"\x00" * 40 + b"\xff\xd9"
    assert P.check_photo(URL, fetch_returning(response(body=jpeg, ctype="image/jpeg"))).image_format == "jpeg"


@pytest.mark.parametrize("status,kind", [(404, "permanent"), (403, "permanent"), (410, "permanent"),
                                         (500, "temporary"), (502, "temporary"), (503, "temporary"),
                                         (429, "temporary")])
def test_status_codes_are_classified(status: int, kind: str) -> None:
    c = P.check_photo(URL, fetch_returning(response(status, b"Not found", "text/plain")))
    assert not c.ok and c.kind == kind and c.reason == f"HTTP {status}"


@pytest.mark.parametrize("exc,reason", [(httpx.ReadTimeout("slow"), "timeout"),
                                        (httpx.ConnectTimeout("slow"), "timeout"),
                                        (httpx.ConnectError("refused"), "network error")])
def test_timeouts_and_network_errors_are_temporary(exc: Exception, reason: str) -> None:
    c = P.check_photo(URL, fetch_returning(exc))
    assert c.kind == "temporary" and c.reason.startswith(reason) and c.status is None


@pytest.mark.parametrize("body,ctype,problem", [
    (b"<html>challenge</html>", "text/html", "content type 'text/html'"),     # e.g. a CDN challenge page
    (b"", "image/png", "empty body"),
    (png()[:-12], "image/png", "corrupt PNG: truncated"),
    (b"GIF89a" + b"\x00" * 40, "image/png", "not an image"),
    (png(), "image/webp", "content type 'image/webp' but the bytes are PNG"),
    (png(9000, 2000), "image/png", "width + height over 10000"),
    (png(4000, 100), "image/png", "aspect ratio over 20"),
    (webp()[:-10], "image/webp", "corrupt WebP: truncated"),
])
def test_invalid_empty_and_corrupt_images_are_permanent(body: bytes, ctype: str, problem: str) -> None:
    c = P.check_photo(URL, fetch_returning(response(body=body, ctype=ctype)))
    assert c.kind == "permanent" and problem in c.reason, c.reason


def test_a_truncated_transfer_is_temporary_and_a_redirect_is_permanent() -> None:
    body = png()
    short = httpx.Response(200, content=body[:40], headers={"content-type": "image/png", "content-length": str(len(body))},
                           request=httpx.Request("GET", URL))
    assert P.check_photo(URL, fetch_returning(short)).kind == "temporary"
    moved = httpx.Response(302, headers={"location": "https://evil.test/x.png?token=s3cret"},
                           request=httpx.Request("GET", URL))
    c = P.check_photo(URL, fetch_returning(moved))
    assert c.kind == "permanent" and "s3cret" not in c.reason                # never a query string


def test_an_image_over_telegrams_url_limit_is_sent_by_upload() -> None:
    big = png(pad=P.URL_FETCH_LIMIT + 10)
    c = P.check_photo(URL, fetch_returning(response(body=big)))
    assert c.ok and c.upload_only


# ---------------------------------------------------------------- through the publication engine

class Telegram:
    """Bot API mock that understands JSON and multipart sendPhoto."""

    def __init__(self, script: dict[str, list[httpx.Response]] | None = None) -> None:
        self.script = script or {}
        self.calls: list[dict[str, Any]] = []
        self.next_id = 700

    def handler(self, req: httpx.Request) -> httpx.Response:
        method = req.url.path.rsplit("/", 1)[-1]
        ctype = req.headers.get("content-type", "")
        self.calls.append({"method": method, "upload": ctype.startswith("multipart/"),
                           "body": req.content if ctype.startswith("multipart/") else json.loads(req.content)})
        queue = self.script.get(method) or []
        if queue:
            return queue.pop(0)
        self.next_id += 1
        return httpx.Response(200, json={"ok": True, "result": {"message_id": self.next_id}})

    def factory(self) -> Any:
        return lambda: TelegramPublisher("123:FAKE", api_base="https://fake.invalid",
                                         client=httpx.Client(transport=httpx.MockTransport(self.handler)),
                                         max_retry_after_seconds=0)

    def photos(self) -> list[dict[str, Any]]:
        return [c for c in self.calls if c["method"] == "sendPhoto"]


def bad(desc: str, status: int = 400) -> httpx.Response:
    return httpx.Response(status, json={"ok": False, "error_code": status, "description": desc})


def engine(tmp_path: Path, fetch: Any, tg: Telegram, **s: Any) -> tuple[Any, Any, dict[str, Any]]:
    it = item(1)
    cfg = settings(**{"require_illustration": True, "channels": {"en": "@fake_en"}, **s})
    store, src, d, _ = setup(tmp_path, it, s=cfg)
    _with_illustration(src, it, ASSET)
    d["telegram"] = TelegramDestination(cfg, ledger_path=tmp_path / "ledger.jsonl", publisher_factory=tg.factory(),
                                        photo_fetch=fetch)
    return store, src, d


def photo_logs(caplog: pytest.LogCaptureFixture) -> list[dict[str, Any]]:
    return [json.loads(r.getMessage().split(" ", 2)[2]) for r in caplog.records
            if r.getMessage().startswith("telegram photo ")]


def test_preflight_ok_then_sent_by_url_with_structured_logs(tmp_path: Path, caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level(logging.INFO, logger="cyberalertx.publish.destinations")
    fetch, tg = fetch_returning(response(body=png(), cf_cache_status="MISS", cf_ray="abc-CDG")), Telegram()
    store, src, d = engine(tmp_path, fetch, tg)
    go(store, src, d)
    assert fetch.calls == [URL]                                             # the exact public URL, once
    assert [c["upload"] for c in tg.photos()] == [False] and tg.photos()[0]["body"]["photo"] == URL
    assert statuses(store)[JOB] == "published"
    logs = photo_logs(caplog)
    assert [x["stage"] for x in logs] == ["preflight", "sent"]
    pre, sent = logs
    assert pre["job_id"] == JOB and pre["story"] == "s:0001" and pre["locale"] == "en" and pre["asset"] == ASSET
    assert pre["path"] == f"/media/{ASSET}/telegram.png" and pre["status"] == 200 and pre["result"] == "ok"
    assert pre["cache"] == "MISS" and pre["cf_ray"] == "abc-CDG" and pre["bytes"] == len(png())
    assert sent["transport"] == "url" and sent["message_id"] == 701
    assert "123:FAKE" not in caplog.text                                     # never the bot token


@pytest.mark.parametrize("resp,kind", [(response(500, b"x", "text/plain"), "temporary"),
                                       (httpx.ReadTimeout("slow"), "temporary"),
                                       (response(404, b"Not found", "text/plain"), "permanent"),
                                       (response(body=b"<html/>", ctype="text/html"), "permanent")])
def test_a_failed_preflight_sends_nothing_and_spends_no_attempt(tmp_path: Path, resp: Any, kind: str,
                                                               caplog: pytest.LogCaptureFixture) -> None:
    tg = Telegram()
    store, src, d = engine(tmp_path, fetch_returning(resp), tg)
    rep = go(store, src, d)
    assert tg.calls == []                                                   # no sendPhoto, no text fallback
    j = store.get(JOB)
    assert j is not None and j.status == "retrying" and j.attempts == 0    # waiting, not a spent attempt
    assert j.history[-1]["event"] == "waiting" and f"photo preflight {kind}" in j.history[-1]["reason"]
    assert any(f"photo preflight {kind}" in x["reason"] for x in rep.deferred)
    if kind == "permanent":
        assert "OPERATOR ACTION NEEDED" in caplog.text
    # It heals: the image is served again, and the next run sends it.
    d["telegram"]._photo_fetch = fetch_returning(response(body=png()))
    go(store, src, d, now=NOW + timedelta(hours=1, minutes=1))
    assert statuses(store)[JOB] == "published" and len(tg.photos()) == 1


def test_telegram_cannot_fetch_a_verified_url_so_the_bytes_are_uploaded(tmp_path: Path,
                                                                        caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level(logging.INFO, logger="cyberalertx.publish.destinations")
    tg = Telegram({"sendPhoto": [bad("Bad Request: failed to get HTTP URL content")]})
    store, src, d = engine(tmp_path, fetch_returning(response(body=png())), tg)
    go(store, src, d)
    first, second = tg.photos()
    assert not first["upload"] and second["upload"]                         # URL refused, then the upload
    assert png() in second["body"] and b"@fake_en" in second["body"]
    j = store.get(JOB)
    assert j is not None and j.status == "published" and j.attempts == 1   # one attempt, one post
    assert [x["stage"] for x in photo_logs(caplog)] == ["preflight", "refused", "sent"]
    assert photo_logs(caplog)[1]["error_category"] == "missing_media"
    assert photo_logs(caplog)[2]["transport"] == "upload"


def test_upload_fallback_can_be_turned_off(tmp_path: Path) -> None:
    tg = Telegram({"sendPhoto": [bad("Bad Request: failed to get HTTP URL content")]})
    store, src, d = engine(tmp_path, fetch_returning(response(body=png())), tg, photo_upload_fallback=False)
    go(store, src, d)
    assert len(tg.photos()) == 1 and statuses(store)[JOB] == "retrying"


def test_both_refused_after_a_good_preflight_is_a_retry_with_history(tmp_path: Path) -> None:
    refused = "Bad Request: failed to get HTTP URL content"
    tg = Telegram({"sendPhoto": [bad(refused), bad("Bad Request: IMAGE_PROCESS_FAILED")]})
    store, src, d = engine(tmp_path, fetch_returning(response(body=png())), tg)
    rep = go(store, src, d)
    j = store.get(JOB)
    assert j is not None and j.status == "retrying" and j.attempts == 1    # a real attempt was spent
    assert j.last_error.startswith("photo refused:") and j.error_category == "temporary"
    assert [h["event"] for h in j.history][-2:] == ["claimed", "retrying"]
    assert not any(c["method"] == "sendMessage" for c in tg.calls)          # never posted without its image
    assert rep.retrying and not any(x["job_id"] == JOB for x in rep.published)


@pytest.mark.parametrize("status,state", [(500, "outcome_unknown"), (502, "retrying")])
def test_an_uncertain_or_temporary_telegram_answer_is_never_followed_by_an_upload(tmp_path: Path, status: int,
                                                                                    state: str) -> None:
    tg = Telegram({"sendPhoto": [httpx.Response(status, json={"ok": False, "description": "server error"})]})
    store, src, d = engine(tmp_path, fetch_returning(response(body=png())), tg)
    go(store, src, d)
    assert len(tg.photos()) == 1 and statuses(store)[JOB] == state          # no second send
    go(store, src, d, now=NOW + timedelta(hours=3))
    if state == "outcome_unknown":
        assert len(tg.photos()) == 1                                         # never resent until reconciled


def test_a_post_already_in_the_ledger_is_never_resent(tmp_path: Path) -> None:
    from cyberalertx.publish.ledger import PublishLedger
    tg = Telegram()
    fetch = fetch_returning(response(body=png()))
    store, src, d = engine(tmp_path, fetch, tg)
    PublishLedger(tmp_path / "ledger.jsonl").record(fingerprint=item(1).fingerprint, locale="en",
                                                    channel="@fake_en", message_id=5)
    go(store, src, d)
    assert tg.calls == [] and fetch.calls == []                             # the ledger check comes first


def test_an_oversized_image_goes_straight_to_upload(tmp_path: Path) -> None:
    tg = Telegram()
    store, src, d = engine(tmp_path, fetch_returning(response(body=png(pad=P.URL_FETCH_LIMIT + 10))), tg)
    go(store, src, d)
    assert [c["upload"] for c in tg.photos()] == [True] and statuses(store)[JOB] == "published"


def test_without_a_required_image_a_failed_preflight_sends_the_text_post(tmp_path: Path) -> None:
    tg = Telegram()
    store, src, d = engine(tmp_path, fetch_returning(response(404, b"x", "text/plain")), tg,
                           require_illustration=False)
    go(store, src, d)
    assert [c["method"] for c in tg.calls] == ["sendMessage"] and statuses(store)[JOB] == "published"


def test_preflight_can_be_turned_off(tmp_path: Path) -> None:
    fetch, tg = fetch_returning(response(500)), Telegram()
    store, src, d = engine(tmp_path, fetch, tg, photo_preflight=False)
    go(store, src, d)
    assert fetch.calls == [] and statuses(store)[JOB] == "published"
