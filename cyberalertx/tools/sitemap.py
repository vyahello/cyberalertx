"""Operator commands for the XML sitemap (cyberalertx/seo/sitemap.py).

    python -m cyberalertx.tools.sitemap status                 stored copy, age, last attempt
    python -m cyberalertx.tools.sitemap build --dry-run        build and check; store nothing
    python -m cyberalertx.tools.sitemap build                  build, check, store (replaces atomically)
    python -m cyberalertx.tools.sitemap build --allow-drop     accept an intended large drop
    python -m cyberalertx.tools.sitemap verify [--site URL]    served sitemap == paginated inventory

`build` runs hourly at :20 from cyberalertx-sitemap.timer (after generate), so
a newly rendered story is listed within the hour. The API also rebuilds a copy
older than an hour when one is requested, serving the old copy meanwhile. By
hand: a first build after a deploy, checking, accepting an intended drop.
Reads the archive and the render cache; never renders or generates anything.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path


def _service() -> object:
    from ..api.app import _PostService, dedupe_stories
    from ..config import DATA_DIR
    from ..seo.sitemap import (
        Inventory, SitemapService, SitemapStore, build_inventory, locale_post, public_base_url,
    )

    svc = _PostService()
    cache = getattr(svc._generator, "_cache", None)  # noqa: SLF001

    def inventory() -> Inventory:
        if cache is None or getattr(cache, "unreadable", False):
            return Inventory(entries=[], complete=False, problems=["render cache unavailable"])
        return build_inventory(
            svc.archive.all(),
            post_for=lambda item, loc: locale_post(cache, item, loc),
            dedupe=lambda pool, loc: dedupe_stories(svc, pool, loc, {})[0],
        )

    return SitemapService(SitemapStore(Path(DATA_DIR) / "seo"), inventory, base_url=public_base_url())


def verify(api: str, site: str | None) -> int:
    """Compare the served sitemap with the API's paginated inventory, URL by URL."""
    import re

    import httpx

    from ..seo.inventory_client import InventoryFetchError, fetch_inventory

    with httpx.Client(timeout=30.0) as http:
        try:
            inv = fetch_inventory(api, http=http)
        except InventoryFetchError as exc:
            print(f"inventory refused ({exc.reason}{', temporary' if exc.temporary else ''}): {exc.detail}")
            return 1
        url = f"{site.rstrip('/')}/sitemap.xml" if site else f"{api.rstrip('/')}/seo/sitemap.xml"
        resp = http.get(url, headers={"User-Agent": "cyberalertx-sitemap-verify"})
    if resp.status_code != 200:
        print(f"{url}: HTTP {resp.status_code} {resp.headers.get('x-sitemap-error', '')}".rstrip())
        return 1
    locs = re.findall(r"<loc>([^<]+)</loc>", resp.text)
    articles = {re.sub(r"^https?://[^/]+", "", u) for u in locs if "/threat/" in u}
    wanted = inv.paths()
    missing, extra = sorted(wanted - articles), sorted(articles - wanted)
    per = {loc: sum(1 for p in articles if p.startswith(f"/{loc}/")) for loc in ("en", "ua")}
    print(json.dumps({"sitemap": url, "status": resp.headers.get("x-sitemap-status", ""),
                      "urls": len(locs), "unique": len(set(locs)), "article_urls": len(articles),
                      "per_locale": per, "inventory_stories": inv.total,
                      "inventory_paths": len(wanted), "inventory_snapshot": inv.snapshot,
                      "missing_from_sitemap": len(missing), "not_in_inventory": len(extra)}, indent=2))
    for p in (missing + extra)[:10]:
        print("  mismatch:", p)
    return 0 if not missing and not extra and len(locs) == len(set(locs)) else 1


def main(argv: list[str] | None = None) -> int:
    from ..seo.sitemap import SitemapError, SitemapService

    ap = argparse.ArgumentParser(prog="python -m cyberalertx.tools.sitemap", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("status", help="the stored sitemap and the last build attempt")
    b = sub.add_parser("build", help="build, validate and store a new sitemap")
    b.add_argument("--dry-run", action="store_true", help="build and validate only")
    b.add_argument("--allow-drop", action="store_true", help="accept a drop larger than the threshold")
    v = sub.add_parser("verify", help="check the served sitemap against the paginated inventory")
    v.add_argument("--api", default="http://127.0.0.1:8000", help="API base (default: the local API)")
    v.add_argument("--site", default=None, help="check SITE/sitemap.xml instead of the API's copy")
    args = ap.parse_args(argv)
    if args.cmd == "verify":
        return verify(args.api, args.site)
    service = _service()
    assert isinstance(service, SitemapService)
    if args.cmd == "status":
        print(json.dumps(service.status(), indent=2, sort_keys=True))
        return 0
    try:
        meta = service.build(allow_drop=args.allow_drop, dry_run=args.dry_run)
    except SitemapError as exc:
        print(f"refused ({exc.reason}): {exc}")
        print("the stored sitemap is unchanged")
        return 1
    print(("checked (not stored): " if args.dry_run else "stored: ") + json.dumps(meta, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
