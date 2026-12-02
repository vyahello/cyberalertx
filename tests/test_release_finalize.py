"""ops/release/finalize_release.py and the release_switch.sh reference check (O80).

Every test builds an isolated <APP_ROOT> under tmp_path: a real git commit
archived into releases/<id>, a Next-shaped build output, a persistent data
directory and a staging snapshot. Nothing on the host is read or written.

The incident fixture reproduces 2 Dec 2026: the staging snapshot drew a DWP
image production had not drawn, staging `next start` cached a page naming it in
.next/server/route-cache (and fetch()ed the staging API into
.next/cache/fetch-cache), and the release was finalized with both inside."""
from __future__ import annotations

import dataclasses
import hashlib
import importlib.util
import json
import os
import shutil
import subprocess
import sys
from collections.abc import Iterator
from pathlib import Path
from types import ModuleType

import pytest

REPO = Path(__file__).resolve().parents[1]
TOOL = REPO / "ops" / "release" / "finalize_release.py"
VERIFY = REPO / "ops" / "release" / "verify_release.py"
SWITCH = REPO / "ops" / "release" / "release_switch.sh"

pytestmark = pytest.mark.skipif(shutil.which("git") is None or shutil.which("bash") is None
                                or shutil.which("flock") is None, reason="needs git, bash and flock")


def _load() -> ModuleType:
    spec = importlib.util.spec_from_file_location("finalize_release", TOOL)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    sys.modules["finalize_release"] = mod
    spec.loader.exec_module(mod)
    return mod


fr = _load()

# Ids shaped like the incident's: production has PROD (and an older PREV); the staging
# snapshot alone drew STAGING_ONLY (the DWP EN image 3625b38c... on 2 Dec).
PROD = "584eab88fda6fbce" + "a" * 48
PREV = "7b3e1bbc733f09fd" + "b" * 48
STAGING_ONLY = "3625b38c1ad27df6" + "c" * 48
PENDING = "dfa7036f23fe5a22" + "d" * 48
ROUTE_PAGE = "server/route-cache/APP_PAGE/e031f7e42b67c01320fa1632002bbb9735d95cc84df97b981d05f98442857eeb/$/en/threat"


def _sh(*args: str, cwd: Path | None = None) -> str:
    return subprocess.run(args, cwd=cwd, capture_output=True, text=True, check=True).stdout.strip()


Record = dict[str, "str | list[str]"]


def _record(key: str, story: str, status: str = "validated", prev: list[str] | None = None) -> Record:
    return {"asset_id": f"illus:{story}", "story_key": story, "asset_type": "editorial_illustration",
            "status": status, "storage_key": key + ".svg", "previous_storage_keys": [p + ".svg" for p in prev or []]}


def _media(data: Path, records: dict[str, Record]) -> None:
    files = data / "media" / "files"
    files.mkdir(parents=True, exist_ok=True)
    for rec in records.values():
        prev = rec["previous_storage_keys"]
        for k in [str(rec["storage_key"]), *(prev if isinstance(prev, list) else [])]:
            (files / k).write_text("<svg/>")
    (data / "media" / "assets.json").write_text(json.dumps(records))


@dataclasses.dataclass
class World:
    app_home: Path
    root: Path
    release: Path
    sha: str
    data: Path
    snapshot: Path

    @property
    def nxt(self) -> Path:
        return self.release / "frontend" / ".next"

    def finalize(self, **kw: object) -> object:
        return fr.finalize(self.release, self.app_home, self.sha, verify=VERIFY,
                           proc=self.root / "no-proc", now="2026-12-02T11:44:47Z", **kw)


def _tree_digest(base: Path, skip: tuple[str, ...] = ()) -> dict[str, str]:
    out: dict[str, str] = {}
    for dirpath, _, files in os.walk(base):
        for f in files:
            p = Path(dirpath) / f
            rel = str(p.relative_to(base))
            if not any(rel.startswith(s) for s in skip):
                out[rel] = hashlib.sha256(p.read_bytes()).hexdigest()
    return out


