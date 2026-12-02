"""Running the ``cim`` executable."""

from __future__ import annotations

import os
import subprocess
from collections.abc import Mapping, Sequence
from typing import IO, Any

from ._binary import find_cim_bin
from .errors import CimCommandError, CimError, CimNotFoundError

StrPath = str | os.PathLike[str]


def run(
    *args: StrPath,
    cim: StrPath | None = None,
    cwd: StrPath | None = None,
    env: Mapping[str, str] | None = None,
    stdout: IO[Any] | int | None = None,
    stderr: IO[Any] | int | None = None,
    capture: bool = False,
    check: bool = True,
    timeout: float | None = None,
) -> subprocess.CompletedProcess[str]:
    """Run ``cim`` with ``args`` and return the completed process.

    This is the escape hatch for subcommands without a typed wrapper, for
    example ``adicim.run("docs", "build", cwd=workspace)``.

    * ``cim``: path of the executable to use (see :func:`adicim.find_cim_bin`).
    * ``cwd``: directory to run in. Most subcommands act on the workspace
      containing the current directory.
    * ``env``: extra environment variables, merged over ``os.environ``.
    * ``stdout`` / ``stderr``: where the command's output goes, as for
      :func:`subprocess.run`. By default the command writes to this process's
      own streams.
    * ``capture``: collect output as text in ``result.stdout`` / ``result.stderr``
      instead. Cannot be combined with ``stdout`` or ``stderr``.
    * ``check``: raise :class:`CimCommandError` on a non-zero exit (default).
    * ``timeout``: seconds before the command is killed and :class:`CimError` is raised.

    Standard input is always closed, so ``cim`` can never block on a prompt.
    """
    argv = [str(find_cim_bin(cim)), *(os.fspath(a) for a in args)]
    return run_argv(
        argv,
        cwd=cwd,
        env=env,
        stdout=stdout,
        stderr=stderr,
        capture=capture,
        check=check,
        timeout=timeout,
    )


def run_argv(
    argv: Sequence[str],
    *,
    cwd: StrPath | None = None,
    env: Mapping[str, str] | None = None,
    stdout: IO[Any] | int | None = None,
    stderr: IO[Any] | int | None = None,
    capture: bool = False,
    check: bool = True,
    timeout: float | None = None,
) -> subprocess.CompletedProcess[str]:
    """Run an arbitrary command with adicim's stream and error conventions."""
    if capture and (stdout is not None or stderr is not None):
        raise ValueError("capture=True cannot be combined with stdout= or stderr=")
    if capture:
        stdout = stderr = subprocess.PIPE

    if cwd is not None and not os.path.isdir(cwd):
        raise CimError(f"working directory does not exist: {os.fspath(cwd)}")

    full_env = None
    if env is not None:
        full_env = {**os.environ, **env}

    try:
        result = subprocess.run(
            list(argv),
            cwd=cwd,
            env=full_env,
            stdin=subprocess.DEVNULL,
            stdout=stdout,
            stderr=stderr,
            text=True,
            timeout=timeout,
            check=False,
        )
    except FileNotFoundError as exc:
        raise CimNotFoundError(f"could not run {argv[0]}: {exc}") from exc
    except subprocess.TimeoutExpired as exc:
        raise CimError(f"{argv[0]} timed out after {timeout} seconds") from exc
    except OSError as exc:
        raise CimError(f"could not run {argv[0]}: {exc}") from exc

    if check and result.returncode != 0:
        raise CimCommandError(
            argv,
            result.returncode,
            result.stdout if capture else None,
            result.stderr if capture else None,
        )
    return result
