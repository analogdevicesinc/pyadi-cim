"""Fixtures for tests that run the real, bundled cim executable. No network."""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import pytest

from adicim import _binary


@pytest.fixture
def real_cim(monkeypatch: pytest.MonkeyPatch) -> Path:
    """The cim installed with this package. Never a different cim from PATH."""
    monkeypatch.delenv("ADICIM_CIM_BIN", raising=False)
    for directory in _binary._script_dirs():
        candidate = directory / _binary.EXE_NAME
        if candidate.is_file():
            return candidate
    pytest.skip("the bundled cim executable is not installed in this environment")


@pytest.fixture
def cim_env(tmp_path: Path) -> dict[str, str]:
    """An empty home directory, so the user's cim config and mirror are not touched."""
    home = tmp_path / "home"
    home.mkdir()
    return {"HOME": str(home), "USERPROFILE": str(home), "XDG_CONFIG_HOME": str(home / ".config")}


def _git(*args: str, cwd: Path) -> None:
    subprocess.run(
        ["git", "-c", "user.name=test", "-c", "user.email=test@example.com", *args],
        cwd=cwd,
        check=True,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )


@pytest.fixture
def manifest_source(tmp_path: Path) -> Path:
    """A manifest source with one target, `demo`, cloning two local git repositories."""
    if shutil.which("git") is None:
        pytest.skip("git is not installed")
    repos = tmp_path / "upstream"
    for name in ("repo_a", "repo_b"):
        repo = repos / name
        repo.mkdir(parents=True)
        _git("init", "-q", "-b", "main", cwd=repo)
        (repo / "README").write_text(f"{name}\n")
        _git("add", ".", cwd=repo)
        _git("commit", "-q", "-m", "init", cwd=repo)

    source = tmp_path / "manifests"
    target = source / "targets" / "demo"
    target.mkdir(parents=True)
    (target / "sdk.yml").write_text(
        f"""\
gits:
  - name: repo_a
    url: {(repos / "repo_a").as_uri()}
    commit: main
    group: core
  - name: repo_b
    url: {(repos / "repo_b").as_uri()}
    commit: main
    git_depends_on: [repo_a]
    group: extra

build:
  - echo FLAVOUR=${{{{ FLAVOUR }}}} > build.out

variables:
  FLAVOUR: plain
"""
    )
    return source
