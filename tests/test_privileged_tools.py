"""Privileged release tooling: ops/release/install_tools.sh, trust_check.py and the guard every
root-run script carries (the tools must live where only root can change them).

Each test builds an isolated filesystem "top" under tmp_path (standing in for `/`, with the
test user standing in for root) and a local git repository standing in for GitHub, made
from this checkout's ops/release and server/systemd. Nothing on the host is touched."""
from __future__ import annotations

import hashlib
import os
import shutil
import subprocess
import sys
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
REL = REPO / "ops" / "release"
TOOLS = ["release_switch.sh", "switch_when_idle.sh", "finalize_release.py", "verify_release.py", "settings_check.py",
         "loadenv.sh", "trust_check.py", "install_tools.sh", "api_json_reads.sh", "telegram_activate.sh",
         "threads_tokens_timer.sh", "o35_units.sh", "sitemap_timer.sh"]
ROOT_RUN = ["release_switch.sh", "switch_when_idle.sh", "api_json_reads.sh", "telegram_activate.sh",
            "threads_tokens_timer.sh", "o35_units.sh", "sitemap_timer.sh"]
UID = os.getuid()

pytestmark = pytest.mark.skipif(shutil.which("git") is None or shutil.which("bash") is None or UID == 0,
                                reason="needs git and bash, and a non-root user")

sys.path.insert(0, str(REL))
import trust_check  # noqa: E402

from tests.test_release_finalize import World, _stage, world  # noqa: E402,F401  (the O80 incident fixture)


def _git(repo: Path, *args: str) -> str:
    return subprocess.run(["git", "-C", str(repo), "-c", "user.name=t", "-c", "user.email=t@example.invalid", *args],
                          capture_output=True, text=True, check=True).stdout.strip()


@dataclass
class Host:
    top: Path          # stands in for /
    base: Path         # stands in for /usr/local/lib/cyberalertx
    source: Path       # stands in for the GitHub repository
    commits: dict[str, str]

    @property
    def active(self) -> Path:
        return self.base / "stagec-tools"

    def run(self, *args: str) -> subprocess.CompletedProcess[str]:
        env = {"PATH": os.environ.get("PATH", "/usr/bin:/bin"), "IT_TEST": "1", "IT_BASE": str(self.base),
               "IT_UID": str(UID), "IT_TOP": str(self.top), "IT_SOURCE": str(self.source)}
        return subprocess.run(["bash", str(REL / "install_tools.sh"), *args], env=env, capture_output=True,
                              text=True, timeout=120)

    def install(self, name: str) -> subprocess.CompletedProcess[str]:
        return self.run("install", self.commits[name])


def _digest(base: Path) -> dict[str, str]:
    out = {}
    for dirpath, dirnames, files in os.walk(base):
        for n in [*files, *dirnames]:
            p = Path(dirpath) / n
            st = os.lstat(p)
            out[str(p.relative_to(base))] = (os.readlink(p) if os.path.islink(p) else
                                             hashlib.sha256(p.read_bytes()).hexdigest() if p.is_file() else "dir") \
                + f" {st.st_mode:o}"
    return out


@pytest.fixture()
def host(tmp_path: Path) -> Iterator[Host]:
    top = tmp_path / "sys"
    lib = top / "usr" / "local" / "lib"
    lib.mkdir(parents=True)
    for d in (top, top / "usr", top / "usr" / "local", lib):
        d.chmod(0o755)
    src = tmp_path / "github"
    (src / "ops").mkdir(parents=True)
    shutil.copytree(REL, src / "ops" / "release", ignore=shutil.ignore_patterns("__pycache__"))
    shutil.copytree(REPO / "server" / "systemd", src / "server" / "systemd")
    _git(src, "init", "-q", "-b", "main")
    _git(src, "add", "-A")
    _git(src, "commit", "-q", "-m", "A")
    commits = {"A": _git(src, "rev-parse", "HEAD")}
    with open(src / "ops/release/settings_check.py", "a") as fh:
        fh.write("# B\n")
    _git(src, "commit", "-qam", "B")
    commits["B"] = _git(src, "rev-parse", "HEAD")
    # C: a broken release_switch.sh (must never become active)
    with open(src / "ops/release/release_switch.sh", "a") as fh:
        fh.write("if then fi\n")
    _git(src, "commit", "-qam", "C broken")
    commits["C"] = _git(src, "rev-parse", "HEAD")
    _git(src, "revert", "--no-edit", "HEAD")            # main's head is good again
    _git(src, "checkout", "-q", "-b", "side", commits["B"])
    with open(src / "ops/release/loadenv.sh", "a") as fh:
        fh.write("# unreviewed\n")
    _git(src, "commit", "-qam", "D off main")
    commits["D"] = _git(src, "rev-parse", "HEAD")
    _git(src, "checkout", "-q", "main")
    yield Host(top, lib / "cyberalertx", src, commits)
    for dirpath, dirnames, _ in os.walk(tmp_path):
        for name in dirnames:
            q = Path(dirpath) / name
            if not q.is_symlink():
                q.chmod(0o755)


