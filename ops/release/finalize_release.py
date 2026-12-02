"""Finalize an immutable CyberAlertX release, and check one before it is switched.

    python3 -I finalize_release.py finalize <release_dir> --app-home <APP_HOME> --commit <sha> [--ci "<url> success"]
    python3 -I finalize_release.py check    <release_dir> --data <APP_HOME>/data
    python3 -I finalize_release.py sanitize <release_dir>

Why (O80, 2 Dec 2026). A release is built and then exercised on staging: the
staging API serves a *copy* of the data, and `next start` writes Next.js's
runtime caches inside the release:

  frontend/.next/server/route-cache/   ISR responses (HTML, RSC, route bodies) that
                                       `next start` renders at run time (Next >= 15.5.29);
                                       they are read BEFORE the build's own prerendered pages
  frontend/.next/cache/fetch-cache/    the runtime fetch() data cache, keyed on the
                                       staging API URL

On 2 Dec the staging snapshot drew two DWP images that production had not drawn
yet; staging pages naming them were kept in route-cache, shipped with the
release, and production served them (broken images) until they revalidated.

Only those two directories are runtime caches. Everything else under
`frontend/.next` is build output that production needs (prerendered seeds in
server/app, chunks, manifests, static assets) or a compiler cache
(cache/webpack, cache/swc) that holds no staging data; none of it is removed.
`data` is a symlink to the persistent data and is only ever re-pointed, never
followed for writing.

finalize  (the last step of building a release; docs/operations/OPERATIONS.md §3)
  1. refuses the active release and a release with running processes inside it
     (staging must be stopped first, or it keeps writing caches);
  2. removes RELEASE first, so an interrupted or failed run leaves a release that
     release_switch.sh refuses;
  3. removes the two runtime caches;
  4. points `data` at <APP_HOME>/data (a symlink swap; a real directory is refused);
  5. runs `check` against the production data; any failure stops here;
  6. write-protects the code, writes RELEASE, runs verify_release.py.
  Re-running it on the same release gives the same result (created_utc is kept).

check  (read-only; release_switch.sh runs it in its preflight, for forward
switches and rollbacks alike)
  * staging references: an HTTP(S) URL or host:port on a loopback address with a
    staging port (8190 API, 3190 site, 3191 staging proxy), or a path under
    <APP_ROOT>/staging/. Nothing else is rejected: source URLs, t.me and Threads
    links, and the production API default (localhost:8000) are ordinary content.
  * illustration references (/media/<id>/...): each id must be one production can
    serve, by the same rule as MediaStore.open_file (an editorial illustration,
    status validated/published/superseded, current or previous file present).
    An id production knows but cannot serve right now (its record is pending or
    failed) is reported and allowed: the media pipeline redraws it and the page
    revalidates (60-300 s), as for any cached page. An id production has never
    recorded is a staging leak and fails the check.
  Prints file and reference only, never surrounding content.

sanitize  removes the two runtime caches from a release that is not active
(e.g. before switching back to an old release whose caches the check refused).

Source of truth: this file. Host copy: $OPS_TOOLS/finalize_release.py.
Standard library only, like verify_release.py.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import stat
import subprocess
import sys
from dataclasses import dataclass, field
from pathlib import Path

# The runtime caches, relative to the release. Exact paths: never "anything named cache".
RUNTIME_CACHES = ("frontend/.next/server/route-cache", "frontend/.next/cache/fetch-cache")
# What `check` reads: everything Next serves or reads at run time, including the runtime caches
# when a release still has them (no node_modules, no compiler caches).
SCAN_ROOTS = ("frontend/.next/server", "frontend/.next/static", "frontend/.next/cache/fetch-cache")
SCAN_TOP_FILES = ("frontend/.env.production",)
STAGING_PORTS = (8190, 3190, 3191)
PROTECTED = ("cyberalertx", "frontend/app", "frontend/lib")
SERVABLE = ("validated", "published", "superseded")
MEDIA_REF = re.compile(rb"(?:/|\\/|\\u002[fF])media(?:/|\\/|\\u002[fF])([0-9a-f]{16,64})(?:/|\\/|\\u002[fF])")
RELEASE_ID = re.compile(r"^[0-9]{8}-[0-9]{4}-[0-9a-f]{7}$")
MAX_REPORT = 25


class FinalizeError(Exception):
    """A refusal: the release is left without RELEASE (or untouched, for `check`)."""


def _read_regular(path: Path) -> bytes | None:
    """Bytes of a regular file, or None. Root runs `check` from release_switch.sh over trees
    another account owns: never follow a symlink swapped in after the walk, never block on a FIFO."""
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | getattr(os, "O_CLOEXEC", 0))
    except OSError:
        return None
    try:
        if not stat.S_ISREG(os.fstat(fd).st_mode):
            return None
        chunks = []
        while chunk := os.read(fd, 1 << 20):
            chunks.append(chunk)
        return b"".join(chunks)
    finally:
        os.close(fd)


def staging_pattern(ports: tuple[int, ...], staging_dir: Path | None) -> re.Pattern[bytes]:
    hosts = rb"(?:127\.0\.0\.1|localhost|0\.0\.0\.0|\[::1\])"
    port = b"(?:" + b"|".join(str(p).encode() for p in ports) + b")"
    parts = [rb"(?:https?:)?(?://)?" + hosts + rb":" + port + rb"(?![0-9])"]
    if staging_dir is not None:
        parts.append(re.escape(str(staging_dir).rstrip("/").encode() + b"/"))
    return re.compile(b"|".join(parts))


# ---------------------------------------------------------------- production media store (read-only)
@dataclass
class MediaIndex:
    servable: set[str] = field(default_factory=set)      # full storage keys open_file would serve
    known: set[str] = field(default_factory=set)         # every storage key production has recorded
    loaded: bool = False

    def classify(self, asset_id: str) -> str:
        if any(k.startswith(asset_id) for k in self.servable):
            return "ok"
        if any(k.startswith(asset_id) for k in self.known):
            return "pending"
        return "unknown"


def load_media(data_dir: Path | None) -> MediaIndex:
    """The production media store as MediaStore.open_file sees it (cyberalertx/media/assets.py)."""
    idx = MediaIndex()
    if data_dir is None:
        return idx
    path = data_dir / "media" / "assets.json"
    body = _read_regular(path)
    if body is None:
        return idx
    try:
        raw = json.loads(body.decode("utf-8"))
    except (UnicodeDecodeError, ValueError):
        raise FinalizeError(f"{path} is not a readable media store") from None
    records = raw.get("assets", raw) if isinstance(raw, dict) else {}
    files = data_dir / "media" / "files"
    for rec in (records.values() if isinstance(records, dict) else []):
        if not isinstance(rec, dict) or rec.get("asset_type") != "editorial_illustration":
            continue
        keys = [k for k in [rec.get("storage_key"), *(rec.get("previous_storage_keys") or [])] if isinstance(k, str) and k]
        idx.known.update(keys)
        if rec.get("status") in SERVABLE:
            # open_file serves the first matching key of the first servable record; a key
            # whose file is gone is not servable.
            idx.servable.update(k for k in keys if re.fullmatch(r"[0-9a-f]{64}(\.[a-z]+)?", k) and (files / k).is_file())
    idx.loaded = True
    return idx


# ---------------------------------------------------------------- check
@dataclass
class Report:
    files: int = 0
    media_ids: set[str] = field(default_factory=set)
    staging: list[tuple[str, str]] = field(default_factory=list)
    unknown_media: list[tuple[str, str, bool]] = field(default_factory=list)
    pending_media: list[tuple[str, str]] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not self.staging and not self.unknown_media


def _scan_files(release: Path) -> list[Path]:
    out: list[Path] = []
    for root in SCAN_ROOTS:
        base = release / root
        if not base.is_dir() or base.is_symlink():
            continue
        for dirpath, dirnames, filenames in os.walk(base):
            dirnames[:] = sorted(d for d in dirnames if not os.path.islink(os.path.join(dirpath, d)))
            out.extend(Path(dirpath) / f for f in sorted(filenames))
    out.extend(release / f for f in SCAN_TOP_FILES if (release / f).is_file())
    return [p for p in out if p.is_file() and not p.is_symlink()]


def check(release: Path, data_dir: Path | None, *, staging_dir: Path | None = None,
          staging_data: Path | None = None, ports: tuple[int, ...] = STAGING_PORTS) -> Report:
    rep = Report()
    pat = staging_pattern(ports, staging_dir)
    refs: dict[str, str] = {}                       # media id -> first file naming it
    for p in _scan_files(release):
        rep.files += 1
        rel = str(p.relative_to(release))
        data = _read_regular(p)
        if data is None:
            continue
        seen: set[bytes] = set()
        for m in pat.finditer(data):
            if m.group(0) not in seen:
                seen.add(m.group(0))
                rep.staging.append((rel, m.group(0).decode("utf-8", "replace")))
        for m in MEDIA_REF.finditer(data):
            refs.setdefault(m.group(1).decode(), rel)
    rep.media_ids = set(refs)
    if refs:
        prod = load_media(data_dir)
        if not prod.loaded:
            raise FinalizeError(f"{len(refs)} illustration reference(s) but no production media store at "
                                f"{data_dir}/media/assets.json to check them against")
        stg = load_media(staging_data) if staging_data else MediaIndex()
        for aid, rel in sorted(refs.items()):
            kind = prod.classify(aid)
            if kind == "unknown":
                rep.unknown_media.append((rel, aid, stg.classify(aid) != "unknown"))
            elif kind == "pending":
                rep.pending_media.append((rel, aid))
    return rep


def print_report(rep: Report, release: Path) -> None:
    print(f"reference check {release.name}: {rep.files} files, {len(rep.media_ids)} illustration ids, "
          f"{len(rep.staging)} staging reference(s), {len(rep.unknown_media)} unknown illustration(s), "
          f"{len(rep.pending_media)} awaiting the media pipeline")
    for rel, ref in rep.staging[:MAX_REPORT]:
        print(f"  STAGING REFERENCE {rel}: {ref}")
    for rel, aid, in_staging in rep.unknown_media[:MAX_REPORT]:
        where = "drawn only in the staging snapshot" if in_staging else "not in the production media store"
        print(f"  UNKNOWN ILLUSTRATION {rel}: /media/{aid}/ ({where})")
    for rel, aid in rep.pending_media[:MAX_REPORT]:
        print(f"  note: {rel}: /media/{aid}/ is recorded in production but not servable now "
              "(redrawn by the media pipeline; the page revalidates)")
    hidden = max(0, len(rep.staging) - MAX_REPORT) + max(0, len(rep.unknown_media) - MAX_REPORT)
    if hidden:
        print(f"  ... and {hidden} more")
    if not rep.ok:
        caches = [c for c in RUNTIME_CACHES if (release / c).exists()]
        hint = (f"runtime caches are present ({', '.join(caches)}): if the release is not active, "
                f"`finalize_release.py sanitize {release}` removes them; then run the check again"
                if caches else "rebuild the release from a clean staging run")
        print(f"  fix: {hint}")


# ---------------------------------------------------------------- sanitize / finalize
def _count(path: Path) -> int:
    return sum(len(f) for _, _, f in os.walk(path)) if path.is_dir() else 0


def inventory(release: Path) -> dict[str, int]:
    nxt = release / "frontend" / ".next"
    out: dict[str, int] = {}
    for sub in ("server/app", "server/route-cache", "server/chunks", "static", "cache/fetch-cache",
                "cache/webpack", "cache/swc"):
        out[f".next/{sub}"] = _count(nxt / sub)
    out[".next/BUILD_ID"] = int((nxt / "BUILD_ID").is_file())
    return out


def _guard_inactive(release: Path) -> None:
    current = release.parent.parent / "current"
    if current.is_symlink() and Path(os.path.realpath(current)) == Path(os.path.realpath(release)):
        raise FinalizeError(f"{release.name} is the active release; it is never modified in place")


def processes_inside(release: Path, proc: Path = Path("/proc")) -> list[int]:
    real = os.path.realpath(release)
    pids: list[int] = []
    for entry in proc.iterdir() if proc.is_dir() else []:
        if not entry.name.isdigit():
            continue
        try:
            cwd = os.readlink(entry / "cwd")
        except OSError:
            continue
        if cwd == real or cwd.startswith(real + "/"):
            pids.append(int(entry.name))
    return sorted(pids)


def sanitize(release: Path) -> list[tuple[str, int]]:
    _guard_inactive(release)
    removed: list[tuple[str, int]] = []
    for rel in RUNTIME_CACHES:
        p = release / rel
        if p.is_symlink():
            raise FinalizeError(f"{rel} is a symlink; refusing to touch it")
        if p.exists():
            n = _count(p)
            shutil.rmtree(p)
            removed.append((rel, n))
        if p.exists():
            raise FinalizeError(f"could not remove {rel}")
    return removed


def _link_data(release: Path, data: Path) -> str:
    link = release / "data"
    if link.exists() and not link.is_symlink():
        raise FinalizeError(f"{link} is a real directory; it must be a symlink (never deleted)")
    if link.is_symlink() and os.readlink(link) == str(data):
        return "unchanged"
    tmp = release / "data.tmp"
    if tmp.is_symlink() or tmp.exists():
        tmp.unlink()
    tmp.symlink_to(data)
    os.replace(tmp, link)
    return "linked"


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _protect(release: Path) -> None:
    for rel in PROTECTED:
        base = release / rel
        if not base.exists():
            continue
        for dirpath, dirnames, filenames in os.walk(base):
            for name in [*filenames, *dirnames]:
                p = Path(dirpath) / name
                if not p.is_symlink():
                    p.chmod(stat.S_IMODE(p.stat().st_mode) & ~0o222)
        base.chmod(stat.S_IMODE(base.stat().st_mode) & ~0o222)


def _git(app_home: Path, *args: str) -> str:
    return subprocess.run(["git", "-C", str(app_home), *args], capture_output=True, text=True, check=True).stdout.strip()


def finalize(release: Path, app_home: Path, commit: str, *, ci: str = "", proc: Path = Path("/proc"),
             verify: Path | None = None, now: str | None = None) -> Report:
    if not re.fullmatch(r"[0-9a-f]{40}", commit):
        raise FinalizeError("commit must be a full 40-character SHA")
    if release.parent.name != "releases" or not RELEASE_ID.match(release.name):
        raise FinalizeError(f"{release} is not <APP_ROOT>/releases/<YYYYMMDD-HHMM-sha7>")
    if not release.name.endswith(commit[:7]):
        raise FinalizeError(f"release id {release.name} does not name commit {commit[:7]}")
    if not (release / "frontend" / ".next" / "BUILD_ID").is_file():
        raise FinalizeError("no frontend build (frontend/.next/BUILD_ID)")
    _guard_inactive(release)
    busy = processes_inside(release, proc)
    if busy:
        raise FinalizeError(f"processes still run inside the release (pids {', '.join(map(str, busy))}); "
                            "stop the staging API and site first")

    rfile = release / "RELEASE"
    created = ""
    if rfile.is_file():
        old = dict(line.split("=", 1) for line in rfile.read_text().splitlines() if "=" in line)
        if old.get("commit") == commit:
            created = old.get("created_utc", "")
        rfile.unlink()                                  # until this run succeeds, the release is not switchable

    before = inventory(release)
    removed = sanitize(release)
    data = app_home / "data"
    linked = _link_data(release, data)
    app_root = release.parent.parent
    staging_data = app_root / "staging" / release.name / "data"
    rep = check(release, data, staging_dir=app_root / "staging",
                staging_data=staging_data if staging_data.is_dir() else None)
    after = inventory(release)

    print(f"finalize {release.name}")
    for rel, n in removed:
        print(f"  removed runtime cache {rel} ({n} files)")
    if not removed:
        print("  runtime caches: none present")
    print(f"  data -> {data} ({linked})")
    print("  inventory before -> after: " + ", ".join(
        f"{k} {before[k]}->{after[k]}" for k in before if before[k] or after[k]))
    print_report(rep, release)
    if not rep.ok:
        raise FinalizeError("reference check failed; RELEASE not written, the release cannot be switched to")

    _protect(release)
    lines = [
        f"release_id={release.name}",
        f"commit={commit}",
        f"tree={_git(app_home, 'rev-parse', commit + '^{tree}')}",
        f"requirements_lock_sha256={_sha256(release / 'requirements.lock')}",
        f"package_lock_sha256={_sha256(release / 'frontend' / 'package-lock.json')}",
        f"created_utc={created or now or _utcnow()}",
    ]
    if ci:
        lines.append(f"ci={ci}")
    lines.append("runtime_caches=removed (" + ", ".join(RUNTIME_CACHES) + ")")
    lines.append(f"reference_check=passed ({len(rep.media_ids)} illustration ids, 0 staging references)")
    tmp = release / "RELEASE.tmp"
    tmp.write_text("\n".join(lines) + "\n")
    os.replace(tmp, rfile)

    vr = subprocess.run([sys.executable, "-I", str(verify or Path(__file__).with_name("verify_release.py")),
                         str(release), str(app_home), commit], capture_output=True, text=True)
    print("  " + (vr.stdout.strip().splitlines() or ["verify_release: no output"])[0])
    if vr.returncode != 0:
        rfile.unlink()
        raise FinalizeError("verify_release.py failed; RELEASE removed:\n" + vr.stdout[-2000:])
    print(f"FINALIZED {release.name}")
    return rep


def _utcnow() -> str:
    from datetime import datetime, timezone
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0] if __doc__ else None)
    sub = ap.add_subparsers(dest="cmd", required=True)
    f = sub.add_parser("finalize")
    f.add_argument("release", type=Path)
    f.add_argument("--app-home", type=Path, required=True)
    f.add_argument("--commit", required=True)
    f.add_argument("--ci", default="")
    c = sub.add_parser("check")
    c.add_argument("release", type=Path)
    c.add_argument("--data", type=Path, required=True)
    s = sub.add_parser("sanitize")
    s.add_argument("release", type=Path)
    a = ap.parse_args(argv)
    release: Path = a.release.absolute()
    try:
        if not release.is_dir() or release.is_symlink():
            raise FinalizeError(f"no release directory {release}")
        if a.cmd == "finalize":
            finalize(release, a.app_home.absolute(), a.commit, ci=a.ci)
        elif a.cmd == "check":
            rep = check(release, a.data.absolute(), staging_dir=release.parent.parent / "staging")
            print_report(rep, release)
            if not rep.ok:
                return 1
        else:
            removed = sanitize(release)
            print(f"sanitize {release.name}: " + (", ".join(f"removed {r} ({n} files)" for r, n in removed)
                                                    or "no runtime caches present"))
    except FinalizeError as e:
        print(f"RELEASE {a.cmd.upper()} REFUSED: {e}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
