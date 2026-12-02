"""Manifests, dependency files and workspace markers through cim's own library."""

from __future__ import annotations

import dataclasses
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

import adicim
from adicim import manifest as m


@pytest.fixture
def base(fixtures) -> adicim.Manifest:
    return adicim.load_manifest(fixtures / "manifests/targets/base/sdk.yml")


def test_load_manifest_returns_typed_objects(base):
    assert isinstance(base, adicim.Manifest)
    assert [g.name for g in base.gits] == ["linux", "hdl", "tools"]
    linux, hdl, tools = base.gits
    assert isinstance(linux, adicim.GitRepo)
    assert linux.url == "https://example.com/linux.git"
    assert linux.commit == "v6.1"
    assert linux.build == ("make defconfig", "make")
    assert linux.group == ("kernel",)  # a bare string is one group
    assert linux.git_depends_on is None
    assert hdl.commit == "20231"  # numeric commits stay strings
    assert hdl.build_depends_on == ("linux",)  # `depends_on` is cim's alias
    assert hdl.python_deps == ("requirements.txt",)
    assert hdl.documentation_dir == "docs"
    assert hdl.group == ("fpga", "docs")
    assert tools.build is None


def test_load_manifest_sections(base):
    (tc,) = base.toolchains
    assert isinstance(tc, adicim.Toolchain)
    assert (tc.name, tc.destination, tc.strip_components) == ("gcc-arm", "toolchains/gcc", 1)
    assert tc.environment == {"CROSS_COMPILE": "arm-none-eabi-"}
    assert tc.post_install_commands == ("echo done",)

    (cf,) = base.copy_files
    assert (cf.source, cf.dest, cf.cache) == ("build.py", "scripts/build.py", False)

    (step,) = base.install
    assert (step.name, step.sentinel) == ("renode", True)
    assert step.depends_on_gits == ("tools",)

    assert base.makefile_include == ("include extra.mk",)
    assert base.variables == {"PLATFORM": "zynq", "JOBS": "4"}
    assert base.build == adicim.Phase(commands=("make all",), depends_on=("linux",))
    assert base.test == adicim.Phase(commands=("make test",))
    assert base.clean is None
    assert base.phases == ("envsetup", "build", "test")
    assert base.build_folder == "out"
    assert base.direnv == adicim.Direnv(used=True, venv_path=".venv")
    assert base.extends is None


def test_manifests_are_immutable(base):
    with pytest.raises(dataclasses.FrozenInstanceError):
        base.build_folder = "elsewhere"  # type: ignore[misc]


def test_load_manifest_accepts_str_and_path(fixtures):
    path = fixtures / "manifests/targets/base/sdk.yml"
    assert adicim.load_manifest(str(path)) == adicim.load_manifest(path)


def test_missing_file_is_a_manifest_error(tmp_path):
    with pytest.raises(adicim.ManifestError, match="not found"):
        adicim.load_manifest(tmp_path / "sdk.yml")


def test_invalid_manifest_is_a_manifest_error(tmp_path):
    bad = tmp_path / "sdk.yml"
    bad.write_text("gits:\n  - name: only-a-name\n")
    with pytest.raises(adicim.ManifestError):
        adicim.load_manifest(bad)
    assert issubclass(adicim.ManifestError, adicim.CimError)


def test_extends_is_resolved_inside_a_workspace(fixtures):
    merged = adicim.load_manifest(fixtures / "workspace/sdk.yml")
    assert [g.name for g in merged.gits] == ["linux", "hdl", "tools", "app"]
    assert merged.variables == {"PLATFORM": "zynqmp", "JOBS": "4"}  # derived wins
    assert merged.toolchains and merged.toolchains[0].name == "gcc-arm"  # inherited


def test_extends_can_be_left_unresolved(fixtures):
    raw = adicim.load_manifest(fixtures / "workspace/sdk.yml", resolve_extends=False)
    assert [g.name for g in raw.gits] == ["app"]
    assert raw.extends == adicim.Extends(target="base")


def test_extends_in_a_source_repo_needs_the_base(fixtures):
    """A raw source-repo manifest has no .cim/target-overlays to resolve from."""
    path = fixtures / "manifests/targets/app/sdk.yml"
    with pytest.raises(adicim.ManifestError, match="base"):
        adicim.load_manifest(path)
    assert adicim.load_manifest(path, resolve_extends=False).extends.target == "base"


def test_apply_overlay_merges_like_cim(fixtures, base):
    derived = adicim.load_manifest(
        fixtures / "manifests/targets/app/sdk.yml", resolve_extends=False
    )
    merged = adicim.apply_overlay(base, derived)
    assert merged == dataclasses.replace(
        adicim.load_manifest(fixtures / "workspace/sdk.yml"), extends=merged.extends
    )
    assert [g.name for g in merged.gits] == ["linux", "hdl", "tools", "app"]


