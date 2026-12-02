"""Exceptions raised by adicim."""

from __future__ import annotations

from collections.abc import Sequence


class CimError(Exception):
    """Base class for every error adicim raises."""


class CimNotFoundError(CimError):
    """No usable ``cim`` executable could be located."""


class ManifestError(CimError):
    """A manifest, dependency file or workspace marker could not be read or is invalid."""


class CimCommandError(CimError):
    """A ``cim`` (or ``make``) command exited with a non-zero status.

    ``stdout`` and ``stderr`` hold the command's output when it was captured,
    and are ``None`` when the output went straight to the caller's streams.
    """

    def __init__(
        self,
        argv: Sequence[str],
        returncode: int,
        stdout: str | None = None,
        stderr: str | None = None,
    ) -> None:
        self.argv = list(argv)
        self.returncode = returncode
        self.stdout = stdout
        self.stderr = stderr
        message = f"{_quote(self.argv)} failed with exit status {returncode}"
        detail = (stderr or "").strip() or (stdout or "").strip()
        if detail:
            message += "\n" + _tail(detail)
        super().__init__(message)


def _quote(argv: Sequence[str]) -> str:
    import shlex

    return shlex.join(argv)


def _tail(text: str, lines: int = 20) -> str:
    """Last ``lines`` lines of ``text``: enough to see why a command failed."""
    parts = text.splitlines()
    if len(parts) <= lines:
        return text
    return "\n".join(["..."] + parts[-lines:])
