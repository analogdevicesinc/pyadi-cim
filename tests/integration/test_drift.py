"""Guards against the wrapper drifting from the cim it ships with."""

from __future__ import annotations

import re
import subprocess
from pathlib import Path

import pytest
from packaging.version import Version

import adicim
from tests.conftest import make_workspace

REPO = Path(__file__).resolve().parents[2]


def _exercise_every_option(ws: adicim.Workspace, tmp: Path) -> None:
    """Call every typed command with every option it can emit."""
    groups = {"include_group": ["a"], "exclude_group": ["b"]}
    adicim.init(
        "t",
        workspace=ws.path,
        source="s",
        manifest_path="m/sdk.yml",
        version="v",
        no_mirror=True,
        mirror=tmp,
        match="x",
        verbose=True,
        cert_validation="auto",
        force=True,
        install=True,
        full=True,
        no_sudo=True,
        symlink=True,
        **groups,
    )
    adicim.list_targets(source="s")
    adicim.list_target_versions("t", source="s")
    ws.makefile(no_dividers=True, **groups)
    ws.update(
        no_mirror=True,
        mirror=tmp,
        match="x",
        all=True,
        verbose=True,
        cert_validation="auto",
        **groups,
    )
    ws.foreach("true", match="x", **groups)
    with pytest.raises(adicim.CimError):  # the fake cim does not edit sdk.yml
        ws.add("n", "u", "c")
    ws.install_os_deps(no_sudo=True)
    ws.install_pip(force=True, symlink=True, profile="p", cert_validation="auto", **groups)
    ws.install_pip(repair=True)
    ws.install_toolchains(force=True, symlink=True, verbose=True, cert_validation="auto")
    ws.install_tools(all=True, force=True)


def _emitted_flags(calls: list[dict]) -> dict[tuple[str, ...], set[str]]:
    """Map each subcommand path to the long flags the wrapper passed to it."""
    emitted: dict[tuple[str, ...], set[str]] = {}
    for call in calls:
        argv = call["argv"]
        path = [argv[0]]
        if argv[0] == "install":
            path.append(argv[1])
        flags = set()
        for token in argv[len(path) :]:
            if token == "--":
                break
            if token.startswith("--"):
                flags.add(token)
        emitted.setdefault(tuple(path), set()).update(flags)
    return emitted


def test_every_flag_the_wrapper_emits_exists_in_the_bundled_cim(
    fake_cim, tmp_path, monkeypatch, request
):
    workspace = make_workspace(tmp_path / "ws")
    monkeypatch.setenv("FAKE_CIM_WRITE", "Makefile")
    monkeypatch.setenv("FAKE_CIM_STDOUT", '{"targets": [], "versions": []}')
    _exercise_every_option(adicim.Workspace(workspace), tmp_path)
    emitted = _emitted_flags(fake_cim.calls)
    assert set(emitted) == {
        ("init",),
        ("list-targets",),
        ("makefile",),
        ("update",),
        ("foreach",),
        ("add",),
        ("install", "os-deps"),
        ("install", "pip"),
        ("install", "toolchains"),
        ("install", "tools"),
    }

    real_cim = request.getfixturevalue("real_cim")
    missing = []
    for path, flags in sorted(emitted.items()):
        help_text = adicim.run(*path, "--help", cim=real_cim, capture=True).stdout
        known = set(re.findall(r"(?<![\w-])--[a-z][a-z-]*", help_text))
        missing += [f"cim {' '.join(path)} {flag}" for flag in sorted(flags - known)]
    assert not missing, f"flags the wrapper emits that this cim does not accept: {missing}"


def test_binary_and_extension_are_built_from_the_same_cim(real_cim):
    info = adicim.cim_version(real_cim)
    assert info.version == adicim.CIM_VERSION
    assert info.commit == adicim.CIM_COMMIT, (
        "the cim executable and the extension come from different cim commits"
    )
    assert adicim.CIM_COMMIT != "unknown"
    assert not info.commit.endswith("-dirty"), "cim was built from a modified source tree"


def test_package_version_tracks_the_cim_version():
    package = Version(adicim.__version__)
    cim = Version(adicim.CIM_VERSION)
    if package.is_devrelease or package.is_prerelease:
        # Built from unreleased cim: must not claim to be an existing cim release.
        assert package.release > cim.release
    else:
        assert package.release == cim.release


@pytest.mark.skipif(not (REPO / "vendor/cim/.git").exists(), reason="not a source checkout")
def test_extension_matches_the_pinned_submodule():
    head = subprocess.run(
        ["git", "rev-parse", "--short=8", "HEAD"],
        cwd=REPO / "vendor/cim",
        check=True,
        capture_output=True,
        text=True,
    ).stdout.strip()
    assert adicim.CIM_COMMIT == head
    cargo = (REPO / "vendor/cim/dsdk-cli/Cargo.toml").read_text()
    assert f'version = "{adicim.CIM_VERSION}"' in cargo
