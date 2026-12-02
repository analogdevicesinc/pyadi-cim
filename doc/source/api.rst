API reference
=============

.. currentmodule:: adicim

Commands
--------

.. autofunction:: init

.. autoclass:: Workspace
   :members:

.. autofunction:: run

.. autofunction:: list_targets

.. autofunction:: list_target_versions

The cim executable
------------------

.. autofunction:: find_cim_bin

.. autofunction:: cim_version

.. autoclass:: CimVersion
   :members:

.. py:data:: CIM_VERSION
   :type: str

   Version of the cim source this package was built from.

.. py:data:: CIM_COMMIT
   :type: str

   Short commit of the cim source this package was built from.

.. py:data:: ENV_VAR
   :value: "ADICIM_CIM_BIN"

   Environment variable naming the ``cim`` executable to use.

Manifest functions
------------------

.. autofunction:: load_manifest

.. autofunction:: dump_manifest

.. autofunction:: validate_manifest

.. autofunction:: clone_order

.. autofunction:: apply_overlay

.. autofunction:: resolve_manifest_path

.. autofunction:: load_os_dependencies

.. autofunction:: load_python_dependencies

.. autofunction:: read_workspace_marker

.. autofunction:: find_workspace_root

.. autofunction:: host_info

Manifest data
-------------

Every class here is an immutable dataclass with a ``to_dict()`` method that returns
the plain data cim uses.

.. autoclass:: Manifest
   :members: from_dict, to_dict
   :undoc-members:

.. autoclass:: GitRepo

.. autoclass:: Toolchain

.. autoclass:: CopyFile

.. autoclass:: InstallStep

.. autoclass:: Phase

.. autoclass:: MakefileInclude

.. autoclass:: Extends

.. autoclass:: Direnv

.. autoclass:: OsDependencies

.. autoclass:: DistroPackages

.. autoclass:: PythonDependencies

.. autoclass:: PythonProfile

.. autoclass:: WorkspaceMarker

.. autoclass:: DiscoveredTarget

.. autoclass:: HostInfo

Exceptions
----------

.. autoexception:: CimError

.. autoexception:: CimCommandError

.. autoexception:: CimNotFoundError

.. autoexception:: ManifestError
