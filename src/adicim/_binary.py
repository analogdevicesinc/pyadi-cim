"""Locating the ``cim`` executable and reading its version."""

from __future__ import annotations

import functools
import os
import re
import shutil
import subprocess
import sys
from dataclasses import dataclass
from importlib.metadata import PackageNotFoundError, distribution
from pathlib import Path

from .errors import CimError, CimNotFoundError

#: Environment variable naming the ``cim`` executable to use instead of the bundled one.
ENV_VAR = "ADICIM_CIM_BIN"

EXE_NAME = "cim.exe" if sys.platform == "win32" else "cim"


@dataclass(frozen=True)
class CimVersion:
    """What ``cim --version`` reports."""

    #: Release version, without the leading ``v`` (for example ``"1.2.7"``).
    version: str
    #: SHA-256 of the executable itself.
    sha256: str
    #: Short commit the executable was built from (``-dirty`` suffix if the tree was modified).
    commit: str


def bundled_cim() -> Path | None:
    """The executable this distribution installed, or ``None`` if it is not there.

    The path comes from the distribution's own record of installed files, so it
    is right for virtualenv, ``--user`` and ``--target`` installs alike, and can
    never be a different cim that merely sits in a neighbouring ``bin`` directory.
    """
    try:
        files = distribution("pyadi-cim").files or []
    except PackageNotFoundError:
        return None
    for entry in files:
        if entry.name == EXE_NAME:
            path = Path(entry.locate()).resolve()
            if _is_executable(path):
                return path
    return None


def _is_executable(path: Path) -> bool:
    return path.is_file() and os.access(path, os.X_OK)


def _report_version(path: Path) -> CimVersion | None:
    """What ``path --version`` reports, or ``None`` if it is not a working cim."""
    try:
        result = subprocess.run(
            [str(path), "--version"],
            stdin=subprocess.DEVNULL,
            capture_output=True,
            encoding="utf-8",
            errors="replace",
            timeout=60,
            check=False,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    return _parse_version(result.stdout)


@functools.lru_cache(maxsize=8)
def _path_mismatch(path: str, _mtime_ns: int, _size: int) -> str | None:
    """Why a cim found on PATH must not be used; ``None`` if it matches this package."""
    from .manifest import CIM_COMMIT, CIM_VERSION

    found = _report_version(Path(path))
    if found is None:
        return "it did not answer --version"
    same_commit = CIM_COMMIT == "unknown" or found.commit == CIM_COMMIT
    if found.version == CIM_VERSION and same_commit:
        return None
    return (
        f"it is cim {found.version} ({found.commit}), and this package was built for "
        f"cim {CIM_VERSION} ({CIM_COMMIT})"
    )


def find_cim_bin(cim: str | os.PathLike[str] | None = None) -> Path:
    """Return the path of the ``cim`` executable adicim will run.

    Lookup order:

    1. ``cim``, when given: an explicit path.
    2. The ``ADICIM_CIM_BIN`` environment variable.
    3. The executable installed with this package.
    4. ``cim`` on ``PATH``, only if it is the same cim version and commit this
       package was built for.

    Raises :class:`CimNotFoundError` when nothing usable is found. An explicit
    path or environment variable that does not point at an executable is an
    error; it is never silently replaced by a different ``cim``. A different
    cim on ``PATH`` is refused too, because it may not accept the options this
    package passes: name it with ``ADICIM_CIM_BIN`` to use it anyway.
    """
    if cim is not None:
        path = Path(cim).absolute()
        if not _is_executable(path):
            raise CimNotFoundError(f"cim executable not found or not executable: {path}")
        return path

    from_env = os.environ.get(ENV_VAR)
    if from_env:
        path = Path(from_env).absolute()
        if not _is_executable(path):
            raise CimNotFoundError(f"{ENV_VAR}={from_env} does not point at an executable file")
        return path

    bundled = bundled_cim()
    if bundled is not None:
        return bundled

    on_path = shutil.which("cim")
    if on_path:
        path = Path(on_path).absolute()
        stat = path.stat()
        mismatch = _path_mismatch(str(path), stat.st_mtime_ns, stat.st_size)
        if mismatch is None:
            return path
        raise CimNotFoundError(
            f"the cim installed with pyadi-cim is missing, and {path} was not used because "
            f"{mismatch}. Reinstall pyadi-cim, or set {ENV_VAR}={path} to use that cim anyway"
        )

    raise CimNotFoundError(
        f"no cim executable found: reinstall pyadi-cim, set {ENV_VAR}, or put cim on PATH"
    )


_VERSION_RE = re.compile(
    r"^cim:\s*v(?P<version>\S+)\s*\n\s*SHA256:\s*(?P<sha256>\S+)\s*\n\s*Commit:\s*(?P<commit>\S+)",
    re.MULTILINE,
)


def _parse_version(output: str) -> CimVersion | None:
    match = _VERSION_RE.search(output)
    return CimVersion(**match.groupdict()) if match else None


def cim_version(cim: str | os.PathLike[str] | None = None) -> CimVersion:
    """Run ``cim --version`` and return what it reports."""
    from ._run import run

    result = run("--version", cim=cim, capture=True)
    version = _parse_version(result.stdout)
    if version is None:
        raise CimError(f"could not parse `cim --version` output: {result.stdout!r}")
    return version