@pytest.fixture()
def world(tmp_path: Path) -> Iterator[World]:
    app_home = tmp_path / "app"
    for rel, body in {"requirements.lock": "fastapi==1\n", "frontend/package-lock.json": "{}\n",
                      "cyberalertx/__init__.py": "", "frontend/app/page.tsx": "export {}\n",
                      "frontend/lib/site.ts": "export {}\n", ".gitignore": "data/\n"}.items():
        (app_home / rel).parent.mkdir(parents=True, exist_ok=True)
        (app_home / rel).write_text(body)
    _sh("git", "init", "-q", str(app_home))
    _sh("git", "-C", str(app_home), "add", "-A")
    _sh("git", "-C", str(app_home), "-c", "user.name=t", "-c", "user.email=t@example.invalid",
        "commit", "-q", "-m", "fixture")
    sha = _sh("git", "-C", str(app_home), "rev-parse", "HEAD")

    data = app_home / "data"
    _media(data, {"illus:s:react2keys": _record(PROD, "s:react2keys"),
                  "illus:s:dwp": _record(PREV, "s:dwp")})
    root = tmp_path / "cyberalertx"
    rid = f"20261202-1047-{sha[:7]}"
    release = root / "releases" / rid
    release.mkdir(parents=True)
    subprocess.run(f"git -C {app_home} archive {sha} | tar -x -C {release}", shell=True, check=True)

    # Build output (what `next build` writes; prerendered seeds name production media only).
    nxt = release / "frontend" / ".next"
    for rel, body in {
        "BUILD_ID": "build-1",
        "server/app/en.html": f'<img src="/media/{PROD[:16]}/preview.png"><a href="https://www.bleepingcomputer.com/news/security/x/">BleepingComputer</a>',
        "server/app/en.rsc": f'1:["$","img",null,{{"src":"/media/{PREV[:16]}/preview.webp"}}]',
        "server/app/en.meta": '{"status":200,"headers":{"x-next-cache-tags":"_N_T_/en"}}',
        "server/chunks/app.js": 'const API_BASE=process.env.API_URL||"http://localhost:8000";',
        "server/app-paths-manifest.json": '{"/[locale]/page":"app/[locale]/page.js"}',
        "static/chunks/main.js": 'fetch("/en/feed.xml");location.href="https://t.me/cyberalertx_en"',
        "cache/webpack/server-production/0.pack": "compiler cache",
        "cache/swc/plugins/v1/x": "compiler cache",
    }.items():
        (nxt / rel).parent.mkdir(parents=True, exist_ok=True)
        (nxt / rel).write_text(body)
    (release / "frontend" / ".env.production").write_text("NEXT_PUBLIC_SITE_URL=https://cyberalertx.example\n")

    # Staging: a snapshot of the data that then drew an image production has not drawn.
    snapshot = root / "staging" / rid / "data"
    shutil.copytree(data, snapshot)
    _media(snapshot, {"illus:s:react2keys": _record(PROD, "s:react2keys"),
                      "illus:s:dwp": _record(STAGING_ONLY, "s:dwp", prev=[PREV])})
    (release / "data").symlink_to(snapshot)
    yield World(app_home, root, release, sha, data, snapshot)
    for dirpath, dirnames, _ in os.walk(tmp_path):        # finalize write-protects code; let pytest clean up
        for d in dirnames:
            p = Path(dirpath) / d
            if not p.is_symlink():
                p.chmod(0o755)


def _stage(world: World) -> None:
    """What staging `next start` leaves behind, exactly as on 2 Dec 2026."""
    page = world.nxt / ROUTE_PAGE
    page.mkdir(parents=True)
    (page / "3821056ce961c81f.html").write_text(f'<img src="/media/{STAGING_ONLY[:16]}/preview.png">')
    (page / "3821056ce961c81f.rsc").write_text(f'{{"src":"\\/media\\/{STAGING_ONLY[:16]}\\/preview.avif"}}')
    (page / "3821056ce961c81f.meta").write_text('{"status":200}')
    route = world.nxt / "server/route-cache/APP_ROUTE/21b2dea1/$/media" / STAGING_ONLY[:16]
    route.mkdir(parents=True)
    (route / "preview.png.body").write_bytes(b"\x89PNG staging bytes")
    fetch = world.nxt / "cache/fetch-cache"
    fetch.mkdir(parents=True)
    (fetch / "00070c5f37283409").write_text(json.dumps(
        {"kind": "FETCH", "data": {"url": "http://127.0.0.1:8190/posts?language=en&limit=40"}, "tags": []}))


