pyadi-cim
=========

Python bindings for `cim (Code in Motion) <https://github.com/analogdevicesinc/cim>`__,
the multi-repository workspace manager.

One package gives Python three things:

- **A pinned cim.** ``pip install pyadi-cim`` puts the ``cim`` executable in the
  environment's ``bin/``, at the exact cim version the package was built from.
- **cim commands as Python calls.** ``init``, ``makefile``, ``update`` and
  ``install`` with keyword arguments and exceptions, in place of hand-built
  ``subprocess`` argument lists.
- **Manifests as Python data.** ``sdk.yml`` files, ``extends:`` chains, target
  discovery and workspace markers, read and merged by cim's own Rust library.

.. code-block:: python

   import adicim

   ws = adicim.init("adi-linux", source=manifests_url, version=commit, workspace="/scratch/ws")
   ws.makefile()
   ws.make("sdk-build", jobs=8, KERNEL_PLATFORM="zynqmp")

   for repo in ws.manifest.gits:
       print(repo.name, repo.commit)

This documentation describes pyadi-cim |release|, which ships cim |cim_version|
(commit |cim_commit|).

How it fits together
--------------------

.. raw:: html
   :file: _static/images/architecture.svg

Commands run the ``cim`` executable as a separate process. Manifest functions call
cim's library directly, inside the Python process. Both are compiled from the same
cim commit, so a manifest read in Python is resolved exactly as ``cim init`` would
resolve it.

.. toctree::
   :maxdepth: 2
   :caption: User guide

   install
   commands
   manifests
   ci
   limits

.. toctree::
   :maxdepth: 2
   :caption: Reference

   api
   development
