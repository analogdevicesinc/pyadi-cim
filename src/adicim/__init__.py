"""Python bindings for cim (Code in Motion).

Three things in one package:

* the ``cim`` executable itself, pinned to the version this package was built from;
* cim's commands as Python calls (:func:`init`, :class:`Workspace`, :func:`run`);
* manifests as Python data, read and merged by cim's own library
  (:func:`load_manifest`, :func:`list_targets`, :func:`validate_manifest`, ...).
"""

from __future__ import annotations

from importlib.metadata import PackageNotFoundError
from importlib.metadata import version as _dist_version

from ._binary import ENV_VAR, CimVersion, cim_version, find_cim_bin
from ._run import run
from .commands import Workspace, init, list_target_versions, list_targets
from .errors import CimCommandError, CimError, CimNotFoundError, ManifestError
from .manifest import (
    CIM_COMMIT,
    CIM_VERSION,
    CopyFile,
    Direnv,
    DiscoveredTarget,
    DistroPackages,
    Extends,
    GitRepo,
    HostInfo,
    InstallStep,
    MakefileInclude,
    Manifest,
    OsDependencies,
    Phase,
    PythonDependencies,
    PythonProfile,
    Toolchain,
    WorkspaceMarker,
    apply_overlay,
    clone_order,
    dump_manifest,
    find_workspace_root,
    host_info,
    load_manifest,
    load_os_dependencies,
    load_python_dependencies,
    read_workspace_marker,
    resolve_manifest_path,
    validate_manifest,
)

try:
    __version__ = _dist_version("pyadi-cim")
except PackageNotFoundError:  # pragma: no cover - running from a source tree
    __version__ = "0+unknown"

__all__ = [
    "CIM_COMMIT",
    "CIM_VERSION",
    "ENV_VAR",
    "CimCommandError",
    "CimError",
    "CimNotFoundError",
    "CimVersion",
    "CopyFile",
    "Direnv",
    "DiscoveredTarget",
    "DistroPackages",
    "Extends",
    "GitRepo",
    "HostInfo",
    "InstallStep",
    "MakefileInclude",
    "Manifest",
    "ManifestError",
    "OsDependencies",
    "Phase",
    "PythonDependencies",
    "PythonProfile",
    "Toolchain",
    "Workspace",
    "WorkspaceMarker",
    "__version__",
    "apply_overlay",
    "cim_version",
    "clone_order",
    "dump_manifest",
    "find_cim_bin",
    "find_workspace_root",
    "host_info",
    "init",
    "list_target_versions",
    "list_targets",
    "load_manifest",
    "load_os_dependencies",
    "load_python_dependencies",
    "read_workspace_marker",
    "resolve_manifest_path",
    "run",
    "validate_manifest",
]
