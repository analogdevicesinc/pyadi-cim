"""End-to-end: the typed API driving the real cim executable on local fixtures."""

from __future__ import annotations

import shutil

import pytest

import adicim


@pytest.fixture
def ws(real_cim, cim_env, manifest_source, tmp_path) -> adicim.Workspace:
    return adicim.init(
        "demo",
        source=str(manifest_source),
        workspace=tmp_path / "ws",
        no_mirror=True,
        cim=real_cim,
        env=cim_env,
        capture=True,
    )


def test_bundled_cim_reports_its_version(real_cim):
    info = adicim.cim_version(real_cim)
    assert info.version == adicim.CIM_VERSION
    assert len(info.sha256) == 64


def test_find_cim_bin_prefers_the_bundled_executable(real_cim):
    assert adicim.find_cim_bin() == real_cim


def test_init_creates_a_workspace(ws):
    assert (ws.path / ".workspace").is_file()
    assert (ws.path / "repo_a" / "README").read_text() == "repo_a\n"
    assert (ws.path / "repo_b" / "README").is_file()


def test_marker_describes_the_init(ws, manifest_source):
    marker = ws.marker
    assert marker.target == "demo"
    assert marker.cim_version == adicim.CIM_VERSION
    assert marker.cim_commit == adicim.CIM_COMMIT
    assert marker.no_mirror is True
    assert marker.config_source_dir.startswith(str(manifest_source))


def test_workspace_manifest_matches_the_source(ws, manifest_source):
    source_manifest = adicim.load_manifest(manifest_source / "targets/demo/sdk.yml")
    assert ws.manifest == source_manifest
    assert adicim.clone_order(ws.manifest) == [["repo_a"], ["repo_b"]]
    assert adicim.find_workspace_root(ws.path / "repo_a") == ws.path.resolve()


def test_init_with_a_group_filter(real_cim, cim_env, manifest_source, tmp_path):
    ws = adicim.init(
        "demo",
        source=str(manifest_source),
        workspace=tmp_path / "ws",
        no_mirror=True,
        include_group=["core"],
        cim=real_cim,
        env=cim_env,
        capture=True,
    )
    assert (ws.path / "repo_a").is_dir()
    assert not (ws.path / "repo_b").exists()
    assert ws.marker.include_groups == "core"


def test_failed_init_raises_with_cims_message(real_cim, cim_env, manifest_source, tmp_path):
    with pytest.raises(adicim.CimCommandError) as excinfo:
        adicim.init(
            "no-such-target",
            source=str(manifest_source),
            workspace=tmp_path / "ws",
            no_mirror=True,
            cim=real_cim,
            env=cim_env,
            capture=True,
        )
    assert excinfo.value.returncode != 0
    assert "no-such-target" in str(excinfo.value)
    assert not (tmp_path / "ws" / ".workspace").exists()


def test_init_refuses_an_existing_workspace_without_force(ws, real_cim, cim_env, manifest_source):
    with pytest.raises(adicim.CimCommandError):
        adicim.init(
            "demo",
            source=str(manifest_source),
            workspace=ws.path,
            no_mirror=True,
            cim=real_cim,
            env=cim_env,
            capture=True,
        )


def test_makefile_then_make(ws):
    ws.makefile(capture=True)
    assert (ws.path / "Makefile").is_file()
    if shutil.which("make") is None:
        pytest.skip("make is not installed")
    ws.make("sdk-build")
    assert (ws.path / "build.out").read_text().strip() == "FLAVOUR=plain"
    ws.make("sdk-build", FLAVOUR="spicy")
    assert (ws.path / "build.out").read_text().strip() == "FLAVOUR=spicy"


def test_foreach_runs_in_every_repository(ws):
    result = ws.foreach("git rev-parse --abbrev-ref HEAD", capture=True)
    assert "repo_a" in result.stdout and "repo_b" in result.stdout


def test_foreach_reports_a_failing_command_in_its_output(ws):
    """cim foreach exits 0 even when the command fails in a repository."""
    result = ws.foreach("exit 3", capture=True, check=False)
    output = result.stdout + result.stderr
    assert "failed" in output.lower()
    assert "repo_a" in output


def test_update_succeeds_on_a_fresh_workspace(ws):
    assert ws.update(no_mirror=True, capture=True).returncode == 0


def test_add_extends_the_workspace_manifest(ws):
    ws.add("extra", "https://example.com/extra.git", "v1", capture=True)
    assert [g.name for g in ws.manifest.gits] == ["repo_a", "repo_b", "extra"]
    assert ws.manifest.gits[-1].commit == "v1"


def test_add_never_leaves_an_unreadable_manifest(ws):
    """cim f9b3dacd runs the new entry into the next section when no blank line
    separates them. adicim must restore the file and say so, not leave it broken."""
    compact = "\n".join(line for line in ws.manifest_path.read_text().splitlines() if line.strip())
    ws.manifest_path.write_text(compact + "\n")
    before = ws.manifest
    try:
        ws.add("extra", "https://example.com/extra.git", "v1", capture=True)
    except adicim.CimError as exc:
        assert "restored" in str(exc)
        assert ws.manifest_path.read_text() == compact + "\n"
        assert ws.manifest == before
    else:  # a cim without the bug: the entry must simply be there
        assert [g.name for g in ws.manifest.gits] == ["repo_a", "repo_b", "extra"]


def test_add_into_the_wrong_section_is_caught(ws):
    """cim inserts at the first `gits:` it finds, which can be `depends_on_gits:`."""
    original = ws.manifest_path.read_text()
    tricky = (
        "install:\n  - name: step\n    commands:\n      - echo hi\n"
        "    depends_on_gits:\n      - repo_a\n\n" + original
    )
    ws.manifest_path.write_text(tricky)
    before = ws.manifest
    try:
        ws.add("extra", "https://example.com/extra.git", "v1", capture=True)
    except adicim.CimError as exc:
        assert "restored" in str(exc)
        assert ws.manifest_path.read_text() == tricky
        assert ws.manifest == before
    else:  # a cim that inserts in the right place
        assert [g.name for g in ws.manifest.gits] == ["repo_a", "repo_b", "extra"]
        assert ws.manifest.install == before.install


def test_cim_reports_success_outside_a_workspace(real_cim, cim_env, tmp_path):
    """The reason the typed commands check for a workspace themselves."""
    result = adicim.run("makefile", cwd=tmp_path, cim=real_cim, env=cim_env, capture=True)
    assert result.returncode == 0
    assert not (tmp_path / "Makefile").exists()


def test_list_targets_and_versions_from_a_source(real_cim, cim_env, manifest_source):
    assert adicim.list_targets(source=str(manifest_source), cim=real_cim, env=cim_env) == ["demo"]
    assert [t.name for t in adicim.list_targets(manifest_source)] == ["demo"]