def _release_file(world: World) -> dict[str, str]:
    return dict(line.split("=", 1) for line in (world.release / "RELEASE").read_text().splitlines())


# ---------------------------------------------------------------- 2 Dec 2026, reproduced

def test_the_2_december_release_is_refused_as_it_was_built(world: World) -> None:
    _stage(world)
    rep = fr.check(world.release, world.data, staging_dir=world.root / "staging", staging_data=world.snapshot)
    assert not rep.ok
    assert ("frontend/.next/" + ROUTE_PAGE + "/3821056ce961c81f.html", STAGING_ONLY[:16], True) in rep.unknown_media
    assert ("frontend/.next/cache/fetch-cache/00070c5f37283409", "http://127.0.0.1:8190") in rep.staging


def test_finalize_removes_the_staging_caches_and_the_release_then_passes(world: World, capsys: pytest.CaptureFixture[str]) -> None:
    _stage(world)
    world.finalize()
    out = capsys.readouterr().out
    assert "removed runtime cache frontend/.next/server/route-cache (4 files)" in out
    assert "removed runtime cache frontend/.next/cache/fetch-cache (1 files)" in out
    assert not (world.nxt / "server/route-cache").exists() and not (world.nxt / "cache/fetch-cache").exists()
    assert fr.check(world.release, world.data).ok
    rel = _release_file(world)
    assert rel["commit"] == world.sha and rel["reference_check"].startswith("passed (2 illustration ids")
    assert "0 mismatched/missing, 0 unexpected extra" in out and "FINALIZED" in out


# ---------------------------------------------------------------- what is kept

def test_build_artifacts_are_kept_byte_for_byte(world: World) -> None:
    before = _tree_digest(world.nxt)
    _stage(world)
    world.finalize()
    assert _tree_digest(world.nxt) == before                   # seeds, chunks, static, manifests, compiler caches
    for kept in ("BUILD_ID", "server/app/en.html", "static/chunks/main.js", "cache/webpack", "cache/swc"):
        assert (world.nxt / kept).exists()


def test_persistent_data_and_the_snapshot_are_untouched_and_data_is_relinked(world: World) -> None:
    data_before, snap_before = _tree_digest(world.data), _tree_digest(world.snapshot)
    _stage(world)
    world.finalize()
    assert _tree_digest(world.data) == data_before and _tree_digest(world.snapshot) == snap_before
    link = world.release / "data"
    assert link.is_symlink() and os.readlink(link) == str(world.data)
    assert not (world.release / "data.tmp").exists()


def test_a_real_data_directory_is_refused_never_deleted(world: World) -> None:
    (world.release / "data").unlink()
    (world.release / "data").mkdir()
    (world.release / "data" / "keep.json").write_text("{}")
    with pytest.raises(fr.FinalizeError, match="real directory"):
        world.finalize()
    assert (world.release / "data" / "keep.json").read_text() == "{}"


# ---------------------------------------------------------------- staging references

@pytest.mark.parametrize("ref", [
    "http://127.0.0.1:8190/posts?language=en", "http://localhost:3190/en", "https://[::1]:3191/ua",
    "//0.0.0.0:8190/media/x", "API at 127.0.0.1:8190 ", "localhost:3191",
])
def test_a_staging_host_in_a_built_page_fails_finalization(world: World, ref: str, capsys: pytest.CaptureFixture[str]) -> None:
    (world.nxt / "server/app/ua.html").write_text(f"<p>{ref}</p>")
    with pytest.raises(fr.FinalizeError, match="reference check failed"):
        world.finalize()
    out = capsys.readouterr().out
    assert "STAGING REFERENCE frontend/.next/server/app/ua.html:" in out
    assert not (world.release / "RELEASE").exists()


