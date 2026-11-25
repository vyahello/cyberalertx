"""CVE record checks — which CVE IDs the site and Telegram may link.

    python -m cyberalertx.tools.cves audit              read-only: every live post's CVE IDs and their link
    python -m cyberalertx.tools.cves show [ID ...]      read-only: what data/cve_records.json says
    python -m cyberalertx.tools.cves check [--limit N] [--dry-run] [ID ...]
                                                        look IDs up at NVD / CVE.org and record the result

`check` without IDs checks what the stored articles name (the ingest cycle
does the same every run, a bounded number at a time). It only performs
read-only lookups against the public NVD and CVE.org APIs and writes only
`data/cve_records.json`; `--dry-run` writes nothing. See
`cyberalertx/intel/cve_records.py`.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any, Sequence

from ..intel import cve_records as R


def _data_dir(arg: str | None) -> Path:
    if arg:
        return Path(arg)
    from ..config import SETTINGS
    return SETTINGS.storage_path.parent


def _items(data: Path) -> list[Any]:
    from ..storage.json_store import JsonNewsStore
    path = data / "items.json"
    return JsonNewsStore(path).all() if path.exists() else []


def _posts(data: Path) -> dict[str, Any]:
    path = data / "threat_posts.json"
    if not path.exists():
        return {}
    raw = json.loads(path.read_text(encoding="utf-8"))
    return raw.get("posts", raw) if isinstance(raw, dict) else {}


def cmd_audit(data: Path) -> int:
    records = R.load_records(data / R.CVE_RECORDS)
    posts = _posts(data)
    rows = []
    for it in _items(data):
        shown: list[str] = []
        for loc in ("en", "ua"):
            p = posts.get(f"{it.fingerprint}:{loc}")
            if p:
                shown += [i for i in R.cve_ids(json.dumps(p, ensure_ascii=False)) if i not in shown]
        if not shown:
            continue
        source = f"{it.title}\n{it.raw_content or ''}"
        links = R.links_for(shown, source, records)
        in_source = set(R.cve_ids(source))
        for cid in shown:
            status = (records.get(cid) or {}).get("status", "unchecked")
            rows.append({"post": it.fingerprint, "cve": cid, "status": status,
                         "in_source": cid in in_source, "link": links.get(cid, "")})
    for r in rows:
        print(f"{r['post']}  {r['cve']:<18} {r['status']:<10} {'source' if r['in_source'] else 'NOT IN SOURCE'}  "
              f"{r['link'] or '(shown unlinked)'}")
    by: dict[str, int] = {}
    for r in rows:
        by[r["status"]] = by.get(r["status"], 0) + 1
    print(json.dumps({"posts_with_cves": len({r['post'] for r in rows}), "ids": len(rows), "by_status": by,
                      "linked": sum(1 for r in rows if r["link"]),
                      "unlinked": sum(1 for r in rows if not r["link"])}, ensure_ascii=False))
    return 0


def cmd_show(data: Path, ids: Sequence[str]) -> int:
    records = R.load_records(data / R.CVE_RECORDS)
    keys = [R.normalize(i) for i in ids] or sorted(records)
    for k in keys:
        rec = records.get(k)
        print(f"{k:<18} " + (json.dumps(rec, ensure_ascii=False) if rec else "unchecked"))
    return 0


def cmd_check(data: Path, ids: Sequence[str], limit: int, dry_run: bool) -> int:
    wanted = [R.normalize(i) for i in ids if R.CVE_RE.fullmatch(R.normalize(i))]
    if ids and len(wanted) != len(ids):
        print("not a CVE ID: " + ", ".join(i for i in ids if not R.CVE_RE.fullmatch(R.normalize(i))),
              file=sys.stderr)
        return 2
    report = R.refresh(data / R.CVE_RECORDS, wanted or R.ids_from_items(_items(data)), max_lookups=limit,
                       dry_run=dry_run)
    for cid, status in report.checked.items():
        print(f"{cid:<18} {status}")
    for cid, err in report.errors.items():
        print(f"{cid:<18} not checked: {err}")
    print(json.dumps({**report.summary(), "dry_run": dry_run}, ensure_ascii=False))
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m cyberalertx.tools.cves",
                                 description=(__doc__ or "").splitlines()[0])
    ap.add_argument("--data-dir", help="defaults to the project's data/")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("audit", help="read-only: live posts' CVE IDs, record status and link")
    sh = sub.add_parser("show", help="read-only: recorded status")
    sh.add_argument("ids", nargs="*")
    ck = sub.add_parser("check", help="look up at NVD / CVE.org and record (see --dry-run)")
    ck.add_argument("ids", nargs="*")
    ck.add_argument("--limit", type=int, default=50, help="lookups this run (default 50)")
    ck.add_argument("--dry-run", action="store_true", help="look up, print, write nothing")
    args = ap.parse_args(argv)
    data = _data_dir(args.data_dir)
    if args.cmd == "audit":
        return cmd_audit(data)
    if args.cmd == "show":
        return cmd_show(data, args.ids)
    return cmd_check(data, args.ids, args.limit, args.dry_run)


if __name__ == "__main__":
    raise SystemExit(main())
