"""Every typed command builds the argv cim's clap definitions expect."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

import adicim
from tests.conftest import make_workspace, posix_only


def test_init_matches_the_call_pyadi_dt_makes_today(fake_cim, tmp_path):
    """pyadi-dt: cim init --target adi-linux --source S --version V --workspace W --yes"""
    workspace = tmp_path / "ws"
    sha = "6efed11c826f35f5e3a5da3c10ebd54c309f25fa"
    ws = adicim.init(
        "adi-linux",
        source="https://github.com/tfcollins/datax-manifests.git",
        version=sha,
        workspace=workspace,
    )
    assert fake_cim.last["argv"] == [
        "init",
        "--target",
        "adi-linux",
        "--source",
        "https://github.com/tfcollins/datax-manifests.git",
        "--version",
        sha,
        "--workspace",
        str(workspace),
        "--yes",
    ]
    assert isinstance(ws, adicim.Workspace)
    assert ws.path == workspace


def test_init_all_options(fake_cim, tmp_path):
    adicim.init(
        "t",
        workspace=tmp_path / "ws",
        manifest_path="boards/a/sdk.yml",
        no_mirror=True,
        mirror=tmp_path / "mirror",
        match="^linux",
        include_group=["kernel", "boot"],
        exclude_group="docs",
        verbose=True,
        cert_validation="relaxed",
        force=True,
        install=True,
        full=True,
        no_sudo=True,
        symlink=True,
    )
    assert fake_cim.last["argv"] == [
        "init",
        "--target",
        "t",
        "--manifest-path",
        "boards/a/sdk.yml",
        "--workspace",
        str(tmp_path / "ws"),
        "--no-mirror",
        "--mirror",
        str(tmp_path / "mirror"),
        "--match",
        "^linux",
        "--include-group",
        "kernel,boot",
        "--exclude-group",
        "docs",
        "--verbose",
        "--cert-validation",
        "relaxed",
        "--yes",
        "--force",
        "--install",
        "--full",
        "--no-sudo",
        "--symlink",
    ]


def test_init_requires_a_workspace(fake_cim):
    with pytest.raises(TypeError):
        adicim.init("adi-linux")  # type: ignore[call-arg]
    assert fake_cim.calls == []


def test_init_failure_raises_and_returns_no_workspace(fake_cim, tmp_path, monkeypatch):
    monkeypatch.setenv("FAKE_CIM_RC", "1")
    with pytest.raises(adicim.CimCommandError):
        adicim.init("nope", workspace=tmp_path / "ws")


def test_init_forwards_runner_options(fake_cim, tmp_path, monkeypatch):
    monkeypatch.setenv("FAKE_CIM_STDOUT", "cloning\n")
    make_workspace(tmp_path / "ws")  # the fake cim does not create it
    monkeypatch.setenv("FAKE_CIM_WRITE", "Makefile")
    with open(tmp_path / "log.txt", "w+") as fh:
        ws = adicim.init("t", workspace=tmp_path / "ws", stdout=fh, env={"FAKE_CIM_MARKER": "m"})
        fh.seek(0)
        assert fh.read() == "cloning\n"
    assert fake_cim.last["env_marker"] == "m"
    # the workspace remembers the binary and environment it was created with
    ws.makefile()
    assert fake_cim.last["env_marker"] == "m"


@pytest.fixture
def ws(fake_cim, tmp_path, monkeypatch) -> adicim.Workspace:
    monkeypatch.setenv("FAKE_CIM_WRITE", "Makefile")
    return adicim.Workspace(make_workspace(tmp_path / "ws"))


def test_workspace_commands_run_inside_the_workspace(fake_cim, ws):
    ws.makefile()
    assert fake_cim.last["argv"] == ["makefile"]
    assert fake_cim.last["cwd"] == str(ws.path.resolve())


def test_workspace_uses_explicit_binary(fake_cim, tmp_path, monkeypatch):
    monkeypatch.delenv("ADICIM_CIM_BIN")
    monkeypatch.setenv("FAKE_CIM_WRITE", "Makefile")
    path = make_workspace(tmp_path / "ws2")
    adicim.Workspace(path, cim=fake_cim.path).makefile()
    assert fake_cim.last["argv"] == ["makefile"]


def test_makefile_options(fake_cim, ws):
    ws.makefile(no_dividers=True, include_group=["a", "b"], exclude_group=["c"])
    assert fake_cim.last["argv"] == [
        "makefile",
        "--no-dividers",
        "--include-group",
        "a,b",
        "--exclude-group",
        "c",
    ]


def test_update_options(fake_cim, ws, tmp_path):
    ws.update()
    assert fake_cim.last["argv"] == ["update"]
    ws.update(
        no_mirror=True,
        mirror=tmp_path,
        match="x",
        include_group="a",
        exclude_group="b",
        all=True,
        verbose=True,
        cert_validation="auto",
    )
    assert fake_cim.last["argv"] == [
        "update",
        "--no-mirror",
        "--mirror",
        str(tmp_path),
        "--match",
        "x",
        "--include-group",
        "a",
        "--exclude-group",
        "b",
        "--all",
        "--verbose",
        "--cert-validation",
        "auto",
    ]


def test_foreach(fake_cim, ws):
    ws.foreach("git status --short", match="linux", include_group=["k"], exclude_group=["d"])
    assert fake_cim.last["argv"] == [
        "foreach",
        "--match",
        "linux",
        "--include-group",
        "k",
        "--exclude-group",
        "d",
        "--",
        "git status --short",
    ]


def test_add_builds_the_right_command(fake_cim, ws):
    """The fake cim reports success without touching sdk.yml: that must not pass as an add."""
    with pytest.raises(adicim.CimError, match="libiio"):
        ws.add("libiio", "https://github.com/analogdevicesinc/libiio.git", "v0.26")
    assert fake_cim.last["argv"] == [
        "add",
        "--name",
        "libiio",
        "--url",
        "https://github.com/analogdevicesinc/libiio.git",
        "--commit",
        "v0.26",
    ]


def test_add_refuses_a_name_that_is_already_there(fake_cim, tmp_path):
    ws = adicim.Workspace(
        make_workspace(tmp_path / "w", "gits:\n  - name: a\n    url: u\n    commit: c\n")
    )
    with pytest.raises(adicim.CimError, match="already"):
        ws.add("a", "https://example.com/other.git", "main")
    assert fake_cim.calls == []


@pytest.mark.parametrize(
    "call",
    [
        lambda ws: ws.makefile(),
        lambda ws: ws.update(),
        lambda ws: ws.foreach("true"),
        lambda ws: ws.add("n", "u", "c"),
        lambda ws: ws.install_pip(),
        lambda ws: ws.install_toolchains(),
        lambda ws: ws.install_os_deps(),
        lambda ws: ws.install_tools(all=True),
    ],
)
def test_typed_commands_refuse_a_directory_that_is_not_a_workspace(fake_cim, tmp_path, call):
    """cim prints 'Not in a workspace' and exits 0; the wrapper must not report success."""
    plain = tmp_path / "plain"
    plain.mkdir()
    with pytest.raises(adicim.CimError, match="not a cim workspace"):
        call(adicim.Workspace(plain))
    assert fake_cim.calls == []


@pytest.mark.parametrize("call", [lambda ws: ws.makefile(), lambda ws: ws.update()])
def test_commands_refuse_an_unreadable_manifest(fake_cim, tmp_path, call):
    """cim exits 0 when sdk.yml does not parse; the wrapper must raise instead."""
    ws = adicim.Workspace(make_workspace(tmp_path / "w", "gits:\n  - name: only-a-name\n"))
    with pytest.raises(adicim.ManifestError):
        call(ws)
    assert fake_cim.calls == []


def test_makefile_that_writes_nothing_is_an_error(fake_cim, tmp_path):
    ws = adicim.Workspace(make_workspace(tmp_path / "w"))  # fake cim writes no Makefile here
    with pytest.raises(adicim.CimError, match="Makefile"):
        ws.makefile()


def test_workspace_run_stays_an_unchecked_escape_hatch(fake_cim, tmp_path):
    plain = tmp_path / "plain"
    plain.mkdir()
    adicim.Workspace(plain).run("config", "--list")
    assert fake_cim.last["argv"] == ["config", "--list"]


def test_install_os_deps_never_prompts(fake_cim, ws):
    ws.install_os_deps()
    assert fake_cim.last["argv"] == ["install", "os-deps", "--yes"]
    ws.install_os_deps(no_sudo=True)
    assert fake_cim.last["argv"] == ["install", "os-deps", "--yes", "--no-sudo"]


def test_install_pip(fake_cim, ws):
    ws.install_pip(profile="dev")
    assert fake_cim.last["argv"] == ["install", "pip", "--profile", "dev"]
    ws.install_pip(
        force=True,
        symlink=True,
        profile="p",
        include_group="a",
        exclude_group="b",
        cert_validation="strict",
    )
    assert fake_cim.last["argv"] == [
        "install",
        "pip",
        "--force",
        "--symlink",
        "--profile",
        "p",
        "--include-group",
        "a",
        "--exclude-group",
        "b",
        "--cert-validation",
        "strict",
    ]
    ws.install_pip(repair=True)
    assert fake_cim.last["argv"] == ["install", "pip", "--repair"]


def test_install_pip_repair_conflicts_are_caught_before_running(fake_cim, ws):
    with pytest.raises(ValueError, match="repair"):
        ws.install_pip(repair=True, profile="dev")
    assert fake_cim.calls == []


def test_install_toolchains(fake_cim, ws):
    ws.install_toolchains(force=True, symlink=True, verbose=True, cert_validation="auto")
    assert fake_cim.last["argv"] == [
        "install",
        "toolchains",
        "--force",
        "--symlink",
        "--verbose",
        "--cert-validation",
        "auto",
    ]


def test_install_tools(fake_cim, ws):
    ws.install_tools("renode")
    assert fake_cim.last["argv"] == ["install", "tools", "renode"]
    ws.install_tools(all=True, force=True)
    assert fake_cim.last["argv"] == ["install", "tools", "--all", "--force"]


def test_install_tools_needs_a_name_or_all(fake_cim, ws):
    with pytest.raises(ValueError, match="name"):
        ws.install_tools()
    with pytest.raises(ValueError, match="name"):
        ws.install_tools("x", all=True)
    assert fake_cim.calls == []


def test_workspace_run_is_the_escape_hatch(fake_cim, ws):
    ws.run("docs", "build", "--format", "html")
    assert fake_cim.last["argv"] == ["docs", "build", "--format", "html"]
    assert fake_cim.last["cwd"] == str(ws.path.resolve())


def test_command_failure_inside_workspace(fake_cim, ws, monkeypatch):
    monkeypatch.setenv("FAKE_CIM_RC", "4")
    with pytest.raises(adicim.CimCommandError) as excinfo:
        ws.update()
    assert excinfo.value.returncode == 4


def _fake_make(tmp_path, monkeypatch, body: str) -> Path:
    fake_make = tmp_path / "makebin" / "make"
    fake_make.parent.mkdir()
    fake_make.write_text(f"#!{sys.executable}\n{body}")
    fake_make.chmod(0o755)
    monkeypatch.setenv("PATH", f"{fake_make.parent}:/usr/bin:/bin")
    return fake_make


RECORD_ARGV = (
    "import json, os, sys\nprint(json.dumps({'argv': sys.argv[1:], 'cwd': os.getcwd()}))\n"
)


@posix_only
def test_make_runs_make_with_variables(ws, tmp_path, monkeypatch):
    _fake_make(tmp_path, monkeypatch, RECORD_ARGV)
    result = ws.make(
        "sdk-build", jobs=8, capture=True, KERNEL_RELEASE="2026_R1", KERNEL_OUTPUT=Path("/tmp/out")
    )
    call = json.loads(result.stdout)
    assert call["argv"] == ["-j8", "sdk-build", "KERNEL_RELEASE=2026_R1", "KERNEL_OUTPUT=/tmp/out"]
    assert call["cwd"] == str(ws.path.resolve())


@posix_only
def test_make_runner_options_are_not_make_variables(ws, tmp_path, monkeypatch):
    """capture=, timeout=, check= ... steer the run; they must never reach make."""
    _fake_make(tmp_path, monkeypatch, RECORD_ARGV)
    result = ws.make("all", capture=True, timeout=30, check=False)
    assert json.loads(result.stdout)["argv"] == ["all"]


@posix_only
def test_make_variables_mapping_allows_any_name(ws, tmp_path, monkeypatch):
    _fake_make(tmp_path, monkeypatch, RECORD_ARGV)
    result = ws.make("all", capture=True, variables={"capture": "yes", "V": 1}, W=2)
    assert json.loads(result.stdout)["argv"] == ["all", "capture=yes", "V=1", "W=2"]


@posix_only
def test_make_failure_raises_command_error(ws, tmp_path, monkeypatch):
    _fake_make(tmp_path, monkeypatch, "import sys\nsys.exit(2)\n")
    with pytest.raises(adicim.CimCommandError) as excinfo:
        ws.make("sdk-build")
    assert excinfo.value.returncode == 2
    assert excinfo.value.argv[-1] == "sdk-build"


def test_missing_make_is_not_reported_as_a_missing_cim(ws, tmp_path, monkeypatch):
    monkeypatch.setenv("PATH", str(tmp_path / "empty"))
    with pytest.raises(adicim.CimError, match="make") as excinfo:
        ws.make("all")
    assert not isinstance(excinfo.value, adicim.CimNotFoundError)


def test_list_targets_from_a_source_uses_json(fake_cim, monkeypatch):
    monkeypatch.setenv(
        "FAKE_CIM_STDOUT",
        json.dumps({"source": "https://x/y.git", "kind": "default", "targets": ["a", "b"]}),
    )
    assert adicim.list_targets(source="https://x/y.git") == ["a", "b"]
    assert fake_cim.last["argv"] == [
        "list-targets",
        "--source",
        "https://x/y.git",
        "--format",
        "json",
    ]


def test_list_target_versions(fake_cim, monkeypatch):
    monkeypatch.setenv(
        "FAKE_CIM_STDOUT",
        json.dumps({"target": "a", "source": "https://x/y.git", "versions": ["v1", "main"]}),
    )
    assert adicim.list_target_versions("a", source="https://x/y.git") == ["v1", "main"]
    assert fake_cim.last["argv"] == [
        "list-targets",
        "--source",
        "https://x/y.git",
        "--target",
        "a",
        "--format",
        "json",
    ]


def test_list_targets_bad_json_is_a_cim_error(fake_cim, monkeypatch):
    monkeypatch.setenv("FAKE_CIM_STDOUT", "Available targets:\n - a\n")
    with pytest.raises(adicim.CimError, match="JSON"):
        adicim.list_targets(source="https://x/y.git")


def test_list_targets_needs_exactly_one_of_repo_or_source(fake_cim):
    with pytest.raises(TypeError):
        adicim.list_targets()
    with pytest.raises(TypeError):
        adicim.list_targets("some/dir", source="https://x/y.git")
