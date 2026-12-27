"""Have the website draw a new illustration's sizes before a reader asks (O111).

The website cuts every size from the stored source on request and keeps the
result on disk (`frontend/lib/media/variants.ts`). One size takes 0.1 to 1 s of
processor time, so the sizes pages show are requested here, one after another,
right after an image is made. Nothing depends on it: a size that was not
prepared is drawn when it is first needed.
"""
from __future__ import annotations

import logging
import os
import time
from typing import Any, Iterable
from urllib.parse import urlsplit

logger = logging.getLogger(__name__)

#: What pages show (`StoryVisual`): thumbnail, top story, article. AVIF for
#: every current browser; WebP thumbnails for phones that cannot show AVIF.
SIZES = ("preview.avif", "preview.webp", "article.avif", "og.avif")
#: The website is down or overloaded: leave it alone.
MAX_FAILURES = 3


def site() -> str:
    """The local website's address ("" when its probe is switched off)."""
    url = os.getenv("CYBERALERTX_FRONTEND_PROBE_URL", "http://127.0.0.1:3000/en").strip()
    parts = urlsplit(url)
    return f"{parts.scheme}://{parts.netloc}" if parts.scheme in ("http", "https") and parts.netloc else ""


def media_ids(assets: Iterable[Any]) -> list[str]:
    """Public ids of served illustrations, in order, each once."""
    out: dict[str, None] = {}
    for a in assets:
        if a.asset_type == "editorial_illustration" and a.status in ("validated", "published") and a.storage_key:
            out.setdefault(a.storage_key[:16])
    return list(out)


def warm(ids: Iterable[str], *, client: Any = None, pause: float = 0.0) -> dict[str, int]:
    """Request each id's page sizes once. Never raises."""
    import httpx

    base, done, failed, row = site(), 0, 0, 0
    if not base:
        return {"ready": 0, "failed": 0}
    own = client is None
    http = client or httpx.Client(timeout=20)
    try:
        for asset_id in ids:
            for size in SIZES:
                try:
                    ok = http.get(f"{base}/media/{asset_id}/{size}").status_code == 200
                except httpx.HTTPError:
                    ok = False
                done, failed, row = done + ok, failed + (not ok), 0 if ok else row + 1
                if row >= MAX_FAILURES:
                    logger.warning("media: the website does not answer; image sizes will be drawn on first request")
                    return {"ready": done, "failed": failed}
                if pause:
                    time.sleep(pause)
    finally:
        if own:
            http.close()
    return {"ready": done, "failed": failed}
