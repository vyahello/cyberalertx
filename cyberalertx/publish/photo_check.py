"""Preflight for Telegram photos: fetch the exact public image URL first.

Telegram's `sendPhoto` with a URL makes Telegram fetch the image itself. When
that fetch fails it answers "Bad Request: failed to get HTTP URL content" and
nothing is posted. On 25 Nov 2026 Inception's photo failed that way three times
while the image was served fine to everyone else; the access log shows that
Telegram's requests for it never reached the origin (its successful fetches do,
as `TelegramBot (like TwitterBot)` from 149.154.160.0/20), so the failure was on
Telegram's path to Cloudflare, not ours (docs/publish/TELEGRAM_PHOTO_DELIVERY.md).

Before every photo send the publisher now fetches the same URL through the same
public path (Cloudflare, then the site's /media route), which

* proves the image exists and is a real, complete image Telegram accepts
  (status, content type, signature, structure, size and dimension limits);
* warms Cloudflare for this edge before Telegram asks;
* records duration and cache headers for the logs (cf-ray matches the
  access log's `ray` field);
* keeps the verified bytes, so a URL that Telegram still cannot fetch can be
  uploaded directly in the same attempt (destinations.TelegramDestination).

Failures are classified: `temporary` (network, timeout, 5xx, 429, a truncated
body) is waited out without spending a publication attempt; `permanent` (4xx,
redirect, not an image, corrupt, too large) waits too, but is logged for the
operator, because it will not heal by itself while the CDN caches the answer.
"""
from __future__ import annotations

import struct
import time
from dataclasses import dataclass, field
from typing import Any, Callable, Mapping
from urllib.parse import urlsplit

import httpx

#: Telegram limits (Bot API): a photo fetched by URL at most 5 MB, an uploaded one
#: at most 10 MB; width + height at most 10000; aspect ratio at most 20.
URL_FETCH_LIMIT = 5 * 1024 * 1024
UPLOAD_LIMIT = 10 * 1024 * 1024
_MAX_SIDES, _MAX_RATIO = 10000, 20.0

_TYPES = {"image/png": "png", "image/jpeg": "jpeg", "image/jpg": "jpeg", "image/webp": "webp"}
_CACHE_HEADERS = ("cf-cache-status", "age", "cache-control", "cf-ray", "content-length", "etag")
USER_AGENT = "cyberalertx-telegram-preflight/1.0"


@dataclass(frozen=True)
class PhotoCheck:
    ok: bool
    kind: str                       # "ok" | "temporary" | "permanent"
    reason: str                     # "" when ok
    url_path: str                   # the path only: never a query string
    status: int | None = None
    content_type: str = ""
    size: int = 0
    duration_ms: int = 0
    image_format: str = ""
    width: int = 0
    height: int = 0
    cache: Mapping[str, str] = field(default_factory=dict)
    data: bytes = field(default=b"", repr=False, compare=False)

    @property
    def upload_only(self) -> bool:
        """Too large for Telegram to fetch by URL, small enough to upload."""
        return self.ok and self.size > URL_FETCH_LIMIT

    def log_fields(self) -> dict[str, Any]:
        return {"path": self.url_path, "result": self.kind, "reason": self.reason, "status": self.status,
                "content_type": self.content_type, "bytes": self.size, "ms": self.duration_ms,
                "format": self.image_format, "width": self.width, "height": self.height,
                "cache": self.cache.get("cf-cache-status", ""), "age": self.cache.get("age", ""),
                "cf_ray": self.cache.get("cf-ray", "")}


