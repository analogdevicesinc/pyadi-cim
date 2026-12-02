"""Manifests, dependency files and workspace markers as Python data.

Loading, ``extends`` / overlay merging, target discovery and validation are
done by cim's own library (through the ``_native`` extension), so results match
what the bundled ``cim`` executable does. The classes here are immutable
containers for that data.
"""

from __future__ import annotations

import contextlib
import dataclasses
import os
from collections.abc import Callable, Iterator, Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, TypeVar

from . import _native
from .errors import ManifestError

StrPath = str | os.PathLike[str]

SDK_CONFIG_FILE: str = _native.SDK_CONFIG_FILE
OS_DEPS_FILE: str = _native.OS_DEPS_FILE
PYTHON_DEPS_FILE: str = _native.PYTHON_DEPS_FILE
WORKSPACE_MARKER_FILE: str = _native.WORKSPACE_MARKER_FILE
OVERLAYS_DIR: str = _native.OVERLAYS_DIR
PROJECT_CONFIG_FILE: str = _native.PROJECT_CONFIG_FILE

#: Version and short commit of the cim source the extension was built from.
CIM_VERSION: str = _native.cim_lib_version()
CIM_COMMIT: str = _native.cim_lib_commit()

T = TypeVar("T", bound="_Model")


@contextlib.contextmanager
def _native_errors() -> Iterator[None]:
    try:
        yield
    except _native.NativeError as exc:
        raise ManifestError(str(exc)) from None


# -- field declarations -------------------------------------------------------
#
# Each field records how its value moves between cim's serialised form (plain
# dicts and lists, with cim's key names) and the Python attribute.


def _field(
    *,
    key: str | None = None,
    load: Callable[[Any], Any] | None = None,
    dump: Callable[[Any], Any] | None = None,
    required: bool = False,
    default: Any = None,
) -> Any:
    metadata = {"key": key, "load": load, "dump": dump}
    if required:
        return field(metadata=metadata)
    return field(default=default, metadata=metadata)


def _strings(**kwargs: Any) -> Any:
    """A list of strings, held as a tuple."""
    spec = _field(load=tuple, dump=list, **kwargs)
    spec.metadata = {**spec.metadata, "strings": True}
    return spec


def _mapping(**kwargs: Any) -> Any:
    return _field(load=dict, dump=dict, **kwargs)


def _one(cls: type[_Model], **kwargs: Any) -> Any:
    return _field(load=cls._load, dump=lambda value: value.to_dict(), **kwargs)


def _many(cls: type[_Model], **kwargs: Any) -> Any:
    return _field(
        load=lambda items: tuple(cls._load(item) for item in items),
        dump=lambda items: [item.to_dict() for item in items],
        **kwargs,
    )


@dataclass(frozen=True, kw_only=True)
class _Model:
    def __post_init__(self) -> None:
        # A lone string where a list of strings belongs would be stored as a
        # tuple of characters. Refuse it; accept any other sequence as a tuple.
        for spec in dataclasses.fields(self):
            if not spec.metadata.get("strings"):
                continue
            value = getattr(self, spec.name)
            if isinstance(value, str):
                raise TypeError(
                    f"{type(self).__name__}.{spec.name} takes a sequence of strings, "
                    f"not a single string: use ({value!r},)"
                )
            if value is not None and not isinstance(value, tuple):
                object.__setattr__(self, spec.name, tuple(value))

    @classmethod
    def _load(cls: type[T], data: Mapping[str, Any]) -> T:
        """Build from cim's serialised form. Unknown keys are an error.

        The data comes from cim's library, so an unknown key means cim has a
        field these classes do not model yet. Failing is deliberate: silently
        dropping it would lose data on a round trip.
        """
        if not isinstance(data, Mapping):
            raise ManifestError(f"{cls.__name__}: expected a mapping, got {type(data).__name__}")
        specs = {(f.metadata.get("key") or f.name): f for f in dataclasses.fields(cls)}
        unknown = sorted(set(data) - set(specs))
        if unknown:
            raise ManifestError(
                f"{cls.__name__}: unknown field(s) {', '.join(unknown)}. "
                "pyadi-cim's models are out of step with the cim it was built against"
            )
        kwargs: dict[str, Any] = {}
        for key, spec in specs.items():
            if key not in data:
                continue
            value = data[key]
            load = spec.metadata.get("load")
            kwargs[spec.name] = load(value) if (load and value is not None) else value
        try:
            return cls(**kwargs)
        except TypeError as exc:
            raise ManifestError(f"{cls.__name__}: {exc}") from None

    def to_dict(self) -> dict[str, Any]:
        """The serialised form cim uses: plain dicts and lists, cim's key names."""
        out: dict[str, Any] = {}
        for spec in dataclasses.fields(self):
            value = getattr(self, spec.name)
            dump = spec.metadata.get("dump")
            out[spec.metadata.get("key") or spec.name] = (
                dump(value) if (dump and value is not None) else value
            )
        return out


