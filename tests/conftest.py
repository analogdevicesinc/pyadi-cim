"""Shared fixtures."""

from __future__ import annotations

import json
import os
import stat
import sys
from pathlib import Path

import pytest

FAKE_CIM = """#!{python}
import json, os, sys
record = {{
    "argv": sys.argv[1:],
    "cwd": os.getcwd(),
    "stdin_is_devnull": os.fstat(0).st_rdev == os.stat(os.devnull).st_rdev,
    "env_marker": os.environ.get("FAKE_CIM_MARKER"),
}}
with open(os.environ["FAKE_CIM_LOG"], "a") as fh:
    fh.write(json.dumps(record) + "\\n")
# Only inside a workspace, as the real `cim makefile` does: never in the caller's cwd.
if os.environ.get("FAKE_CIM_WRITE") and os.path.exists(".workspace"):
    open(os.environ["FAKE_CIM_WRITE"], "w").write("# written by fake cim\\n")
sys.stdout.write(os.environ.get("FAKE_CIM_STDOUT", ""))
sys.stderr.write(os.environ.get("FAKE_CIM_STDERR", ""))
sys.exit(int(os.environ.get("FAKE_CIM_RC", "0")))
"""


class FakeCim:
    """A stand-in `cim` executable that records how it was called."""

    def __init__(self, path: Path, log: Path) -> None:
        self.path = path
        self.log = log

    @property
    def calls(self) -> list[dict]:
        if not self.log.exists():
            return []
        return [json.loads(line) for line in self.log.read_text().splitlines()]

    @property
    def last(self) -> dict:
        return self.calls[-1]


@pytest.fixture
def fake_cim(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> FakeCim:
    bindir = tmp_path / "fakebin"
    bindir.mkdir()
    exe = bindir / "cim"
    exe.write_text(FAKE_CIM.format(python=sys.executable))
    exe.chmod(exe.stat().st_mode | stat.S_IXUSR)
    log = tmp_path / "fake_cim.log"
    monkeypatch.setenv("FAKE_CIM_LOG", str(log))
    monkeypatch.setenv("ADICIM_CIM_BIN", str(exe))
    for name in ("FAKE_CIM_RC", "FAKE_CIM_STDOUT", "FAKE_CIM_STDERR", "FAKE_CIM_WRITE"):
        monkeypatch.delenv(name, raising=False)
    return FakeCim(exe, log)


def make_workspace(path: Path, manifest: str = "gits: []\n") -> Path:
    """The least a directory needs for adicim to treat it as a workspace."""
    path.mkdir(parents=True, exist_ok=True)
    (path / ".workspace").write_text("workspace_version: '1'\n")
    (path / "sdk.yml").write_text(manifest)
    return path


posix_only = pytest.mark.skipif(sys.platform == "win32", reason="uses a POSIX shell script")

FIXTURES = Path(__file__).parent / "fixtures"


@pytest.fixture
def fixtures() -> Path:
    return FIXTURES


def pytest_collection_modifyitems(config, items):  # noqa: ARG001
    if sys.platform == "win32":
        skip = pytest.mark.skip(reason="fake cim script needs a POSIX shebang")
        for item in items:
            if "fake_cim" in getattr(item, "fixturenames", ()):
                item.add_marker(skip)


os.environ.pop("ADICIM_CIM_BIN", None)
