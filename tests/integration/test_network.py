"""Checks that need the network. Deselected by default: run with `pytest -m network`."""

from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path

import pytest

import adicim

pytestmark = pytest.mark.network

# The manifest source and commit pyadi-dt's hardware CI pins
# (.github/scripts/prepare-hardware-kernels.sh).
SOURCE = "https://github.com/tfcollins/datax-manifests.git"
COMMIT = "6efed11c826f35f5e3a5da3c10ebd54c309f25fa"


def _snapshot(workspace: Path) -> dict[str, object]:
    """Relative path -> content for every file cim produced, minus volatile parts."""
    files: dict[str, object] = {}
    for path in sorted(workspace.rglob("*")):
        if not path.is_file() or ".git" in path.parts or path.name == ".workspace":
            continue
        text = path.read_text(errors="replace").replace(str(workspace), "<WS>")
        name = path.relative_to(workspace).as_posix()
        if name == ".vscode/tasks.json":
            # cim writes these tasks in a different order on every run.
            tasks = json.loads(text)["tasks"]
            files[name] = sorted(json.dumps(task, sort_keys=True) for task in tasks)
        else:
            files[name] = text
    return files


def test_adicim_produces_the_workspace_pyadi_dt_builds_today(real_cim, cim_env, tmp_path):
    """adicim.init + makefile == the two cim calls in pyadi-dt's prepare_cim_kernel.py."""
    by_hand = tmp_path / "by-hand"
    env = {**os.environ, **cim_env}
    for command, cwd in (
        (
            [
                str(real_cim),
                "init",
                "--target",
                "adi-linux",
                "--source",
                SOURCE,
                "--version",
                COMMIT,
                "--workspace",
                str(by_hand),
                "--yes",
            ],
            None,
        ),
        ([str(real_cim), "makefile"], by_hand),
    ):
        subprocess.run(
            command,
            cwd=cwd,
            env=env,
            check=True,
            stdin=subprocess.DEVNULL,
            capture_output=True,
        )

    ws = adicim.init(
        "adi-linux",
        source=SOURCE,
        version=COMMIT,
        workspace=tmp_path / "typed",
        cim=real_cim,
        env=cim_env,
        capture=True,
    )
    ws.makefile(capture=True)

    typed, manual = _snapshot(ws.path), _snapshot(by_hand)
    assert sorted(typed) == sorted(manual)
    assert "Makefile" in typed and "sdk.yml" in typed
    assert typed == manual

    marker = ws.marker
    assert (marker.target, marker.target_version) == ("adi-linux", COMMIT)
    assert ws.manifest.variables["KERNEL_PLATFORM"] == "zynq"
    assert "adi-linux" in adicim.list_targets(source=SOURCE, cim=real_cim, env=cim_env)