# -- manifest (sdk.yml) -------------------------------------------------------


@dataclass(frozen=True, kw_only=True)
class GitRepo(_Model):
    """One entry of a manifest's ``gits:`` list."""

    name: str = _field(required=True)
    url: str = _field(required=True)
    #: Branch, tag or commit to check out.
    commit: str = _field(required=True)
    #: Repositories whose build must run first (``depends_on`` in older manifests).
    build_depends_on: tuple[str, ...] | None = _strings()
    #: Repositories that must be cloned first.
    git_depends_on: tuple[str, ...] | None = _strings()
    #: Build commands.
    build: tuple[str, ...] | None = _strings()
    documentation_dir: str | None = _field()
    #: Requirement files or packages (``python-deps`` in the manifest).
    python_deps: tuple[str, ...] | None = _strings(key="python-deps")
    #: Groups this repository belongs to, for ``include_group`` / ``exclude_group``.
    group: tuple[str, ...] | None = _strings()


@dataclass(frozen=True, kw_only=True)
class Toolchain(_Model):
    """One entry of a manifest's ``toolchains:`` list."""

    name: str | None = _field()
    url: str = _field(required=True)
    destination: str = _field(required=True)
    strip_components: int | None = _field()
    os: str | None = _field()
    arch: str | None = _field()
    sha256: str | None = _field()
    mirror_destination: str | None = _field()
    environment: dict[str, str] | None = _mapping()
    post_install_commands: tuple[str, ...] | None = _strings()
    headers: dict[str, str] | None = _mapping()
    basic_auth: str | None = _field()


@dataclass(frozen=True, kw_only=True)
class CopyFile(_Model):
    """One entry of a manifest's ``copy_files:`` list."""

    source: str = _field(required=True)
    dest: str = _field(required=True)
    cache: bool | None = _field()
    sha256: str | None = _field()
    post_data: str | None = _field()
    symlink: bool | None = _field()
    headers: dict[str, str] | None = _mapping()
    basic_auth: str | None = _field()
    os: str | None = _field()


@dataclass(frozen=True, kw_only=True)
class InstallStep(_Model):
    """One entry of a manifest's ``install:`` list."""

    name: str = _field(required=True)
    depends_on: tuple[str, ...] | None = _strings()
    sentinel: bool | None = _field()
    commands: tuple[str, ...] | None = _strings()
    depends_on_gits: tuple[str, ...] | None = _strings()
    os: str | None = _field()


@dataclass(frozen=True, kw_only=True)
class MakefileInclude(_Model):
    """The structured form of ``makefile_include:``."""

    files: tuple[str, ...] = _strings(default=())
    exclude: tuple[str, ...] = _strings(default=())


@dataclass(frozen=True, kw_only=True)
class Extends(_Model):
    """A manifest's ``extends:`` reference to a base target."""

    target: str = _field(required=True)
    version: str | None = _field()
    source: str | None = _field()