def test_a_staging_snapshot_path_fails_and_only_the_reference_is_printed(world: World, capsys: pytest.CaptureFixture[str]) -> None:
    secret = "TELEGRAM_BOT_TOKEN=123456:never-print-this"
    (world.release / "frontend/.env.production").write_text(
        f"{secret}\nDATA_DIR={world.root}/staging/{world.release.name}/data\n")
    with pytest.raises(fr.FinalizeError):
        world.finalize()
    out = capsys.readouterr().out
    assert f"STAGING REFERENCE frontend/.env.production: {world.root}/staging/" in out
    assert "never-print-this" not in out


@pytest.mark.parametrize("ok", [
    "https://www.bleepingcomputer.com/news/security/uk-probes-suspected-ai-powered-cyberattack/",
    "https://t.me/cyberalertx_ua", "https://www.threads.com/@cyberalertx_ua", "/ua/feed.xml",
    "http://localhost:8000/posts?language=en", "http://127.0.0.1:8000/healthz", "http://localhost",
    "https://example.com:8190/advisory", "CVE-2026-8190", "127.0.0.1:81900", "port 3190 on the vendor's appliance",
])
def test_ordinary_links_and_production_hosts_are_allowed(world: World, ok: str) -> None:
    (world.nxt / "server/app/ua.html").write_text(f'<a href="{ok}">{ok}</a>')
    assert fr.check(world.release, world.data, staging_dir=world.root / "staging").staging == []


# ---------------------------------------------------------------- illustration references

def test_valid_production_media_passes_including_previous_files(world: World) -> None:
    rep = fr.check(world.release, world.data)
    assert rep.ok and rep.media_ids == {PROD[:16], PREV[:16]}


def test_an_unknown_illustration_fails(world: World, capsys: pytest.CaptureFixture[str]) -> None:
    (world.nxt / "server/app/ua.html").write_text('<img src="/media/0123456789abcdef/og.png">')
    with pytest.raises(fr.FinalizeError):
        world.finalize()
    assert "UNKNOWN ILLUSTRATION frontend/.next/server/app/ua.html: /media/0123456789abcdef/ " \
           "(not in the production media store)" in capsys.readouterr().out


def test_an_illustration_awaiting_the_media_pipeline_is_reported_not_refused(world: World, capsys: pytest.CaptureFixture[str]) -> None:
    _media(world.data, {"illus:s:react2keys": _record(PROD, "s:react2keys"), "illus:s:dwp": _record(PREV, "s:dwp"),
                        "illus:s:queued": _record(PENDING, "s:queued", status="pending")})
    (world.nxt / "server/app/ua.html").write_text(f'<img src="/media/{PENDING[:16]}/preview.png">')
    world.finalize()
    assert f"/media/{PENDING[:16]}/ is recorded in production but not servable now" in capsys.readouterr().out


def test_media_references_without_a_production_store_are_refused(world: World) -> None:
    shutil.rmtree(world.data / "media")
    with pytest.raises(fr.FinalizeError, match="no production media store"):
        world.finalize()


def test_the_servable_rule_matches_the_media_store(tmp_path: Path) -> None:
    from cyberalertx.media.assets import MediaAsset, MediaStore
    store = MediaStore(tmp_path / "media")
    cases = {"validated": "1" * 64, "published": "2" * 64, "superseded": "3" * 64, "pending": "4" * 64,
             "failed": "5" * 64}
    for status, key in cases.items():
        (store.files / f"{key}.svg").write_text("<svg xmlns='http://www.w3.org/2000/svg' width='1600' height='900'/>")
        store.put(MediaAsset(asset_id=f"illus:s:{status}", story_key=f"s:{status}", asset_type="editorial_illustration",
                             status=status, storage_key=f"{key}.svg", previous_storage_keys=[f"{'6' * 63}{key[0]}.svg"]))
        (store.files / f"{'6' * 63}{key[0]}.svg").write_text("<svg xmlns='http://www.w3.org/2000/svg' width='1600' height='900'/>")
    (store.files / f"{cases['published']}.svg").unlink()           # a servable record whose file is gone
    idx = fr.load_media(tmp_path)
    for key in [*cases.values(), *(f"{'6' * 63}{k[0]}" for k in cases.values()), "7" * 64]:
        assert (idx.classify(key[:16]) == "ok") == (store.open_file(key[:16]) is not None), key


