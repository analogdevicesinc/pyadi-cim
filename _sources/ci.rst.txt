Using it in CI
==============

A workflow that downloads a cim release archive and verifies its checksum can
install this package instead:

.. code-block:: console

   pip install pyadi-cim==<version>
   cim --version

The executable lands in the same ``bin/`` directory as ``python``, so existing calls
to ``cim`` keep working, and the version is pinned in the same place as every other
Python dependency.

From shell steps to Python
--------------------------

A script that builds cim command lines by hand, for example:

.. code-block:: python

   subprocess.run([cim, "init", "--target", "adi-linux", "--source", source,
                   "--version", commit, "--workspace", str(workspace), "--yes"], check=True)
   subprocess.run([cim, "makefile"], cwd=workspace, check=True)
   subprocess.run(["make", "sdk-build", f"KERNEL_PLATFORM={platform}"], cwd=workspace, check=True)

becomes:

.. code-block:: python

   ws = adicim.init("adi-linux", source=source, version=commit, workspace=workspace)
   ws.makefile()
   ws.make("sdk-build", KERNEL_PLATFORM=platform)

To keep a job's standard output clean for its own results, send cim's output
elsewhere:

.. code-block:: python

   import sys

   ws = adicim.init("adi-linux", source=source, workspace=workspace, stdout=sys.stderr)

Keeping runs hermetic
---------------------

cim reads its user configuration and default mirror location from the home
directory. To keep a job independent of the runner's state, point ``HOME`` at a
scratch directory through ``env``; the workspace keeps that environment for later
commands:

.. code-block:: python

   ws = adicim.init("adi-linux", source=source, workspace=workspace,
                    no_mirror=True, env={"HOME": str(scratch_home)})
