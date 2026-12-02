"""Locating the ``cim`` executable and reading its version."""

from __future__ import annotations

import os
import re
import shutil
import sys
import sysconfig
from dataclasses import dataclass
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


def _script_dirs() -> list[Path]:
    """Directories where pip may have installed the bundled executable, best first."""
    candidates = [sysconfig.get_path("scripts")]
    # `pip install --user`
    user_scheme = _user_scheme()
    if user_scheme:
        candidates.append(sysconfig.get_path("scripts", scheme=user_scheme))
    # `pip install --target DIR` puts scripts in DIR/bin next to the package.
    candidates.append(str(Path(__file__).resolve().parent.parent / "bin"))
    seen: list[Path] = []
    for candidate in candidates:
        if candidate and Path(candidate) not in seen:
            seen.append(Path(candidate))
    return seen


def _user_scheme() -> str | None:
    if hasattr(sysconfig, "get_preferred_scheme"):
        return sysconfig.get_preferred_scheme("user")
    return None  # pragma: no cover


def _is_executable(path: Path) -> bool:
    return path.is_file() and os.access(path, os.X_OK)


def find_cim_bin(cim: str | os.PathLike[str] | None = None) -> Path:
    """Return the path of the ``cim`` executable adicim will run.

    Lookup order:

    1. ``cim``, when given: an explicit path.
    2. The ``ADICIM_CIM_BIN`` environment variable.
    3. The executable installed with this package (the environment's scripts directory).
    4. ``cim`` on ``PATH``.

    Raises :class:`CimNotFoundError` when nothing usable is found. An explicit
    path or environment variable that does not point at an executable is an
    error; it is never silently replaced by a different ``cim``.
    """
    if cim is not None:
        path = Path(cim)
        if not _is_executable(path):
            raise CimNotFoundError(f"cim executable not found or not executable: {path}")
        return path

    from_env = os.environ.get(ENV_VAR)
    if from_env:
        path = Path(from_env)
        if not _is_executable(path):
            raise CimNotFoundError(f"{ENV_VAR}={from_env} does not point at an executable file")
        return path

    for directory in _script_dirs():
        path = directory / EXE_NAME
        if _is_executable(path):
            return path

    on_path = shutil.which("cim")
    if on_path:
        return Path(on_path)

    raise CimNotFoundError(
        f"no cim executable found: reinstall pyadi-cim, set {ENV_VAR}, or put cim on PATH"
    )


_VERSION_RE = re.compile(
    r"^cim:\s*v(?P<version>\S+)\s*\n\s*SHA256:\s*(?P<sha256>\S+)\s*\n\s*Commit:\s*(?P<commit>\S+)",
    re.MULTILINE,
)


def cim_version(cim: str | os.PathLike[str] | None = None) -> CimVersion:
    """Run ``cim --version`` and return what it reports."""
    from ._run import run

    result = run("--version", cim=cim, capture=True)
    match = _VERSION_RE.search(result.stdout)
    if not match:
        raise CimError(f"could not parse `cim --version` output: {result.stdout!r}")
    return CimVersion(**match.groupdict())