# ---------------------------------------------------------------- switching

def _exe(path: Path, body: str) -> None:
    path.write_text("#!/bin/bash\n" + body)
    path.chmod(0o755)


def _switch_env(world: World, tmp: Path) -> tuple[dict[str, str], Path]:
    """An active OLD release next to the fixture release, with mocked systemctl and curl."""
    old = world.root / "releases" / "20261126-2125-634aa0f"
    (old / "venv/bin").mkdir(parents=True)
    _exe(old / "venv/bin/python", "exit 0\n")
    (old / "frontend/.next/server/app").mkdir(parents=True)
    (old / "frontend/.next/BUILD_ID").write_text("old")
    (old / "frontend/.next/server/app/en.html").write_text(f'<img src="/media/{PREV[:16]}/preview.png">')
    (old / "RELEASE").write_text(f"release_id={old.name}\ncommit={'6' * 40}\n")
    (old / "data").symlink_to(world.data)
    (world.release / "venv/bin").mkdir(parents=True)
    _exe(world.release / "venv/bin/python", "exit 0\n")
    cur = world.root / "current"
    cur.symlink_to(old)
    calls = tmp / "calls.log"
    _exe(tmp / "systemctl", f"""echo "$*" >> {calls}
case "$1" in show) case "$*" in *frontend*) echo {cur}/frontend;; *) echo {cur};; esac;; esac
""")
    _exe(tmp / "curl", "echo 200\n")
    env = {"PATH": os.environ.get("PATH", "/usr/bin:/bin"), "RB_TEST": "1", "RB_SYSTEMCTL": str(tmp / "systemctl"),
           "RB_CURL": str(tmp / "curl"), "RB_ROOT": str(world.root), "RB_DATA": str(world.data), "RB_WAIT": "2"}
    return env, calls


