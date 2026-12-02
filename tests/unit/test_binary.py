from __future__ import annotations

import stat
from importlib.metadata import distribution
from pathlib import Path

import pytest

import adicim
from adicim import _binary
from tests.conftest import posix_only


def _make_exe(path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("#!/bin/sh\nexit 0\n")
    path.chmod(path.stat().st_mode | stat.S_IXUSR)
    return path


def test_explicit_path_wins(tmp_path, monkeypatch):
    explicit = _make_exe(tmp_path / "a" / "cim")
    monkeypatch.setenv("ADICIM_CIM_BIN", str(_make_exe(tmp_path / "b" / "cim")))
    assert adicim.find_cim_bin(explicit) == explicit


def test_explicit_path_missing_raises(tmp_path):
    with pytest.raises(adicim.CimNotFoundError, match="nope"):
        adicim.find_cim_bin(tmp_path / "nope")


def test_env_var_beats_installed_and_path(tmp_path, monkeypatch):
    env_exe = _make_exe(tmp_path / "env" / "cim")
    monkeypatch.setenv("ADICIM_CIM_BIN", str(env_exe))
    assert adicim.find_cim_bin() == env_exe


def test_env_var_pointing_nowhere_raises(tmp_path, monkeypatch):
    monkeypatch.setenv("ADICIM_CIM_BIN", str(tmp_path / "gone"))
    with pytest.raises(adicim.CimNotFoundError, match="ADICIM_CIM_BIN"):
        adicim.find_cim_bin()


def _versioned_exe(path: Path, version: str, commit: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(f"#!/bin/sh\nprintf 'cim: v{version}\\n  SHA256: 00\\n  Commit: {commit}\\n'\n")
    path.chmod(path.stat().st_mode | stat.S_IXUSR)
    return path


def test_bundled_executable_beats_path(tmp_path, monkeypatch):
    bundled = _make_exe(tmp_path / "bundled" / _binary.EXE_NAME)
    path_exe = _make_exe(tmp_path / "onpath" / _binary.EXE_NAME)
    monkeypatch.delenv("ADICIM_CIM_BIN", raising=False)
    monkeypatch.setattr(_binary, "bundled_cim", lambda: bundled)
    monkeypatch.setenv("PATH", str(path_exe.parent))
    assert adicim.find_cim_bin() == bundled


@posix_only
def test_falls_back_to_a_matching_cim_on_path(tmp_path, monkeypatch):
    path_exe = _versioned_exe(
        tmp_path / "onpath" / _binary.EXE_NAME, adicim.CIM_VERSION, adicim.CIM_COMMIT
    )
    monkeypatch.delenv("ADICIM_CIM_BIN", raising=False)
    monkeypatch.setattr(_binary, "bundled_cim", lambda: None)
    monkeypatch.setenv("PATH", f"{path_exe.parent}:/usr/bin:/bin")
    assert adicim.find_cim_bin() == path_exe


@posix_only
def test_a_different_cim_on_path_is_never_used_silently(tmp_path, monkeypatch):
    """An old system cim lacks flags this package passes: refuse it and say why."""
    stale = _versioned_exe(tmp_path / "onpath" / _binary.EXE_NAME, "1.2.0", "94f13f2c")
    monkeypatch.delenv("ADICIM_CIM_BIN", raising=False)
    monkeypatch.setattr(_binary, "bundled_cim", lambda: None)
    monkeypatch.setenv("PATH", f"{stale.parent}:/usr/bin:/bin")
    with pytest.raises(adicim.CimNotFoundError, match="1.2.0") as excinfo:
        adicim.find_cim_bin()
    assert "ADICIM_CIM_BIN" in str(excinfo.value)
    # naming it explicitly is the opt-in
    monkeypatch.setenv("ADICIM_CIM_BIN", str(stale))
    assert adicim.find_cim_bin() == stale


def test_nothing_found_raises(tmp_path, monkeypatch):
    monkeypatch.delenv("ADICIM_CIM_BIN", raising=False)
    monkeypatch.setattr(_binary, "bundled_cim", lambda: None)
    monkeypatch.setenv("PATH", str(tmp_path / "alsoempty"))
    with pytest.raises(adicim.CimNotFoundError):
        adicim.find_cim_bin()


def test_bundled_lookup_never_leaves_this_installation(monkeypatch):
    """Only the file this distribution installed counts as bundled, wherever PATH points."""
    found = _binary.bundled_cim()
    if found is None:
        pytest.skip("the bundled cim executable is not installed in this environment")
    assert found.name == _binary.EXE_NAME
    assert found.is_absolute()
    recorded = [f for f in distribution("pyadi-cim").files if f.name == _binary.EXE_NAME]
    assert [Path(f.locate()).resolve() for f in recorded] == [found.resolve()]


def test_explicit_relative_path_is_made_absolute(tmp_path, monkeypatch):
    _make_exe(tmp_path / "cim")
    monkeypatch.chdir(tmp_path)
    assert adicim.find_cim_bin("cim") == tmp_path / "cim"


def test_cim_version_parses_three_lines(fake_cim, monkeypatch):
    monkeypatch.setenv(
        "FAKE_CIM_STDOUT",
        "cim: v1.2.7\n  SHA256: " + "ab" * 32 + "\n  Commit: f9b3dacd\n",
    )
    info = adicim.cim_version()
    assert info == adicim.CimVersion(version="1.2.7", sha256="ab" * 32, commit="f9b3dacd")
    assert fake_cim.last["argv"] == ["--version"]


def test_cim_version_rejects_garbage(fake_cim, monkeypatch):
    monkeypatch.setenv("FAKE_CIM_STDOUT", "something else\n")
    with pytest.raises(adicim.CimError, match="--version"):
        adicim.cim_version()
