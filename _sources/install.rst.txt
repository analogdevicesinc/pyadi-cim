Install
=======

.. code-block:: console

   pip install pyadi-cim

The import name is ``adicim``. Python 3.10 or newer is required, and the package has
no Python dependencies.

Installing also places the ``cim`` executable next to ``python`` in the environment's
``bin/`` directory (``Scripts\`` on Windows), so ``cim`` works from the shell too:

.. code-block:: console

   cim --version

Development builds
------------------

pyadi-cim is not on PyPI yet. Until its first release, install the newest
development build:

.. code-block:: console

   pip install --pre --no-index --find-links https://github.com/tfcollins/pyadi-cim/releases/expanded_assets/development pyadi-cim

Every push to ``main`` builds wheels for all supported platforms and replaces the
files on the `development release
<https://github.com/tfcollins/pyadi-cim/releases/tag/development>`__. Each build
has its own version, ``X.Y.Z.devN``, where ``N`` counts the commits on ``main``, so
running the command again with ``--upgrade`` moves to the newest build.

``--no-index`` keeps pip from looking anywhere but that release. The package has no
Python dependencies, so nothing else is needed.

Platforms
---------

Wheels are built for:

- Linux x86_64 and aarch64 (glibc 2.28 or newer)
- macOS x86_64 and arm64
- Windows x86_64

One wheel per platform covers every supported Python version. There are no wheels
for musl-based Linux or 32-bit ARM; on those platforms pip builds from the source
distribution, which needs a Rust toolchain.

cim itself calls ``git`` and, for some manifests, ``wget``, ``curl``, ``tar`` and
``unzip``. These must be installed separately.

Versions
--------

The package version follows the cim version it ships: pyadi-cim 1.2.8 contains cim
1.2.8, and fixes to the Python layer alone are ``.postN`` releases. A ``.devN``
version is built from a cim commit that upstream has not released yet.

To see exactly which cim is in use:

.. code-block:: python

   import adicim

   adicim.CIM_VERSION      # version of the cim source the package was built from
   adicim.CIM_COMMIT       # and its commit
   adicim.cim_version()    # what the executable itself reports
   adicim.find_cim_bin()   # where that executable is