@dataclass(frozen=True, kw_only=True)
class Direnv(_Model):
    used: bool = _field(required=True)
    venv_path: str | None = _field()


@dataclass(frozen=True, kw_only=True)
class Phase:
    """A workspace phase such as ``build`` or ``test``: commands, and what must run first."""

    commands: tuple[str, ...]
    depends_on: tuple[str, ...] | None = None

    @classmethod
    def _load(cls, data: Any) -> Phase:
        # cim writes a plain command list, or {commands, depends_on}.
        if isinstance(data, Mapping):
            unknown = sorted(set(data) - {"commands", "depends_on"})
            if unknown:
                raise ManifestError(f"Phase: unknown field(s) {', '.join(unknown)}")
            depends_on = data.get("depends_on")
            return cls(
                commands=tuple(data.get("commands") or ()),
                depends_on=None if depends_on is None else tuple(depends_on),
            )
        return cls(commands=tuple(data))

    def to_dict(self) -> Any:
        if self.depends_on is None:
            return list(self.commands)
        if not self.commands:
            # cim reads {commands: [], depends_on: [...]} as "no phase at all";
            # a dependency-only phase must be written without the commands key.
            return {"depends_on": list(self.depends_on)}
        return {"commands": list(self.commands), "depends_on": list(self.depends_on)}


def _phase(**kwargs: Any) -> Any:
    return _field(load=Phase._load, dump=lambda value: value.to_dict(), **kwargs)


def _load_makefile_include(data: Any) -> Any:
    if isinstance(data, Mapping):
        return MakefileInclude._load(data)
    return tuple(data)


def _dump_makefile_include(value: Any) -> Any:
    if isinstance(value, MakefileInclude):
        return value.to_dict()
    return list(value)


@dataclass(frozen=True, kw_only=True)
class Manifest(_Model):
    """An ``sdk.yml`` manifest."""

    gits: tuple[GitRepo, ...] = _many(GitRepo, default=())
    toolchains: tuple[Toolchain, ...] | None = _many(Toolchain)
    copy_files: tuple[CopyFile, ...] | None = _many(CopyFile)
    install: tuple[InstallStep, ...] | None = _many(InstallStep)
    #: Legacy form: raw Makefile lines. Structured form: :class:`MakefileInclude`.
    makefile_include: tuple[str, ...] | MakefileInclude | None = _field(
        load=_load_makefile_include, dump=_dump_makefile_include
    )
    #: Base target this manifest derives from; ``None`` once resolved.
    extends: Extends | None = _one(Extends)
    #: Overlay rules applied when merging over the base (cim's serialised form).
    overlay: dict[str, Any] | None = _mapping()
    build_folder: str | None = _field()
    envsetup: Phase | None = _phase()
    test: Phase | None = _phase()
    clean: Phase | None = _phase()
    build: Phase | None = _phase()
    flash: Phase | None = _phase()
    help: Phase | None = _phase()
    variables: dict[str, str] | None = _mapping()
    phases: tuple[str, ...] | None = _strings()
    direnv: Direnv | None = _one(Direnv)

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> Manifest:
        """Build a manifest from plain data, as it would appear in ``sdk.yml``.

        cim checks the data and expands shorthand (a single build command as a
        string, ``extends: base``, numeric commits). Raises
        :class:`adicim.ManifestError` if cim rejects it.
        """
        with _native_errors():
            return cls._load(_native.normalize_config(dict(data)))


# -- dependency files ---------------------------------------------------------


def _load_packages(items: Any) -> tuple[Any, ...]:
    return tuple(item if isinstance(item, str) else tuple(item) for item in items)


def _dump_packages(items: Any) -> list[Any]:
    return [item if isinstance(item, str) else list(item) for item in items]


@dataclass(frozen=True, kw_only=True)
class DistroPackages(_Model):
    """Packages for one distribution in ``os-dependencies.yml``."""

    version: str | None = _field()
    #: Install command, for example ``"apt-get install"``.
    command: str = _field(required=True)
    #: Package names. A nested tuple is a group of alternatives installed together.
    packages: tuple[str | tuple[str, ...], ...] = _field(
        load=_load_packages, dump=_dump_packages, default=()
    )