# ---------------------------------------------------------------- installation

def test_install_lays_out_owner_only_files(host: Host) -> None:
    r = host.install("A")
    assert r.returncode == 0, r.stdout + r.stderr
    assert "TOOLS INSTALLED" in r.stdout
    assert host.active.is_symlink() and os.readlink(host.active) == f"tools/{host.commits['A'][:12]}"
    v = host.active.resolve()
    for d in (host.base, host.base / "tools", v, v / "systemd"):
        st = os.stat(d)
        assert st.st_uid == UID and oct(st.st_mode & 0o777) == "0o755", d
    for t in TOOLS:
        st = os.lstat(v / t)
        assert st.st_uid == UID and oct(st.st_mode & 0o777) == "0o755" and not (v / t).is_symlink(), t
        assert (v / t).read_bytes() == (REL / t).read_bytes()      # commit A is this checkout's file
    assert oct(os.stat(v / "api-json-backend.env").st_mode & 0o777) == "0o644"
    assert (v / "api-json-backend.env").read_text() == "CYBERALERTX_STORAGE_BACKEND=json\n"
    assert oct(os.stat(v / "systemd/cyberalertx-telegram.service.d/stage-c-hold.conf").st_mode & 0o777) == "0o644"
    manifest = (v / "MANIFEST").read_text()
    assert f"commit={host.commits['A']}" in manifest and f"source={host.source}" in manifest
    assert trust_check.problems(str(host.active), uid=UID, top=str(host.top), tree=True) == []
    r = host.run("verify")
    assert r.returncode == 0 and "TOOLS VERIFIED" in r.stdout, r.stdout


def test_installing_the_active_version_again_changes_nothing(host: Host) -> None:
    assert host.install("A").returncode == 0
    before = _digest(host.base)
    r = host.install("A")
    assert r.returncode == 0 and "TOOLS UNCHANGED" in r.stdout
    assert _digest(host.base) == before


def test_update_and_rollback_switch_the_link_atomically(host: Host) -> None:
    a, b = host.commits["A"][:12], host.commits["B"][:12]
    assert host.install("A").returncode == 0
    r = host.install("B")
    assert r.returncode == 0 and f"previous: {a}" in r.stdout and f"rollback {a}" in r.stdout
    assert os.readlink(host.active) == f"tools/{b}"
    r = host.run("rollback", a)
    assert r.returncode == 0 and os.readlink(host.active) == f"tools/{a}"
    assert not (host.base / ".stagec-tools.switch").exists()
    assert host.run("verify").returncode == 0


def test_a_tool_added_by_the_commit_is_installed_by_an_older_installer(host: Host) -> None:
    """O93: the running installer installed only the tools on its own list, so
    installing a commit that adds a tool (sitemap_timer.sh) left it out and the
    new version failed `verify`. The commit's own list is used now; a rollback
    verifies the older version against its own, shorter list."""
    a = host.commits["A"][:12]
    assert host.install("A").returncode == 0
    src = host.source / "ops/release"
    (src / "extra_timer.sh").write_text("#!/bin/bash\necho extra\n")
    text = (src / "install_tools.sh").read_text()
    head, rest = text.split('TOOLS="', 1)
    (src / "install_tools.sh").write_text(head + 'TOOLS="extra_timer.sh ' + rest)
    _git(host.source, "add", "-A")
    _git(host.source, "commit", "-qm", "E adds a tool")
    e = _git(host.source, "rev-parse", "HEAD")
    r = host.run("install", e)                         # this checkout's installer does not list it
    assert r.returncode == 0, r.stdout + r.stderr
    v = host.active.resolve()
    assert v.name == e[:12] and (v / "extra_timer.sh").read_text().endswith("echo extra\n")
    assert oct(os.stat(v / "extra_timer.sh").st_mode & 0o777) == "0o755"
    assert "extra_timer.sh" in (v / "MANIFEST").read_text()
    r = host.run("verify")
    assert r.returncode == 0 and "TOOLS VERIFIED" in r.stdout, r.stdout
    r = host.run("rollback", a)
    assert r.returncode == 0 and os.readlink(host.active) == f"tools/{a}", r.stdout
    assert host.run("verify").returncode == 0


