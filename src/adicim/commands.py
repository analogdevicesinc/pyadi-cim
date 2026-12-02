"""Typed wrappers around cim's subcommands.

Keyword arguments mirror the long flags of the cim command line
(``dsdk-cli/src/cli.rs``). Every function also accepts the runner options of
:func:`adicim.run`: ``stdout``, ``stderr``, ``capture``, ``check`` and ``timeout``.
"""

from __future__ import annotations

import dataclasses
import json
import os
import shutil
import subprocess
from collections.abc import Iterable, Mapping
from pathlib import Path
from typing import Any

from . import manifest as _manifest
from ._run import StrPath, run, run_argv
from .errors import CimError, ManifestError

Groups = str | Iterable[str] | None


def _flag(args: list[str], name: str, enabled: bool) -> None:
    if enabled:
        args.append(name)


def _option(args: list[str], name: str, value: StrPath | None) -> None:
    if value is not None:
        args.extend([name, os.fspath(value)])


def _groups(args: list[str], name: str, value: Groups) -> None:
    """cim takes group names as one comma-separated value."""
    if value is None:
        return
    joined = value if isinstance(value, str) else ",".join(value)
    if joined:
        args.extend([name, joined])


def init(
    target: str,
    *,
    workspace: StrPath,
    source: str | None = None,
    manifest_path: StrPath | None = None,
    version: str | None = None,
    no_mirror: bool = False,
    mirror: StrPath | None = None,
    match: str | None = None,
    include_group: Groups = None,
    exclude_group: Groups = None,
    verbose: bool = False,
    cert_validation: str | None = None,
    force: bool = False,
    install: bool = False,
    full: bool = False,
    no_sudo: bool = False,
    symlink: bool = False,
    cim: StrPath | None = None,
    env: Mapping[str, str] | None = None,
    **run_options: Any,
) -> Workspace:
    """Create a workspace with ``cim init`` and return it.

    * ``target``: target name in the manifest source.
    * ``workspace``: directory to create. Required, so the caller always knows
      where the workspace is (the command line defaults to ``$HOME/dsdk-<target>``).
    * ``source``: manifest source, a git URL or local path. Defaults to cim's
      configured source.
    * ``version``: branch, tag or commit of the manifest source.
    * ``manifest_path``: repository-relative path of the ``sdk.yml`` to use.
    * ``force``: replace an existing workspace directory.
    * ``install`` / ``full``: also install toolchains, pip packages and tools
      (``full`` adds OS packages).

    Confirmation prompts are always skipped (``--yes``).
    """
    args: list[str] = ["init", "--target", target]
    _option(args, "--source", source)
    _option(args, "--manifest-path", manifest_path)
    _option(args, "--version", version)
    _option(args, "--workspace", workspace)
    _flag(args, "--no-mirror", no_mirror)
    _option(args, "--mirror", mirror)
    _option(args, "--match", match)
    _groups(args, "--include-group", include_group)
    _groups(args, "--exclude-group", exclude_group)
    _flag(args, "--verbose", verbose)
    _option(args, "--cert-validation", cert_validation)
    args.append("--yes")
    _flag(args, "--force", force)
    _flag(args, "--install", install)
    _flag(args, "--full", full)
    _flag(args, "--no-sudo", no_sudo)
    _flag(args, "--symlink", symlink)
    run(*args, cim=cim, env=env, **run_options)
    return Workspace(workspace, cim=cim, env=env)


def _list_targets_json(args: list[str], cim: StrPath | None, run_options: dict[str, Any]) -> Any:
    result = run(*args, "--format", "json", cim=cim, capture=True, **run_options)
    try:
        return json.loads(result.stdout)
    except json.JSONDecodeError as exc:
        raise CimError(f"cim list-targets did not print JSON: {result.stdout!r}") from exc


