"""Daily audience snapshot of the Telegram channels and Threads accounts.

    python -m cyberalertx.tools.channel_snapshot            take today's snapshot (idempotent)
    python -m cyberalertx.tools.channel_snapshot --show     print stored records, fetch nothing
    python -m cyberalertx.tools.channel_snapshot --force    re-read today's even if recorded

Normally run by the daily Threads token maintenance timer. Read only; never
prints tokens. See cyberalertx/metrics/channels.py.
"""
from __future__ import annotations

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path


def main(argv: list[str] | None = None) -> int:
    from ..config import DATA_DIR
    from ..metrics.channels import SnapshotStore, snapshot_from_env, summarize

    ap = argparse.ArgumentParser(prog="python -m cyberalertx.tools.channel_snapshot", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--show", action="store_true", help="print the stored records and exit")
    ap.add_argument("--days", type=int, default=7, help="with --show: how many recent days")
    ap.add_argument("--force", action="store_true", help="re-read today's metrics even if recorded")
    args = ap.parse_args(argv)
    if args.show:
        data = SnapshotStore(Path(DATA_DIR) / "metrics").read()
        recs = sorted(data["records"].values(), key=lambda r: (r["date"], r["platform"], r["edition"]))
        days = sorted({r["date"] for r in recs})[-max(args.days, 1):]
        print(json.dumps([r for r in recs if r["date"] in days], indent=1, ensure_ascii=False))
        return 0
    records = snapshot_from_env(Path(DATA_DIR), datetime.now(timezone.utc), force=args.force)
    for line in summarize(records):
        print(line)
    return 0 if all(r.get("status") == "ok" for r in records) else 1


if __name__ == "__main__":
    raise SystemExit(main())