def test_a_commit_whose_tool_list_cannot_be_read_is_refused(host: Host) -> None:
    assert host.install("A").returncode == 0
    before = _digest(host.base)
    src = host.source / "ops/release/install_tools.sh"
    src.write_text(src.read_text().replace('TOOLS="', 'TOOLS="../../etc/evil.sh ', 1))
    _git(host.source, "commit", "-qam", "F bad list")
    r = host.run("install", _git(host.source, "rev-parse", "HEAD"))
    assert r.returncode == 1 and "no readable tool list" in r.stdout
    assert _digest(host.base) == before


@pytest.mark.parametrize("bad", ["C", "D", "0" * 40, "abc"])
def test_a_failed_install_leaves_the_active_tools_usable(host: Host, bad: str) -> None:
    assert host.install("A").returncode == 0
    before = _digest(host.base)
    r = host.run("install", host.commits.get(bad, bad))
    assert r.returncode != 0
    assert f"active tools: tools/{host.commits['A'][:12]} (unchanged)" in r.stdout or bad == "abc"
    assert _digest(host.base) == before                        # no partial version left behind
    assert host.run("verify").returncode == 0


def test_the_broken_commit_is_named(host: Host) -> None:
    r = host.install("C")
    assert r.returncode == 1 and "release_switch.sh: shell syntax error" in r.stdout and not host.active.exists()


def test_a_commit_off_main_is_refused(host: Host) -> None:
    r = host.install("D")
    assert r.returncode == 1 and "is not on main" in r.stdout


def test_old_versions_are_pruned_keeping_active_and_previous(host: Host) -> None:
    for n in ("A", "B"):
        assert host.install(n).returncode == 0
    # three more approved commits on main
    for i in range(3):
        with open(host.source / "ops/release/verify_release.py", "a") as fh:
            fh.write(f"# {i}\n")
        _git(host.source, "commit", "-qam", f"E{i}")
        assert host.run("install", _git(host.source, "rev-parse", "HEAD")).returncode == 0
    kept = sorted(p.name for p in (host.base / "tools").iterdir())
    assert len(kept) == 3 and host.commits["A"][:12] not in kept


# ---------------------------------------------------------------- the parents must be root's alone

def test_install_refuses_a_writable_parent(host: Host) -> None:
    (host.top / "usr" / "local" / "lib").chmod(0o775)
    r = host.install("A")
    assert r.returncode == 1 and "is not a trusted location" in r.stdout and not host.base.exists()


@pytest.mark.parametrize("victim", ["usr", "usr/local", "usr/local/lib", "usr/local/lib/cyberalertx",
                                    "usr/local/lib/cyberalertx/tools"])
def test_verify_fails_when_any_parent_becomes_writable(host: Host, victim: str) -> None:
    assert host.install("A").returncode == 0
    (host.top / victim).chmod(0o777)
    r = host.run("verify")
    assert r.returncode == 1 and "writable by" in r.stdout


# ---------------------------------------------------------------- substitution attempts

def _version(host: Host) -> Path:
    assert host.install("A").returncode == 0
    return host.active.resolve()


def test_a_rewritten_tool_is_detected(host: Host) -> None:
    v = _version(host)
    (v / "release_switch.sh").write_text("#!/bin/bash\necho owned\n")
    r = host.run("verify")
    assert r.returncode == 1 and "release_switch.sh differs from MANIFEST" in r.stdout


