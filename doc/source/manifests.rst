Manifests
=========

Manifest handling runs cim's own library inside the Python process. Loading,
``extends:`` merging, target discovery and validation therefore behave exactly as
they do in the ``cim`` executable.

Reading a manifest
------------------

.. code-block:: python

   import adicim

   manifest = adicim.load_manifest("workspace/sdk.yml")
   for repo in manifest.gits:
       print(repo.name, repo.url, repo.commit)

   manifest.toolchains      # tuple of Toolchain, or None
   manifest.variables       # dict, or None
   manifest.build           # Phase(commands=..., depends_on=...)

A manifest is an immutable :class:`adicim.Manifest`. Its sections are
:class:`~adicim.GitRepo`, :class:`~adicim.Toolchain`, :class:`~adicim.CopyFile`,
:class:`~adicim.InstallStep` and :class:`~adicim.Phase` objects. A section that the
file leaves out is ``None``.

Inside a workspace
------------------

.. code-block:: python

   ws = adicim.Workspace("/scratch/adi-linux")
   ws.manifest              # sdk.yml with its extends: chain resolved
   ws.marker                # the .workspace file: target, version, cim commit, ...

   adicim.find_workspace_root()          # walk up from the current directory
   adicim.read_workspace_marker(path)

Targets in a manifest source
----------------------------

.. code-block:: python

   # A local checkout: read in-process
   adicim.list_targets("path/to/manifest-repo")
   # [DiscoveredTarget(name="adi-linux", manifest_path=Path("targets/adi-linux/sdk.yml")), ...]

   # A git URL: through `cim list-targets`
   adicim.list_targets(source="https://example.com/manifests.git")      # ["adi-linux", ...]
   adicim.list_target_versions("adi-linux", source="https://example.com/manifests.git")

   adicim.resolve_manifest_path("path/to/manifest-repo", "adi-linux")

A root ``.cim.yml`` index is honoured when the repository has one. Otherwise targets
follow the ``targets/<name>/sdk.yml`` layout.

Checking a manifest
-------------------

.. code-block:: python

   adicim.validate_manifest(manifest)    # or the path of an sdk.yml
   adicim.clone_order(manifest)          # [["linux"], ["hdl"], ...]

:func:`adicim.validate_manifest` raises :class:`adicim.ManifestError` for a dependency
on a repository or install step that does not exist, and for a circular dependency.

Writing a manifest
------------------

.. code-block:: python

   from pathlib import Path

   manifest = adicim.Manifest.from_dict({
       "gits": [{"name": "linux",
                 "url": "https://github.com/analogdevicesinc/linux.git",
                 "commit": "2023_R2",
                 "build": "make"}],
       "variables": {"JOBS": "8"},
   })
   Path("sdk.yml").write_text(adicim.dump_manifest(manifest))

:meth:`adicim.Manifest.from_dict` and :func:`adicim.dump_manifest` pass the data
through cim's schema. Shorthand is expanded (a single build command given as a
string, ``extends: base``, numeric commits) and mistakes are reported the way cim
reports them.

To change a loaded manifest, make a modified copy:

.. code-block:: python

   import dataclasses

   pinned = dataclasses.replace(
       manifest,
       gits=tuple(dataclasses.replace(g, commit=locked[g.name]) for g in manifest.gits),
   )

``extends:`` and overlays
-------------------------

cim copies base manifests into ``.cim/target-overlays/`` when it creates a
workspace, and :func:`adicim.load_manifest` resolves an ``extends:`` chain from
there. A manifest still in its source repository has no such directory. Load it
unresolved and merge it yourself:

.. code-block:: python

   base = adicim.load_manifest("targets/base/sdk.yml")
   derived = adicim.load_manifest("targets/app/sdk.yml", resolve_extends=False)
   merged = adicim.apply_overlay(base, derived)

Dependency files
----------------

.. code-block:: python

   adicim.load_os_dependencies("targets/base/os-dependencies.yml")
   adicim.load_python_dependencies("targets/base/python-dependencies.yml")