@dataclass(frozen=True)
class OsDependencies:
    """``os-dependencies.yml``: platform key -> distribution key -> packages."""

    platforms: dict[str, dict[str, DistroPackages]]

    @classmethod
    def _load(cls, data: Mapping[str, Any]) -> OsDependencies:
        return cls(
            platforms={
                platform: {name: DistroPackages._load(d) for name, d in distros.items()}
                for platform, distros in data.items()
            }
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            platform: {name: d.to_dict() for name, d in distros.items()}
            for platform, distros in self.platforms.items()
        }


@dataclass(frozen=True, kw_only=True)
class PythonProfile(_Model):
    packages: tuple[str, ...] = _strings(default=())
    requirements: tuple[str, ...] | None = _strings()


def _load_profiles(data: Mapping[str, Any]) -> dict[str, PythonProfile]:
    return {name: PythonProfile._load(profile) for name, profile in data.items()}


@dataclass(frozen=True, kw_only=True)
class PythonDependencies(_Model):
    """``python-dependencies.yml``: named package profiles."""

    profiles: dict[str, PythonProfile] = _field(
        load=_load_profiles,
        dump=lambda profiles: {name: p.to_dict() for name, p in profiles.items()},
        required=True,
    )
    default: str = _field(required=True)


# -- workspace ----------------------------------------------------------------


@dataclass(frozen=True, kw_only=True)
class WorkspaceMarker(_Model):
    """The ``.workspace`` file cim writes when it creates a workspace."""

    workspace_version: str = _field(required=True)
    created_at: str = _field(required=True)
    config_file: str = _field(required=True)
    target: str = _field(required=True)
    target_version: str = _field(required=True)
    config_sha256: str = _field(required=True)
    mirror_path: str = _field(required=True)
    cim_version: str = _field(required=True)
    cim_sha256: str = _field(required=True)
    cim_commit: str = _field(required=True)
    no_mirror: bool | None = _field()
    #: Manifest source the workspace was created from (URL or path).
    config_source_dir: str | None = _field()
    manifest_path: str | None = _field()
    match_pattern: str | None = _field()
    #: Comma-separated group names, as given at init time.
    include_groups: str | None = _field()
    exclude_groups: str | None = _field()


@dataclass(frozen=True)
class DiscoveredTarget:
    """A target a manifest source repository exposes."""

    name: str
    #: Path of the target's ``sdk.yml``, relative to the repository root.
    manifest_path: Path


@dataclass(frozen=True)
class HostInfo:
    """Operating system and architecture as cim names them for host filtering."""

    os: str
    arch: str


# -- functions ----------------------------------------------------------------


def load_manifest(path: StrPath, *, resolve_extends: bool = True) -> Manifest:
    """Load an ``sdk.yml``.

    With ``resolve_extends`` (the default) an ``extends:`` chain is merged
    exactly as cim merges it, from the ``.cim/target-overlays/`` directory
    beside the file. That directory exists in an initialised workspace. For a
    manifest in a source repository that uses ``extends:``, pass
    ``resolve_extends=False`` and merge with :func:`apply_overlay`.
    """
    with _native_errors():
        return Manifest._load(_native.load_config(os.fspath(path), resolve_extends))


def load_os_dependencies(path: StrPath) -> OsDependencies:
    """Load an ``os-dependencies.yml``."""
    with _native_errors():
        return OsDependencies._load(_native.load_os_dependencies(os.fspath(path)))


def load_python_dependencies(path: StrPath) -> PythonDependencies:
    """Load a ``python-dependencies.yml``."""
    with _native_errors():
        return PythonDependencies._load(_native.load_python_dependencies(os.fspath(path)))