@pytest.mark.parametrize("helper", ["trust_check.py", "finalize_release.py", "loadenv.sh", "api-json-backend.env"])
def test_a_replaced_helper_is_detected(host: Host, helper: str, tmp_path: Path) -> None:
    v = _version(host)
    evil = tmp_path / "evil"
    evil.write_text("print('owned')\n")
    (v / helper).unlink()
    (v / helper).symlink_to(evil)
    r = host.run("verify")
    assert r.returncode == 1 and (f"{helper} is a symlink" in r.stdout or f"{helper} differs" in r.stdout)


def test_an_added_file_is_detected(host: Host) -> None:
    v = _version(host)
    (v / "sitecustomize.py").write_text("import os\n")
    r = host.run("verify")
    assert r.returncode == 1 and "sitecustomize.py is not in MANIFEST" in r.stdout


def test_a_group_writable_helper_fails_the_guard(host: Host) -> None:
    v = _version(host)
    (v / "finalize_release.py").chmod(0o775)
    assert any("finalize_release.py is writable by group" in p
               for p in trust_check.problems(str(host.active), uid=UID, top=str(host.top), tree=True))


def test_the_active_link_redirected_to_a_user_directory_is_detected(host: Host, tmp_path: Path) -> None:
    _version(host)
    rogue = tmp_path / "rogue"
    shutil.copytree(host.active.resolve(), rogue)
    rogue.chmod(0o775)
    (host.base / "stagec-tools").unlink()
    (host.base / "stagec-tools").symlink_to(rogue)
    r = host.run("verify")
    assert r.returncode == 1 and "untrusted path" in r.stdout


def test_a_renamed_version_directory_cannot_be_swapped_in_silently(host: Host) -> None:
    v = _version(host)
    swapped = v.parent / "000000000000"
    v.rename(swapped)
    shutil.copytree(swapped, v)
    (v / "loadenv.sh").write_text("echo owned\n")
    r = host.run("verify")
    assert r.returncode == 1 and "loadenv.sh differs from MANIFEST" in r.stdout


# ---------------------------------------------------------------- trust_check itself

def test_trust_check_rules(tmp_path: Path) -> None:
    top = tmp_path / "t"
    (top / "a" / "b").mkdir(parents=True)
    for d in (top, top / "a", top / "a" / "b"):
        d.chmod(0o755)
    f = top / "a" / "b" / "tool.sh"
    f.write_text("x")
    f.chmod(0o755)
    assert trust_check.problems(str(f), uid=UID, top=str(top)) == []
    assert trust_check.problems(str(f), uid=UID + 1, top=str(top))                      # someone else's
    (top / "a").chmod(0o775)
    assert any("directory" in p and "writable by group" in p for p in trust_check.problems(str(f), uid=UID, top=str(top)))
    (top / "a").chmod(0o755)
    w = tmp_path / "writable"
    w.mkdir()
    w.chmod(0o777)
    (w / "link").symlink_to(top / "a")
    assert any("holds symlink" in p for p in trust_check.problems(str(w / "link" / "b" / "tool.sh"), uid=UID, top=str(tmp_path)))
    fifo = top / "a" / "b" / "pipe"
    os.mkfifo(fifo)
    assert any("not a regular file" in p for p in trust_check.problems(str(top / "a" / "b"), uid=UID, top=str(top), tree=True))
    assert trust_check.problems(str(f), uid=UID, top=str(top / "a" / "b" / "elsewhere")) != []


# ---------------------------------------------------------------- the guard in every root-run script

@pytest.mark.parametrize("script", ROOT_RUN)
def test_root_run_scripts_refuse_a_user_writable_location(script: str) -> None:
    env = {"PATH": os.environ.get("PATH", "/usr/bin:/bin")}
    r = subprocess.run(["bash", str(REL / script), "check"], env=env, capture_output=True, text=True, timeout=30)
    assert r.returncode == 1
    assert "is not a root-owned location; run the installed copy: sudo bash /usr/local/lib/cyberalertx/stagec-tools/" in r.stdout


@pytest.mark.parametrize("script", ROOT_RUN)
def test_the_installed_copy_refuses_too_when_not_root_owned(host: Host, script: str) -> None:
    _version(host)                       # owned by the test user, not root: the guard (uid 0) must refuse
    r = subprocess.run(["bash", str(host.active / script), "check"], env={"PATH": "/usr/bin:/bin"},
                       capture_output=True, text=True, timeout=30)
    assert r.returncode == 1 and "REFUSED" in r.stdout