def _switch(env: dict[str, str], target: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(["bash", str(SWITCH), target], env=env, capture_output=True, text=True, timeout=60)


def _active(world: World) -> str:
    return os.path.basename(os.readlink(world.root / "current"))


def test_a_release_that_failed_finalization_is_never_switched_to(world: World, tmp_path: Path) -> None:
    env, calls = _switch_env(world, tmp_path)
    _stage(world)
    (world.nxt / "server/app/ua.html").write_text("http://127.0.0.1:8190/posts")
    with pytest.raises(fr.FinalizeError):
        world.finalize()
    r = _switch(env, world.release.name)
    assert r.returncode == 1 and "records no commit" in r.stdout
    assert _active(world) == "20261126-2125-634aa0f"
    assert not calls.exists() or "restart" not in calls.read_text()


def test_the_switch_itself_refuses_an_unsanitized_release(world: World, tmp_path: Path) -> None:
    """Defence in depth: a RELEASE written by hand (or by an old procedure) is still checked."""
    env, calls = _switch_env(world, tmp_path)
    _stage(world)
    (world.release / "data").unlink()
    (world.release / "data").symlink_to(world.data)
    (world.release / "RELEASE").write_text(f"release_id={world.release.name}\ncommit={world.sha}\n")
    r = _switch(env, world.release.name)
    assert r.returncode == 1 and "failed the reference check" in r.stdout
    assert f"UNKNOWN ILLUSTRATION frontend/.next/{ROUTE_PAGE}/3821056ce961c81f.html: /media/{STAGING_ONLY[:16]}/" in r.stdout
    assert "finalize_release.py sanitize" in r.stdout
    assert _active(world) == "20261126-2125-634aa0f"
    assert not calls.exists() or "restart" not in calls.read_text()


def test_forward_and_rollback_still_work_after_finalization(world: World, tmp_path: Path) -> None:
    env, _ = _switch_env(world, tmp_path)
    _stage(world)
    world.finalize()
    r = _switch(env, world.release.name)
    assert r.returncode == 0, r.stdout
    assert f"reference check {world.release.name}: " in r.stdout and _active(world) == world.release.name
    r = _switch(env, "20261126-2125-634aa0f")
    assert r.returncode == 0 and "rollback to an earlier release" in r.stdout
    assert _active(world) == "20261126-2125-634aa0f"


def test_rollback_to_an_unsanitized_release_names_the_fix_and_works_after_it(world: World, tmp_path: Path) -> None:
    env, _ = _switch_env(world, tmp_path)
    world.finalize()
    assert _switch(env, world.release.name).returncode == 0
    old = world.root / "releases" / "20261126-2125-634aa0f"
    (old / "frontend/.next/cache/fetch-cache").mkdir(parents=True)
    (old / "frontend/.next/cache/fetch-cache/a1").write_text('{"url":"http://127.0.0.1:8190/posts"}')
    r = _switch(env, old.name)
    assert r.returncode == 1 and f"finalize_release.py sanitize {old}" in r.stdout and _active(world) == world.release.name
    assert fr.main(["sanitize", str(old)]) == 0
    assert _switch(env, old.name).returncode == 0 and _active(world) == old.name


def test_the_active_release_is_never_modified(world: World, tmp_path: Path) -> None:
    _switch_env(world, tmp_path)
    old = world.root / "releases" / "20261126-2125-634aa0f"
    (old / "frontend/.next/server/route-cache").mkdir(parents=True)
    assert fr.main(["sanitize", str(old)]) == 1
    assert (old / "frontend/.next/server/route-cache").is_dir()
    (world.root / "current").unlink()
    (world.root / "current").symlink_to(world.release)
    with pytest.raises(fr.FinalizeError, match="active release"):
        world.finalize()


def test_finalize_refuses_while_staging_still_runs_inside_the_release(world: World, tmp_path: Path) -> None:
    proc = tmp_path / "proc"
    (proc / "4242").mkdir(parents=True)
    (proc / "4242" / "cwd").symlink_to(world.release / "frontend")
    (proc / "77").mkdir()
    (proc / "77" / "cwd").symlink_to(tmp_path)
    with pytest.raises(fr.FinalizeError, match=r"pids 4242\)"):
        fr.finalize(world.release, world.app_home, world.sha, verify=VERIFY, proc=proc)
    assert not (world.release / "RELEASE").exists()


# ---------------------------------------------------------------- determinism

def test_finalizing_twice_gives_the_same_release(world: World, capsys: pytest.CaptureFixture[str]) -> None:
    _stage(world)
    world.finalize(ci="https://ci.example/runs/1 success")
    first = ((world.release / "RELEASE").read_bytes(), _tree_digest(world.release, skip=("data",)))
    fr.finalize(world.release, world.app_home, world.sha, verify=VERIFY, proc=world.root / "no-proc",
                ci="https://ci.example/runs/1 success", now="2030-01-01T00:00:00Z")
    assert ((world.release / "RELEASE").read_bytes(), _tree_digest(world.release, skip=("data",))) == first
    assert "runtime caches: none present" in capsys.readouterr().out
    assert _release_file(world)["created_utc"] == "2026-12-02T11:44:47Z"


def test_a_failed_rerun_withdraws_an_earlier_release_file(world: World) -> None:
    world.finalize()
    assert (world.release / "RELEASE").exists()
    _stage(world)
    (world.nxt / "server/app/ua.html").write_text("http://localhost:8190/")
    with pytest.raises(fr.FinalizeError):
        world.finalize()
    assert not (world.release / "RELEASE").exists()


def test_finalize_write_protects_the_code(world: World) -> None:
    world.finalize()
    for rel in ("cyberalertx", "frontend/app", "frontend/lib", "frontend/app/page.tsx"):
        assert not os.stat(world.release / rel).st_mode & 0o222, rel
    assert os.stat(world.nxt).st_mode & 0o200                      # Next keeps writing its runtime cache in production


@pytest.mark.parametrize("bad", ["0" * 39, "z" * 40])
def test_finalize_needs_the_full_commit(world: World, bad: str) -> None:
    with pytest.raises(fr.FinalizeError, match="40-character"):
        fr.finalize(world.release, world.app_home, bad, verify=VERIFY)
