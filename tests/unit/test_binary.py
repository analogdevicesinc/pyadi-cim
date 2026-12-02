from __future__ import annotations

import os
import stat
from pathlib import Path

import pytest

import adicim
from adicim import _binary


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


def test_scripts_dir_beats_path(tmp_path, monkeypatch):
    scripts_exe = _make_exe(tmp_path / "scripts" / _binary.EXE_NAME)
    path_exe = _make_exe(tmp_path / "onpath" / _binary.EXE_NAME)
    monkeypatch.delenv("ADICIM_CIM_BIN", raising=False)
    monkeypatch.setattr(_binary, "_script_dirs", lambda: [scripts_exe.parent])
    monkeypatch.setenv("PATH", str(path_exe.parent))
    assert adicim.find_cim_bin() == scripts_exe


def test_falls_back_to_path(tmp_path, monkeypatch):
    path_exe = _make_exe(tmp_path / "onpath" / _binary.EXE_NAME)
    monkeypatch.delenv("ADICIM_CIM_BIN", raising=False)
    monkeypatch.setattr(_binary, "_script_dirs", lambda: [tmp_path / "empty"])
    monkeypatch.setenv("PATH", str(path_exe.parent))
    assert adicim.find_cim_bin() == path_exe


def test_nothing_found_raises(tmp_path, monkeypatch):
    monkeypatch.delenv("ADICIM_CIM_BIN", raising=False)
    monkeypatch.setattr(_binary, "_script_dirs", lambda: [tmp_path / "empty"])
    monkeypatch.setenv("PATH", str(tmp_path / "alsoempty"))
    with pytest.raises(adicim.CimNotFoundError):
        adicim.find_cim_bin()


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


def test_script_dirs_are_existing_or_plausible_paths():
    dirs = _binary._script_dirs()
    assert dirs, "at least the interpreter's scripts directory is a candidate"
    assert all(isinstance(d, Path) for d in dirs)
    assert os.path.isabs(dirs[0])
