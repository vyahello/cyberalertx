"""Who fetched a media file, and when — read-only access-log correlation.

    python -m cyberalertx.tools.media_fetches --job JOB_ID [--window 300]
    python -m cyberalertx.tools.media_fetches --path /media/<asset>/telegram.png
    python -m cyberalertx.tools.media_fetches --asset <asset id>

For a Telegram job, lists every /media request within `--window` seconds of
each of the job's send attempts (from its history), and who made it:
`telegram` (TelegramBot user agent or Telegram's address ranges), `preflight`
(our own check before sendPhoto), `meta` (Threads/Facebook), `other`. A failed
"failed to get HTTP URL content" attempt with no `telegram` request means
Telegram's fetch never reached the origin (blocked or answered upstream).

Reads the site's JSON access log (default `/var/log/nginx/cyberalertx-access.jsonl`
and its rotations, including .gz; `--log` or CYBERALERTX_NGINX_ACCESS_LOG
override); the reading user needs group `adm` (docs/publish/TELEGRAM_PHOTO_DELIVERY.md).
Writes nothing.
"""
from __future__ import annotations

import argparse
import glob
import gzip
import ipaddress
import json
import os
import sys
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Iterator, Sequence

DEFAULT_LOG = "/var/log/nginx/cyberalertx-access.jsonl"
#: Telegram's published address ranges (core.telegram.org/resources/cidr.txt).
TELEGRAM_NETS = [ipaddress.ip_network(n) for n in (
    "91.108.4.0/22", "91.108.8.0/22", "91.108.12.0/22", "91.108.16.0/22", "91.108.20.0/22", "91.108.56.0/22",
    "95.161.64.0/20", "149.154.160.0/20", "185.76.151.0/24", "2001:67c:4e8::/48", "2001:b28:f23c::/48",
    "2001:b28:f23d::/48", "2001:b28:f23f::/48", "2a0a:f280::/32")]
_ATTEMPT_EVENTS = ("claimed", "retrying", "failed", "published", "waiting")


def who(rec: dict[str, Any]) -> str:
    ua = rec.get("ua", "") or ""
    if "TelegramBot" in ua:
        return "telegram"
    if "cyberalertx-telegram-preflight" in ua:
        return "preflight"
    if "facebookexternalhit" in ua or "meta-externalagent" in ua:
        return "meta"
    try:
        ip = ipaddress.ip_address(rec.get("ip", ""))
        if any(ip in n for n in TELEGRAM_NETS):
            return "telegram"
    except ValueError:
        pass
    return "other"


def log_files(base: str) -> list[str]:
    return sorted(glob.glob(base + "*"), key=lambda p: os.path.getmtime(p))


def records(files: Sequence[str]) -> Iterator[dict[str, Any]]:
    for f in files:
        opener: Any = gzip.open if f.endswith(".gz") else open
        try:
            with opener(f, "rt", encoding="utf-8", errors="replace") as fh:
                for line in fh:
                    if "/media/" not in line:
                        continue
                    try:
                        yield json.loads(line)
                    except ValueError:
                        continue
        except PermissionError:
            print(f"cannot read {f}: the user needs group adm (see the module docstring)", file=sys.stderr)


def _row(rec: dict[str, Any]) -> str:
    return (f"{rec.get('t', '')}  {who(rec):9} {rec.get('st', ''):>3} {rec.get('bs', ''):>8}B "
            f"rt={rec.get('rt', '')}s ray={rec.get('ray', '')} ip={rec.get('ip', '')} {rec.get('u', '')}")


def main(argv: Sequence[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m cyberalertx.tools.media_fetches",
                                 description=(__doc__ or "").splitlines()[0])
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--job", help="a Telegram job id: requests around each of its attempts")
    g.add_argument("--path", help="a /media path")
    g.add_argument("--asset", help="a 16-hex asset id (every variant)")
    ap.add_argument("--window", type=int, default=300, help="seconds around each attempt (default 300)")
    ap.add_argument("--log", default=os.getenv("CYBERALERTX_NGINX_ACCESS_LOG") or DEFAULT_LOG)
    ap.add_argument("--jobs", default="", help="job store (default: the project's data/publish_jobs.json)")
    args = ap.parse_args(argv)
    files = log_files(args.log)
    if not files:
        print(f"no access log at {args.log}*", file=sys.stderr)
        return 1
    if args.path or args.asset:
        needle = args.path or f"/media/{args.asset}/"
        n = 0
        for rec in records(files):
            if needle in rec.get("u", ""):
                print(_row(rec))
                n += 1
        print(f"{n} request(s)")
        return 0
    from ..publish.jobs import JobStore
    if args.jobs:
        store = JobStore(Path(args.jobs))
    else:
        from ..config import DATA_DIR
        store = JobStore(DATA_DIR / "publish_jobs.json")
    job = store.get(args.job)
    if job is None:
        print(f"no job {args.job}", file=sys.stderr)
        return 1
    attempts = [(datetime.fromisoformat(h["at"]), h["event"]) for h in job.history if h.get("event") in _ATTEMPT_EVENTS]
    if not attempts:
        print("the job has no attempts in its history")
        return 0
    w = timedelta(seconds=args.window)
    recs = [r for r in records(files)]
    for at, event in attempts:
        near = [r for r in recs if abs(datetime.fromisoformat(r["t"]) - at) <= w]
        tg = [r for r in near if who(r) == "telegram"]
        print(f"\n{at.isoformat()}  {event}: {len(near)} /media request(s) within {args.window}s, "
              f"{len(tg)} from Telegram")
        for r in near:
            if who(r) in ("telegram", "preflight") or "/telegram." in r.get("u", ""):
                print("   " + _row(r))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
