"""Operator commands for the XML sitemap (cyberalertx/seo/sitemap.py).

    python -m cyberalertx.tools.sitemap status                 stored copy, age, last attempt
    python -m cyberalertx.tools.sitemap build --dry-run        build and check; store nothing
    python -m cyberalertx.tools.sitemap build                  build, check, store (replaces atomically)
    python -m cyberalertx.tools.sitemap build --allow-drop     accept an intended large drop

The API rebuilds the sitemap by itself every hour; this is for a first build
after a deploy, for checking, and for accepting an intended drop. Reads the
archive and the render cache; never renders or generates anything.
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


def main(argv: list[str] | None = None) -> int:
    from ..seo.sitemap import SitemapError, SitemapService

    ap = argparse.ArgumentParser(prog="python -m cyberalertx.tools.sitemap", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("status", help="the stored sitemap and the last build attempt")
    b = sub.add_parser("build", help="build, validate and store a new sitemap")
    b.add_argument("--dry-run", action="store_true", help="build and validate only")
    b.add_argument("--allow-drop", action="store_true", help="accept a drop larger than the threshold")
    args = ap.parse_args(argv)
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
