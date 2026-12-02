from __future__ import annotations

import io
import subprocess

import pytest

import adicim
from tests.conftest import posix_only


def test_run_passes_args_cwd_and_closes_stdin(fake_cim, tmp_path):
    result = adicim.run("makefile", "--no-dividers", cwd=tmp_path)
    assert isinstance(result, subprocess.CompletedProcess)
    assert result.returncode == 0
    call = fake_cim.last
    assert call["argv"] == ["makefile", "--no-dividers"]
    assert call["cwd"] == str(tmp_path.resolve())
    assert call["stdin_is_devnull"] is True


def test_run_accepts_pathlike_args(fake_cim, tmp_path):
    adicim.run("init", "--workspace", tmp_path / "ws")
    assert fake_cim.last["argv"] == ["init", "--workspace", str(tmp_path / "ws")]


def test_run_explicit_binary_overrides_env(fake_cim, tmp_path, monkeypatch):
    monkeypatch.setenv("ADICIM_CIM_BIN", str(tmp_path / "missing"))
    adicim.run("makefile", cim=fake_cim.path)
    assert fake_cim.last["argv"] == ["makefile"]


def test_run_env_is_merged_over_os_environ(fake_cim):
    adicim.run("makefile", env={"FAKE_CIM_MARKER": "yes"})
    assert fake_cim.last["env_marker"] == "yes"


def test_capture_returns_text(fake_cim, monkeypatch):
    monkeypatch.setenv("FAKE_CIM_STDOUT", "hello\n")
    monkeypatch.setenv("FAKE_CIM_STDERR", "warn\n")
    result = adicim.run("list-targets", capture=True)
    assert result.stdout == "hello\n"
    assert result.stderr == "warn\n"


def test_stdout_can_be_redirected_to_a_file_object(fake_cim, monkeypatch, tmp_path):
    monkeypatch.setenv("FAKE_CIM_STDOUT", "to-file\n")
    with open(tmp_path / "out.txt", "w+") as fh:
        adicim.run("makefile", stdout=fh)
        fh.seek(0)
        assert fh.read() == "to-file\n"


def test_capture_and_stdout_together_is_an_error(fake_cim):
    with pytest.raises(ValueError, match="capture"):
        adicim.run("makefile", capture=True, stdout=io.StringIO())


def test_nonzero_exit_raises_command_error(fake_cim, monkeypatch):
    monkeypatch.setenv("FAKE_CIM_RC", "3")
    monkeypatch.setenv("FAKE_CIM_STDERR", "boom\n")
    with pytest.raises(adicim.CimCommandError) as excinfo:
        adicim.run("init", "-t", "x", capture=True)
    err = excinfo.value
    assert err.returncode == 3
    assert err.argv[1:] == ["init", "-t", "x"]
    assert err.argv[0] == str(fake_cim.path)
    assert err.stderr == "boom\n"
    assert "exit status 3" in str(err)
    assert "boom" in str(err)
    assert isinstance(err, adicim.CimError)


def test_nonzero_exit_without_capture_has_no_output(fake_cim, monkeypatch):
    monkeypatch.setenv("FAKE_CIM_RC", "1")
    with pytest.raises(adicim.CimCommandError) as excinfo:
        adicim.run("update")
    assert excinfo.value.stdout is None
    assert excinfo.value.stderr is None


def test_check_false_returns_the_failure(fake_cim, monkeypatch):
    monkeypatch.setenv("FAKE_CIM_RC", "2")
    assert adicim.run("update", check=False).returncode == 2


def test_missing_binary_raises_not_found(tmp_path):
    with pytest.raises(adicim.CimNotFoundError):
        adicim.run("makefile", cim=tmp_path / "no-such-cim")


@posix_only
def test_timeout_raises_cim_error(tmp_path):
    sleeper = tmp_path / "cim"
    sleeper.write_text("#!/bin/sh\nsleep 5\n")
    sleeper.chmod(0o755)
    with pytest.raises(adicim.CimError, match="timed out"):
        adicim.run("update", cim=sleeper, timeout=0.2)


def test_missing_working_directory_is_reported_as_such(fake_cim, tmp_path):
    """Not as a missing cim: the OS raises the same error for both."""
    with pytest.raises(adicim.CimError, match="working directory") as excinfo:
        adicim.run("makefile", cwd=tmp_path / "no-such-workspace")
    assert not isinstance(excinfo.value, adicim.CimNotFoundError)
    assert fake_cim.calls == []


@posix_only
def test_output_that_is_not_utf8_does_not_crash(tmp_path):
    """git and build tools print whatever bytes they like; the command already ran."""
    noisy = tmp_path / "cim"
    noisy.write_text("#!/bin/sh\nprintf 'caf\\351 \\377\\376 ok\\n'\nprintf 'err \\377\\n' >&2\n")
    noisy.chmod(0o755)
    result = adicim.run("update", cim=noisy, capture=True)
    assert result.stdout.endswith("ok\n")
    assert result.stderr.startswith("err")


@posix_only
def test_relative_binary_path_survives_a_different_cwd(fake_cim, tmp_path, monkeypatch):
    monkeypatch.chdir(fake_cim.path.parent)
    other = tmp_path / "elsewhere"
    other.mkdir()
    adicim.run("makefile", cim="./cim", cwd=other)
    assert fake_cim.last["cwd"] == str(other.resolve())