def discover_targets(repo: StrPath) -> list[DiscoveredTarget]:
    """List the targets a local manifest source repository exposes.

    Honours a root ``.cim.yml`` index when present, otherwise the
    ``targets/<name>/sdk.yml`` layout.
    """
    with _native_errors():
        found = _native.discover_targets(os.fspath(repo))
    return [DiscoveredTarget(name=name, manifest_path=Path(path)) for name, path in found]


def resolve_manifest_path(
    repo: StrPath, target: str, *, manifest_path: StrPath | None = None
) -> Path:
    """Repository-relative path of the ``sdk.yml`` that ``target`` selects in ``repo``.

    ``manifest_path`` is an explicit override, checked to exist inside the repository.
    """
    override = None if manifest_path is None else os.fspath(manifest_path)
    with _native_errors():
        return Path(_native.resolve_manifest_path(os.fspath(repo), target, override))


def _as_manifest(manifest: Manifest | StrPath) -> Manifest:
    if isinstance(manifest, Manifest):
        return manifest
    return load_manifest(manifest)


def validate_manifest(manifest: Manifest | StrPath) -> None:
    """Check a manifest's dependency references and clone order.

    Accepts a :class:`Manifest` or the path of an ``sdk.yml``. Raises
    :class:`adicim.ManifestError` naming the problem: a dependency on a
    repository or install step that does not exist, or a circular dependency.
    """
    data = _as_manifest(manifest).to_dict()
    with _native_errors():
        _native.validate_config(data)


def clone_order(manifest: Manifest | StrPath) -> list[list[str]]:
    """Repository names grouped into clone tiers.

    Repositories in one tier have no dependencies on each other; each tier
    depends only on the tiers before it.
    """
    data = _as_manifest(manifest).to_dict()
    with _native_errors():
        return _native.clone_order(data)


def apply_overlay(
    base: Manifest, derived: Manifest, overlay: Mapping[str, Any] | None = None
) -> Manifest:
    """Merge ``derived`` over ``base`` with cim's overlay engine.

    ``overlay`` defaults to the ``overlay:`` section of ``derived``.
    """
    with _native_errors():
        merged = _native.apply_overlay(
            base.to_dict(), derived.to_dict(), None if overlay is None else dict(overlay)
        )
        return Manifest._load(merged)


def _prune_none(value: Any) -> Any:
    if isinstance(value, dict):
        return {k: _prune_none(v) for k, v in value.items() if v is not None}
    if isinstance(value, list):
        return [_prune_none(v) for v in value]
    return value


def dump_manifest(manifest: Manifest) -> str:
    """Serialise a manifest to ``sdk.yml`` text.

    The manifest is checked against cim's schema first. Unset fields are left out.
    """
    with _native_errors():
        normalized = _native.normalize_config(manifest.to_dict())
        # Back through the models: their to_dict() is what cim reads back
        # unchanged (cim's own serialised form loses dependency-only phases).
        return _native.dump_yaml(_prune_none(Manifest._load(normalized).to_dict()))


def read_workspace_marker(path: StrPath) -> WorkspaceMarker:
    """Read a workspace's ``.workspace`` marker. ``path`` is the workspace or the file."""
    marker_path = Path(path)
    if marker_path.is_dir():
        marker_path = marker_path / WORKSPACE_MARKER_FILE
    with _native_errors():
        return WorkspaceMarker._load(_native.read_workspace_marker(os.fspath(marker_path)))


def find_workspace_root(start: StrPath | None = None) -> Path | None:
    """Find the workspace containing ``start`` (default: the current directory).

    Walks up the directory tree looking for a ``.workspace`` marker, as cim
    does. Returns ``None`` if there is none.
    """
    current = Path.cwd() if start is None else Path(start).resolve()
    for directory in (current, *current.parents):
        if (directory / WORKSPACE_MARKER_FILE).is_file():
            return directory
    return None


def host_info() -> HostInfo:
    """The host OS and architecture as cim detects them."""
    return HostInfo(*_native.host_info())