def test_the_lock_is_no_longer_in_a_user_writable_directory() -> None:
    body = (REL / "release_switch.sh").read_text()
    assert "LOCKDIR=/run/cyberalertx-release; LOCK=$LOCKDIR/release-switch.lock" in body
    assert 'install -d -m 0700 -o root -g root "$LOCKDIR"' in body
    for script in ("telegram_activate.sh", "threads_tokens_timer.sh", "sitemap_timer.sh"):
        assert "UNITS_SRC=$HERE/systemd" in (REL / script).read_text()


# ---------------------------------------------------------------- the release still works from the new path

def test_switch_and_rollback_from_the_installed_tools(host: Host, tmp_path: Path) -> None:
    v = _version(host)
    root, data = tmp_path / "cyberalertx", tmp_path / "data"
    data.mkdir()
    ids = {"20261126-2125-634aa0f": "6" * 40, "20261202-1323-062f8a4": "7" * 40}
    for rid, sha in ids.items():
        rel = root / "releases" / rid
        (rel / "venv/bin").mkdir(parents=True)
        (rel / "venv/bin/python").write_text("#!/bin/bash\nexit 0\n")
        (rel / "venv/bin/python").chmod(0o755)
        (rel / "frontend/.next").mkdir(parents=True)
        (rel / "frontend/.next/BUILD_ID").write_text("b")
        (rel / "RELEASE").write_text(f"release_id={rid}\ncommit={sha}\n")
        (rel / "data").symlink_to(data)
    (root / "current").symlink_to(root / "releases" / "20261126-2125-634aa0f")
    sysctl = tmp_path / "systemctl"
    sysctl.write_text(f"#!/bin/bash\ncase \"$1\" in show) case \"$*\" in *frontend*) echo {root}/current/frontend;; "
                      f"*) echo {root}/current;; esac;; esac\n")
    curl = tmp_path / "curl"
    curl.write_text("#!/bin/bash\necho 200\n")
    for f in (sysctl, curl):
        f.chmod(0o755)
    env = {"PATH": "/usr/bin:/bin", "RB_TEST": "1", "RB_SYSTEMCTL": str(sysctl), "RB_CURL": str(curl),
           "RB_ROOT": str(root), "RB_DATA": str(data), "RB_WAIT": "2"}
    switch = host.active / "release_switch.sh"
    r = subprocess.run(["bash", str(switch), "20261202-1323-062f8a4"], env=env, capture_output=True, text=True)
    assert r.returncode == 0 and "reference check 20261202-1323-062f8a4" in r.stdout, r.stdout
    assert f"to go back:       sudo bash {switch} 20261126-2125-634aa0f" in r.stdout
    r = subprocess.run(["bash", str(switch), "20261126-2125-634aa0f"], env=env, capture_output=True, text=True)
    assert r.returncode == 0 and "rollback to an earlier release" in r.stdout
    assert os.readlink(root / "current") == str(root / "releases" / "20261126-2125-634aa0f")
    assert v == host.active.resolve()


def test_finalize_from_the_installed_tools(host: Host, world: World) -> None:
    """The O80 finalization, run from the protected copy (with its own verify_release.py), on the
    incident fixture: the staging runtime cache is removed and the reference check passes."""
    v = _version(host)
    _stage(world)
    tool = str(v / "finalize_release.py")
    r = subprocess.run([sys.executable, "-I", tool, "check", str(world.release), "--data", str(world.data)],
                       capture_output=True, text=True)
    assert r.returncode == 1                                     # the incident is caught before finalizing
    r = subprocess.run([sys.executable, "-I", tool, "finalize", str(world.release), "--app-home", str(world.app_home),
                        "--commit", world.sha], capture_output=True, text=True)
    assert "frontend/.next/server/route-cache" in r.stdout, r.stdout + r.stderr
    assert not (world.nxt / "server/route-cache").exists() and not (world.nxt / "cache/fetch-cache").exists()
    r = subprocess.run([sys.executable, "-I", tool, "check", str(world.release), "--data", str(world.data)],
                       capture_output=True, text=True)
    assert r.returncode == 0, r.stdout
