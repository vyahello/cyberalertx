"""O110: the nightly backup must reach the Postgres dump and keep going safely."""
from __future__ import annotations

import os
import subprocess
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parent.parent / "server" / "backup.sh"


def _run(tmp_path: Path, docker_body: str) -> tuple[subprocess.CompletedProcess[str], Path]:
    bindir, app, backups = tmp_path / "bin", tmp_path / "app", tmp_path / "backups"
    for d in (bindir, app / "data", backups):
        d.mkdir(parents=True, exist_ok=True)
    (app / "data" / "items.json").write_text("[]")
    fake = bindir / "docker"
    fake.write_text(f"#!/bin/bash\n{docker_body}\n")
    fake.chmod(0o755)
    env = {"PATH": f"{bindir}:/usr/bin:/bin", "APP_DIR": str(app), "BACKUP_DIR": str(backups)}
    return subprocess.run(["bash", str(SCRIPT)], env=env, capture_output=True, text=True, check=False), backups


OK_DOCKER = 'case "$*" in *pg_restore*) cat >/dev/null; echo "1; 0 1 TABLE DATA public news_items x";; *) echo dump;; esac'


@pytest.mark.skipif(os.geteuid() == 0, reason="root can read every directory")
def test_an_unreadable_subdirectory_does_not_stop_the_dump(tmp_path: Path) -> None:
    locked = tmp_path / "backups" / "root-only"
    locked.mkdir(parents=True)
    locked.chmod(0)
    try:
        proc, backups = _run(tmp_path, OK_DOCKER)
    finally:
        locked.chmod(0o700)
    assert proc.returncode == 0, proc.stderr
    assert len(list(backups.glob("data-*.tar.gz"))) == 1
    assert len(list(backups.glob("pg-*.dump"))) == 1


def test_rotation_leaves_other_directories_alone(tmp_path: Path) -> None:
    backups = tmp_path / "backups"
    (backups / "archive").mkdir(parents=True)
    kept, old = backups / "archive" / "data-20200101.tar.gz", backups / "data-20200101.tar.gz"
    for f in (kept, old):
        f.write_text("x")
        os.utime(f, (1_577_836_800, 1_577_836_800))
    proc, _ = _run(tmp_path, OK_DOCKER)
    assert proc.returncode == 0, proc.stderr
    assert kept.exists() and not old.exists()


def test_a_failed_dump_fails_the_job_and_leaves_no_partial_file(tmp_path: Path) -> None:
    proc, backups = _run(tmp_path, "exit 1")
    assert proc.returncode == 1 and "FAILED" in proc.stderr
    assert len(list(backups.glob("data-*.tar.gz"))) == 1
    assert not list(backups.glob("pg-*"))