def test_list_targets_in_a_targets_layout(fixtures):
    targets = adicim.list_targets(fixtures / "manifests")
    assert targets == [
        adicim.DiscoveredTarget(name="app", manifest_path=Path("targets/app/sdk.yml")),
        adicim.DiscoveredTarget(name="base", manifest_path=Path("targets/base/sdk.yml")),
    ]


def test_list_targets_honours_a_project_index(fixtures):
    targets = adicim.list_targets(fixtures / "indexed")
    assert {t.name: t.manifest_path.as_posix() for t in targets} == {
        "alpha": "boards/alpha/sdk.yml",
        "beta": "boards/beta/sdk.yml",
    }


def test_resolve_manifest_path(fixtures):
    assert adicim.resolve_manifest_path(fixtures / "indexed", "beta") == Path("boards/beta/sdk.yml")
    assert adicim.resolve_manifest_path(
        fixtures / "manifests", "anything", manifest_path="targets/base/sdk.yml"
    ) == Path("targets/base/sdk.yml")
    with pytest.raises(adicim.ManifestError, match="gamma"):
        adicim.resolve_manifest_path(fixtures / "indexed", "gamma")


def test_validate_manifest_accepts_a_good_manifest(base, fixtures):
    assert adicim.validate_manifest(base) is None
    assert adicim.validate_manifest(fixtures / "manifests/targets/base/sdk.yml") is None


def test_validate_manifest_rejects_a_dangling_dependency(base):
    broken = dataclasses.replace(
        base,
        gits=(*base.gits, adicim.GitRepo(name="x", url="u", commit="c", git_depends_on=("ghost",))),
    )
    with pytest.raises(adicim.ManifestError, match="ghost"):
        adicim.validate_manifest(broken)


def test_validate_manifest_rejects_a_cycle():
    a = adicim.GitRepo(name="a", url="u", commit="c", git_depends_on=("b",))
    b = adicim.GitRepo(name="b", url="u", commit="c", git_depends_on=("a",))
    with pytest.raises(adicim.ManifestError, match="(?i)circular"):
        adicim.validate_manifest(adicim.Manifest(gits=(a, b)))


def test_clone_order_groups_repositories_into_tiers(base):
    assert adicim.clone_order(base) == [["linux"], ["hdl"], ["tools"]]


def test_dump_manifest_round_trips(base, tmp_path):
    text = adicim.dump_manifest(base)
    assert "null" not in text  # unset fields are omitted, not written as null
    assert "python-deps:" in text
    out = tmp_path / "sdk.yml"
    out.write_text(text)
    assert adicim.load_manifest(out) == base


def test_manifest_from_dict_accepts_cims_shorthand():
    manifest = adicim.Manifest.from_dict(
        {
            "gits": [{"name": "a", "url": "u", "commit": 123, "build": "make", "group": "g"}],
            "extends": "base",
            "build": ["make"],
        }
    )
    (git,) = manifest.gits
    assert (git.commit, git.build, git.group) == ("123", ("make",), ("g",))
    assert manifest.extends == adicim.Extends(target="base")
    assert manifest.build == adicim.Phase(commands=("make",))


def test_manifest_from_dict_rejects_bad_data():
    with pytest.raises(adicim.ManifestError, match="url"):
        adicim.Manifest.from_dict({"gits": [{"name": "a"}]})


def test_to_dict_and_from_dict_round_trip(base):
    assert adicim.Manifest.from_dict(base.to_dict()) == base
    assert base.to_dict()["gits"][1]["python-deps"] == ["requirements.txt"]


def test_models_fail_loudly_on_fields_they_do_not_know():
    """If cim grows a field, the bindings must be updated rather than drop it silently."""
    data = adicim.GitRepo(name="a", url="u", commit="c").to_dict()
    data["brand_new_field"] = 1
    with pytest.raises(adicim.ManifestError, match="brand_new_field"):
        m.GitRepo._load(data)


def test_load_os_dependencies(fixtures):
    deps = adicim.load_os_dependencies(fixtures / "manifests/targets/base/os-dependencies.yml")
    distro = deps.platforms["linux-x86_64"]["ubuntu-24.04"]
    assert distro == adicim.DistroPackages(
        command="apt-get install", packages=("build-essential", "bc")
    )


def test_load_python_dependencies(fixtures):
    deps = adicim.load_python_dependencies(
        fixtures / "manifests/targets/base/python-dependencies.yml"
    )
    assert deps.default == "dev"
    assert deps.profiles["dev"] == adicim.PythonProfile(packages=("pytest", "ruff"))
    assert deps.profiles["docs"].requirements == ("docs/requirements.txt",)


