"""Campaign-tagged article links for posts we publish on social platforms.

Only NEW posts carry the tags. A published Telegram or Threads post is never
edited to add them (the operator edit tool keeps the buttons a post was sent
with, see `publish/edit.py`), so historical posts stay exactly as they were.

The site measures these visits without cookies: the nightly analytics ingest
(`server/analytics`) reads `utm_source` / `utm_medium` / `utm_campaign` from the
request line of the first page view. The article page's canonical URL never
carries the parameters (Next.js builds it from the route, not the request), so
a tagged visit never creates a second indexable URL.

Tags:
    utm_source    telegram | threads   (the platform)
    utm_medium    social
    utm_campaign  en | ua               (the edition, i.e. which account posted)

No shortener and no redirect: the link points straight at the article.
"""
from __future__ import annotations

from typing import Literal
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

Platform = Literal["telegram", "threads"]

PLATFORMS: frozenset[str] = frozenset({"telegram", "threads"})
MEDIUM = "social"
EDITIONS: frozenset[str] = frozenset({"en", "ua"})


def tracked_link(url: str, platform: str, *, locale: str, campaign: bool = True) -> str:
    """`url` with utm_source/utm_medium (and, when `campaign`, utm_campaign).

    Existing query parameters are preserved in order; a parameter the URL
    already carries is never overwritten, so a link that was tagged upstream
    keeps its tags. The fragment is kept. Raises ValueError for a platform or
    edition we do not publish to, so a typo can never invent a new source.
    """
    if platform not in PLATFORMS:
        raise ValueError(f"unknown platform {platform!r}")
    if locale not in EDITIONS:
        raise ValueError(f"unknown edition {locale!r}")
    parts = urlsplit(url)
    if parts.scheme not in ("http", "https") or not parts.netloc:
        raise ValueError("tracked_link needs an absolute http(s) URL")
    query = parse_qsl(parts.query, keep_blank_values=True)
    have = {k for k, _ in query}
    tags = [("utm_source", platform), ("utm_medium", MEDIUM)]
    if campaign:
        tags.append(("utm_campaign", locale))
    query += [(k, v) for k, v in tags if k not in have]
    return urlunsplit((parts.scheme, parts.netloc, parts.path, urlencode(query), parts.fragment))


def link_variants(url: str, platform: str, *, locale: str) -> list[str]:
    """Candidate links, most informative first, ending with the plain URL.

    Threads posts have a hard length limit; the caller takes the first
    variant whose post fits, so tagging never pushes a post over the limit
    and never changes the text itself."""
    full = tracked_link(url, platform, locale=locale)
    short = tracked_link(url, platform, locale=locale, campaign=False)
    return list(dict.fromkeys([full, short, url]))


__all__ = ["EDITIONS", "MEDIUM", "PLATFORMS", "link_variants", "tracked_link"]
