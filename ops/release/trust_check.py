"""Is a path safe for root to execute from? (privileged release tooling)

    python3 -I trust_check.py [--uid 0] [--top /] [--tree] PATH...

A path is trusted when nobody but its owner (root) can change what runs:
  * every directory from the filesystem root (or --top) down to it, after
    resolving symlinks, is owned by --uid and not writable by group or others;
  * every symlink met on the way (as written, before resolving) is owned by
    --uid and sits in such a directory, so only root could have placed it;
  * the path itself is owned by --uid and not writable by group or others; a file
    must be a regular file.
With --tree, every file and directory below a directory PATH is checked as
well (no symlinks, no special files), so a helper next to a script cannot be
swapped either.

Exit 0 when every PATH is trusted; otherwise 1, one line per problem.
The root-run scripts in ops/release call this on themselves before doing
anything, so a copy run from a user-writable place (a checkout, a release, a
home directory) refuses. Standard library only.
"""
from __future__ import annotations

import argparse
import os
import stat
import sys
from pathlib import Path


def _why(st: os.stat_result, uid: int, what: str) -> str | None:
    if st.st_uid != uid:
        return f"{what} is owned by uid {st.st_uid}, not {uid}"
    if st.st_mode & 0o022:
        return f"{what} is writable by {'group' if st.st_mode & 0o020 else 'others'} (mode {stat.S_IMODE(st.st_mode):04o})"
    return None


def _chain(path: Path, top: Path) -> list[Path]:
    out = [path]
    while path != top and path != path.parent:
        path = path.parent
        out.append(path)
    if path != top:
        raise ValueError(f"{out[0]} is not below {top}")
    return out


def problems(target: str, *, uid: int = 0, top: str = "/", tree: bool = False) -> list[str]:
    top_p = Path(os.path.realpath(top))
    raw = Path(os.path.abspath(target))
    found: list[str] = []
    # 1. symlinks as written: each must be root's and live in a trusted directory
    cur = Path(raw.anchor)
    for part in raw.parts[1:]:
        cur = cur / part
        try:
            st = os.lstat(cur)
        except OSError as e:
            return [f"{cur}: {e.strerror}"]
        if stat.S_ISLNK(st.st_mode):
            if st.st_uid != uid:
                found.append(f"symlink {cur} is owned by uid {st.st_uid}, not {uid}")
            parent = Path(os.path.realpath(cur.parent))
            for d in _chain(parent, top_p) if str(parent).startswith(str(top_p)) else [parent]:
                why = _why(os.stat(d), uid, f"directory {d} (holds symlink {cur})")
                if why:
                    found.append(why)
    # 2. the resolved path and every directory above it
    real = Path(os.path.realpath(raw))
    try:
        chain = _chain(real, top_p)
    except ValueError as e:
        return found + [str(e)]
    for i, p in enumerate(chain):
        st = os.lstat(p)
        kind = "file" if i == 0 and not stat.S_ISDIR(st.st_mode) else "directory"
        if i == 0 and not (stat.S_ISREG(st.st_mode) or stat.S_ISDIR(st.st_mode)):
            found.append(f"{p} is not a regular file or directory")
        why = _why(st, uid, f"{kind} {p}")
        if why:
            found.append(why)
    # 3. everything below a directory
    if tree and real.is_dir():
        for dirpath, dirnames, filenames in os.walk(real):
            for name in sorted([*dirnames, *filenames]):
                p = Path(dirpath) / name
                st = os.lstat(p)
                if stat.S_ISLNK(st.st_mode):
                    found.append(f"{p} is a symlink (not allowed inside the tools)")
                elif not (stat.S_ISREG(st.st_mode) or stat.S_ISDIR(st.st_mode)):
                    found.append(f"{p} is not a regular file or directory")
                else:
                    why = _why(st, uid, f"{'directory' if stat.S_ISDIR(st.st_mode) else 'file'} {p}")
                    if why:
                        found.append(why)
            dirnames[:] = [d for d in dirnames if not os.path.islink(os.path.join(dirpath, d))]
    return found


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Is a path safe for root to execute from?")
    ap.add_argument("paths", nargs="+")
    ap.add_argument("--uid", type=int, default=0)
    ap.add_argument("--top", default="/")
    ap.add_argument("--tree", action="store_true")
    a = ap.parse_args(argv)
    bad = [f"UNTRUSTED {why}" for p in a.paths for why in problems(p, uid=a.uid, top=a.top, tree=a.tree)]
    for line in bad:
        print(line)
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