def list_targets(
    repo: StrPath | None = None,
    *,
    source: str | None = None,
    cim: StrPath | None = None,
    **run_options: Any,
) -> list[Any]:
    """List the targets a manifest source exposes.

    Give exactly one of:

    * ``repo``: a local checkout. Read in-process by cim's library; returns a
      list of :class:`adicim.DiscoveredTarget` (name and manifest path).
    * ``source``: a git URL (or local path) handed to ``cim list-targets``;
      returns a list of target names.
    """
    if (repo is None) == (source is None):
        raise TypeError("list_targets() takes exactly one of repo or source=")
    if repo is not None:
        return _manifest.discover_targets(repo)
    data = _list_targets_json(["list-targets", "--source", source], cim, run_options)
    return list(data["targets"])


def list_target_versions(
    target: str,
    *,
    source: str,
    cim: StrPath | None = None,
    **run_options: Any,
) -> list[str]:
    """List the versions (branches and tags) of ``target`` available in ``source``."""
    data = _list_targets_json(
        ["list-targets", "--source", source, "--target", target], cim, run_options
    )
    return list(data["versions"])


class Workspace:
    """An initialised cim workspace: a directory holding a ``.workspace`` marker.

    Commands run with the workspace as their working directory. ``cim`` and
    ``env`` set the executable and extra environment for every command run
    through this object.
    """

    def __init__(
        self,
        path: StrPath,
        *,
        cim: StrPath | None = None,
        env: Mapping[str, str] | None = None,
    ) -> None:
        self.path = Path(path)
        self._cim = cim
        self._env = dict(env) if env is not None else None

    def __repr__(self) -> str:
        return f"Workspace({str(self.path)!r})"

    def __fspath__(self) -> str:
        return str(self.path)

    # -- data ---------------------------------------------------------------

    @property
    def marker(self) -> _manifest.WorkspaceMarker:
        """The ``.workspace`` marker cim wrote at init time."""
        return _manifest.read_workspace_marker(self.path / _manifest.WORKSPACE_MARKER_FILE)

    @property
    def manifest_path(self) -> Path:
        """Path of the workspace's ``sdk.yml``."""
        return self.path / _manifest.SDK_CONFIG_FILE

    @property
    def manifest(self) -> _manifest.Manifest:
        """The workspace manifest, with any ``extends:`` chain resolved."""
        return _manifest.load_manifest(self.manifest_path)

    # -- commands -----------------------------------------------------------

    def run(self, *args: StrPath, **run_options: Any) -> subprocess.CompletedProcess[str]:
        """Run any cim subcommand inside this workspace, unchecked.

        This is the escape hatch: nothing is verified before or after. Note that
        cim exits 0 for several failures (for example "Not in a workspace"), so
        a returned result does not by itself mean the command did its work.
        """
        run_options.setdefault("cim", self._cim)
        run_options.setdefault("env", self._env)
        return run(*args, cwd=self.path, **run_options)

    def _require_workspace(self, *, manifest: bool = False) -> None:
        """Raise unless this is a workspace cim would act on.

        cim prints "Not in a workspace", or a parse error for a broken
        ``sdk.yml``, and still exits 0. Checking first is the only way the typed
        commands can report those failures.
        """
        if not (self.path / _manifest.WORKSPACE_MARKER_FILE).is_file():
            raise CimError(
                f"{self.path} is not a cim workspace (no {_manifest.WORKSPACE_MARKER_FILE} file)"
            )
        if manifest:
            _manifest.load_manifest(self.manifest_path)

    def _checked(
        self, *args: StrPath, manifest: bool = False, **run_options: Any
    ) -> subprocess.CompletedProcess[str]:
        self._require_workspace(manifest=manifest)
        return self.run(*args, **run_options)

    def makefile(
        self,
        *,
        no_dividers: bool = False,
        include_group: Groups = None,
        exclude_group: Groups = None,
        **run_options: Any,
    ) -> subprocess.CompletedProcess[str]:
        """Generate the workspace ``Makefile`` (``cim makefile``)."""
        args = ["makefile"]
        _flag(args, "--no-dividers", no_dividers)
        _groups(args, "--include-group", include_group)
        _groups(args, "--exclude-group", exclude_group)
        result = self._checked(*args, manifest=True, **run_options)
        if result.returncode == 0 and not (self.path / "Makefile").is_file():
            raise CimError(f"cim makefile reported success but wrote no Makefile in {self.path}")
        return result

    def update(
        self,
        *,
        no_mirror: bool = False,
        mirror: StrPath | None = None,
        match: str | None = None,
        include_group: Groups = None,
        exclude_group: Groups = None,
        all: bool = False,  # noqa: A002 - mirrors the cim flag
        verbose: bool = False,
        cert_validation: str | None = None,
        **run_options: Any,
    ) -> subprocess.CompletedProcess[str]:
        """Bring the workspace repositories to the manifest's commits (``cim update``)."""
        args = ["update"]
        _flag(args, "--no-mirror", no_mirror)
        _option(args, "--mirror", mirror)
        _option(args, "--match", match)
        _groups(args, "--include-group", include_group)
        _groups(args, "--exclude-group", exclude_group)
        _flag(args, "--all", all)
        _flag(args, "--verbose", verbose)
        _option(args, "--cert-validation", cert_validation)
        return self._checked(*args, manifest=True, **run_options)

    def foreach(
        self,
        command: str,
        *,
        match: str | None = None,
        include_group: Groups = None,
        exclude_group: Groups = None,
        **run_options: Any,
    ) -> subprocess.CompletedProcess[str]:
        """Run a shell command in every repository (``cim foreach``).

        cim reports a command that fails in a repository in its output but still
        exits 0, so a failing command does not raise here. Use ``capture=True``
        and inspect the output when the result matters.
        """
        args = ["foreach"]
        _option(args, "--match", match)
        _groups(args, "--include-group", include_group)
        _groups(args, "--exclude-group", exclude_group)
        # `--` keeps a command that starts with a dash from being read as a flag.
        args.extend(["--", command])
        return self._checked(*args, **run_options)

    def add(
        self, name: str, url: str, commit: str, **run_options: Any
    ) -> subprocess.CompletedProcess[str]:
        """Add a git repository to the workspace manifest (``cim add``).

        cim edits ``sdk.yml`` as text and reports success whatever the outcome,
        so the result is checked here: the manifest must still parse, contain
        the new repository in ``gits``, and be otherwise unchanged. If not, the
        previous content is restored and :class:`adicim.CimError` is raised.
        A name that is already in the manifest is refused up front.
        """
        self._require_workspace()
        manifest_file = self.manifest_path
        before = _manifest.load_manifest(manifest_file, resolve_extends=False)
        if any(repo.name == name for repo in before.gits):
            raise CimError(f"{name!r} is already in {manifest_file}")
        saved = manifest_file.read_bytes()

        result = self.run("add", "--name", name, "--url", url, "--commit", commit, **run_options)
        if result.returncode != 0:
            return result

        problem = _add_problem(manifest_file, before, name, url, commit)
        if problem:
            manifest_file.write_bytes(saved)
            raise CimError(
                f"cim add did not add {name!r} to {manifest_file} correctly ({problem}); "
                "the previous content was restored"
            )
        return result

    def install_os_deps(
        self, *, no_sudo: bool = False, **run_options: Any
    ) -> subprocess.CompletedProcess[str]:
        """Install OS packages (``cim install os-deps``). Never prompts."""
        args = ["install", "os-deps", "--yes"]
        _flag(args, "--no-sudo", no_sudo)
        return self._checked(*args, **run_options)

    def install_pip(
        self,
        *,
        force: bool = False,
        symlink: bool = False,
        profile: str | None = None,
        include_group: Groups = None,
        exclude_group: Groups = None,
        cert_validation: str | None = None,
        repair: bool = False,
        **run_options: Any,
    ) -> subprocess.CompletedProcess[str]:
        """Install Python packages into the workspace venv (``cim install pip``).

        ``repair`` fixes an existing venv and cannot be combined with ``force``,
        ``symlink``, ``profile`` or the group filters.
        """
        if repair and (force or symlink or profile or include_group or exclude_group):
            raise ValueError(
                "repair=True cannot be combined with force, symlink, profile or group filters"
            )
        args = ["install", "pip"]
        _flag(args, "--force", force)
        _flag(args, "--symlink", symlink)
        _option(args, "--profile", profile)
        _groups(args, "--include-group", include_group)
        _groups(args, "--exclude-group", exclude_group)
        _option(args, "--cert-validation", cert_validation)
        _flag(args, "--repair", repair)
        return self._checked(*args, **run_options)

    def install_toolchains(
        self,
        *,
        force: bool = False,
        symlink: bool = False,
        verbose: bool = False,
        cert_validation: str | None = None,
        **run_options: Any,
    ) -> subprocess.CompletedProcess[str]:
        """Download and unpack toolchains (``cim install toolchains``)."""
        args = ["install", "toolchains"]
        _flag(args, "--force", force)
        _flag(args, "--symlink", symlink)
        _flag(args, "--verbose", verbose)
        _option(args, "--cert-validation", cert_validation)
        return self._checked(*args, **run_options)

    def install_tools(
        self,
        name: str | None = None,
        *,
        all: bool = False,  # noqa: A002 - mirrors the cim flag
        force: bool = False,
        **run_options: Any,
    ) -> subprocess.CompletedProcess[str]:
        """Run the manifest's install steps (``cim install tools``).

        Give the ``name`` of one install step, or ``all=True`` for every step.
        """
        if (name is None) == (not all):
            raise ValueError("install_tools() needs either a name or all=True")
        args = ["install", "tools"]
        if name is not None:
            args.append(name)
        _flag(args, "--all", all)
        _flag(args, "--force", force)
        return self._checked(*args, **run_options)

    def make(
        self,
        *targets: str,
        jobs: int | None = None,
        variables: Mapping[str, StrPath | int] | None = None,
        stdout: Any = None,
        stderr: Any = None,
        capture: bool = False,
        check: bool = True,
        timeout: float | None = None,
        **more_variables: StrPath | int,
    ) -> subprocess.CompletedProcess[str]:
        """Run ``make`` on the generated Makefile.

        Other keyword arguments become ``NAME=value`` make variables, for example
        ``ws.make("sdk-build", jobs=8, KERNEL_PLATFORM="zynqmp")``. A variable
        whose name collides with an option of this method (``capture``,
        ``timeout``, ...) goes in the ``variables`` mapping instead.

        ``stdout``, ``stderr``, ``capture``, ``check`` and ``timeout`` work as
        for :func:`adicim.run`. A failing build raises :class:`adicim.CimCommandError`.
        """
        make = shutil.which("make", path=(self._env or {}).get("PATH"))
        if make is None:
            raise CimError("make was not found on PATH")
        argv = [make]
        if jobs is not None:
            argv.append(f"-j{jobs}")
        argv.extend(targets)
        for name, value in {**(variables or {}), **more_variables}.items():
            argv.append(f"{name}={value if isinstance(value, int) else os.fspath(value)}")
        return run_argv(
            argv,
            cwd=self.path,
            env=self._env,
            stdout=stdout,
            stderr=stderr,
            capture=capture,
            check=check,
            timeout=timeout,
        )


def _add_problem(
    manifest_file: Path, before: _manifest.Manifest, name: str, url: str, commit: str
) -> str | None:
    """What is wrong with ``sdk.yml`` after ``cim add``, or ``None`` if it is right."""
    try:
        after = _manifest.load_manifest(manifest_file, resolve_extends=False)
    except ManifestError as exc:
        return f"the file no longer parses: {exc}"
    added = [repo for repo in after.gits if repo.name == name]
    if len(added) != 1:
        return "the repository is not in the gits section"
    if (added[0].url, added[0].commit) != (url, commit):
        return "the new entry does not have the requested url and commit"
    others = tuple(repo for repo in after.gits if repo.name != name)
    if dataclasses.replace(after, gits=others) != before:
        return "other parts of the manifest changed"
    return None