def inspect_image(data: bytes, content_type: str) -> tuple[str, int, int, str]:
    """(format, width, height, problem). `problem` is "" for a complete image whose
    signature matches its content type and that is within Telegram's limits."""
    ct = content_type.split(";")[0].strip().lower()
    want = _TYPES.get(ct)
    if want is None:
        return "", 0, 0, f"content type '{ct or 'none'}' is not an image Telegram accepts"
    if not data:
        return want, 0, 0, "empty body"
    width = height = 0
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        fmt = "png"
        if len(data) < 33 or data[12:16] != b"IHDR":
            return fmt, 0, 0, "corrupt PNG: no IHDR header"
        width, height = struct.unpack(">II", data[16:24])
        if b"IEND" not in data[-12:]:
            return fmt, width, height, "corrupt PNG: truncated (no IEND)"
    elif data.startswith(b"\xff\xd8\xff"):
        fmt = "jpeg"
        if b"\xff\xd9" not in data[-32:]:
            return fmt, 0, 0, "corrupt JPEG: truncated (no end marker)"
    elif data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        fmt = "webp"
        declared = struct.unpack("<I", data[4:8])[0] + 8
        if declared > len(data):
            return fmt, 0, 0, f"corrupt WebP: truncated ({len(data)} of {declared} bytes)"
    else:
        return want, 0, 0, "not an image (unknown signature)"
    if fmt != want:
        return fmt, width, height, f"content type '{ct}' but the bytes are {fmt.upper()}"
    if width and height:
        if width + height > _MAX_SIDES:
            return fmt, width, height, f"{width}x{height}: width + height over {_MAX_SIDES}"
        if max(width, height) / max(1, min(width, height)) > _MAX_RATIO:
            return fmt, width, height, f"{width}x{height}: aspect ratio over {_MAX_RATIO:g}"
    if len(data) > UPLOAD_LIMIT:
        return fmt, width, height, f"{len(data)} bytes: over Telegram's {UPLOAD_LIMIT // (1024 * 1024)} MB limit"
    return fmt, width, height, ""


Fetch = Callable[[str], httpx.Response]


def http_fetcher(timeout_s: float = 20.0) -> Fetch:
    """GET through the public path. Bounded (connect 5 s, total `timeout_s`), no
    redirects (Telegram is given this URL, so it must answer directly), no
    cookies or credentials."""
    client = httpx.Client(timeout=httpx.Timeout(timeout_s, connect=5.0), follow_redirects=False,
                          headers={"User-Agent": USER_AGENT, "Accept": "image/png,image/webp,image/jpeg,image/*"})

    def get(url: str) -> httpx.Response:
        return client.get(url)
    return get


def check_photo(url: str, fetch: Fetch, *, clock: Callable[[], float] = time.monotonic) -> PhotoCheck:
    path = urlsplit(url).path
    start = clock()

    def done(kind: str, reason: str, resp: httpx.Response | None = None, **kw: Any) -> PhotoCheck:
        cache = {h: resp.headers[h] for h in _CACHE_HEADERS if resp is not None and h in resp.headers}
        return PhotoCheck(ok=kind == "ok", kind=kind, reason=reason, url_path=path,
                          status=resp.status_code if resp is not None else None,
                          content_type=resp.headers.get("content-type", "") if resp is not None else "",
                          duration_ms=int((clock() - start) * 1000), cache=cache, **kw)

    if not url.startswith("https://"):
        return done("permanent", "not a public https:// URL")
    try:
        resp = fetch(url)
    except httpx.TimeoutException as exc:
        return done("temporary", f"timeout ({type(exc).__name__})")
    except httpx.HTTPError as exc:
        return done("temporary", f"network error ({type(exc).__name__})")
    code = resp.status_code
    if code == 429 or code >= 500:
        return done("temporary", f"HTTP {code}", resp)
    if 300 <= code < 400:
        return done("permanent", f"HTTP {code} redirect to {urlsplit(resp.headers.get('location', '')).path or '?'}",
                    resp)
    if code != 200:
        return done("permanent", f"HTTP {code}", resp)
    data = resp.content
    declared = resp.headers.get("content-length")
    if declared and declared.isdigit() and "content-encoding" not in resp.headers and int(declared) != len(data):
        return done("temporary", f"truncated body ({len(data)} of {declared} bytes)", resp, size=len(data))
    fmt, w, h, problem = inspect_image(data, resp.headers.get("content-type", ""))
    if problem:
        return done("permanent", problem, resp, size=len(data), image_format=fmt, width=w, height=h)
    return done("ok", "", resp, size=len(data), image_format=fmt, width=w, height=h, data=data)


__all__ = ["PhotoCheck", "URL_FETCH_LIMIT", "UPLOAD_LIMIT", "check_photo", "http_fetcher", "inspect_image"]