def test_read_workspace_marker(fixtures):
    for target in (fixtures / "workspace", fixtures / "workspace/.workspace"):
        marker = adicim.read_workspace_marker(target)
        assert isinstance(marker, adicim.WorkspaceMarker)
        assert (marker.target, marker.target_version) == ("app", "main")
        assert marker.cim_version == "1.2.7"
        assert marker.no_mirror is True
        assert marker.manifest_path == "targets/app/sdk.yml"
        assert marker.match_pattern is None


def test_read_workspace_marker_missing(tmp_path):
    with pytest.raises(adicim.ManifestError):
        adicim.read_workspace_marker(tmp_path)


def test_find_workspace_root(fixtures, tmp_path):
    root = fixtures / "workspace"
    assert adicim.find_workspace_root(root / "linux/drivers") == root.resolve()
    assert adicim.find_workspace_root(root) == root.resolve()
    assert adicim.find_workspace_root(tmp_path) is None


def test_find_workspace_root_defaults_to_cwd(fixtures, monkeypatch):
    monkeypatch.chdir(fixtures / "workspace/linux")
    assert adicim.find_workspace_root() == (fixtures / "workspace").resolve()


def test_workspace_object_reads_marker_and_manifest(fixtures, tmp_path):
    shutil.copytree(fixtures / "workspace", tmp_path / "ws")
    ws = adicim.Workspace(tmp_path / "ws")
    assert ws.marker.target == "app"
    assert [g.name for g in ws.manifest.gits] == ["linux", "hdl", "tools", "app"]


def test_host_info():
    info = adicim.host_info()
    assert info.os in {"linux", "darwin", "windows"}
    assert info.arch


def test_library_and_package_report_the_same_cim():
    assert adicim.CIM_VERSION == "1.2.7"
    assert len(adicim.CIM_COMMIT) >= 7


DATAX = Path.home() / "dev/datax-manifests"


@pytest.mark.skipif(not (DATAX / "targets").is_dir(), reason="no local datax-manifests checkout")
def test_real_datax_manifests_load_without_unknown_fields():
    targets = adicim.list_targets(DATAX)
    assert {"adi-linux", "hdl", "hdl-boot"} <= {t.name for t in targets}
    for target in targets:
        manifest = adicim.load_manifest(DATAX / target.manifest_path, resolve_extends=False)
        assert adicim.Manifest.from_dict(manifest.to_dict()) == manifest
        for name, loader in (
            ("os-dependencies.yml", adicim.load_os_dependencies),
            ("python-dependencies.yml", adicim.load_python_dependencies),
        ):
            deps = (DATAX / target.manifest_path).parent / name
            if deps.exists():
                loader(deps)


def test_a_phase_with_only_dependencies_survives_a_round_trip(tmp_path):
    """`envsetup: {depends_on: [...]}` with no commands is common in real manifests."""
    path = tmp_path / "sdk.yml"
    path.write_text("envsetup:\n  depends_on:\n    - install-toolchain\n    - install-venv\n")
    manifest = adicim.load_manifest(path)
    assert manifest.envsetup == adicim.Phase(
        commands=(), depends_on=("install-toolchain", "install-venv")
    )
    assert adicim.Manifest.from_dict(manifest.to_dict()) == manifest
    path.write_text(adicim.dump_manifest(manifest))
    assert adicim.load_manifest(path) == manifest


def test_fixture_manifest_has_a_dependency_only_phase(base):
    """Keeps that form inside the round-trip tests above, which CI always runs."""
    assert base.flash == adicim.Phase(commands=(), depends_on=("build",))


def test_circular_extends_is_an_error_not_a_crash(tmp_path):
    overlays = tmp_path / ".cim" / "target-overlays"
    overlays.mkdir(parents=True)
    (tmp_path / "sdk.yml").write_text("extends: a\n")
    (overlays / "a-sdk.yml").write_text("extends: b\n")
    (overlays / "b-sdk.yml").write_text("extends: a\n")
    # In a child process: without the guard cim recurses until the interpreter dies.
    probe = (
        "import sys, adicim\n"
        "try:\n"
        "    adicim.load_manifest(sys.argv[1])\n"
        "except adicim.ManifestError as exc:\n"
        "    print('ManifestError:', exc)\n"
    )
    result = subprocess.run(
        [sys.executable, "-c", probe, str(tmp_path / "sdk.yml")], capture_output=True, text=True
    )
    assert result.returncode == 0, f"interpreter died with {result.returncode}"
    assert "ManifestError:" in result.stdout
    assert "circular" in result.stdout.lower()


def test_a_single_string_is_not_silently_split_into_characters():
    with pytest.raises(TypeError, match="build"):
        adicim.GitRepo(name="a", url="u", commit="c", build="make all")  # type: ignore[arg-type]


def test_lists_are_accepted_where_tuples_are_stored():
    repo = adicim.GitRepo(name="a", url="u", commit="c", build=["make", "make install"])  # type: ignore[arg-type]
    assert repo.build == ("make", "make install")
