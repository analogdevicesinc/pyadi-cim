Development
===========

cim is vendored as a git submodule in ``vendor/cim``. The wheel's ``cim`` executable
and the ``adicim._native`` extension are both built from it by ``setuptools-rust``.

.. code-block:: console

   git clone --recurse-submodules https://github.com/tfcollins/pyadi-cim.git
   cd pyadi-cim
   uv venv && uv pip install -e '.[dev]'
   pytest                 # unit, native and integration tests; no network needed
   pytest -m network      # also the checks that clone from GitHub
   uv build --wheel

A Rust toolchain (1.85 or newer) is required.

An editable install builds cim unoptimised, which makes ``cim --version`` slow,
because cim hashes its own executable. After a wheel build, copy
``vendor/cim/target/release/cim`` over ``.venv/bin/cim``, or test against the built
wheel.

Tests
-----

.. list-table::
   :header-rows: 1
   :widths: 28 72

   * - Directory
     - What it covers
   * - ``tests/unit``
     - Argument construction, output handling and executable lookup, against a
       stand-in ``cim``
   * - ``tests/native``
     - Manifests, dependency files and markers through cim's library
   * - ``tests/integration``
     - The typed API driving the real bundled ``cim`` on local git repositories,
       and the drift guards described below

Moving to a newer cim
---------------------

1. Check out the new commit or tag in ``vendor/cim``.
2. Copy ``vendor/cim/Cargo.lock`` over ``Cargo.lock`` and run ``cargo metadata`` to
   add the binding dependencies back. This keeps the extension on the same
   dependency versions as the executable.
3. Set ``version`` in ``pyproject.toml``.
4. Run the tests.

Two guards make a mismatch fail loudly:

- ``tests/integration/test_drift.py`` runs every typed command with every option
  and checks each flag against the bundled cim's ``--help``. It also checks that the
  executable, the extension and the pinned submodule are the same cim commit.
- The manifest classes raise on any field they do not know, so a field added to cim
  is reported the first time a manifest is loaded.

Documentation
-------------

.. code-block:: console

   uv pip install -r doc/requirements.txt
   make -C doc html SPHINXOPTS="-W --keep-going"

The site uses the Analog Devices ``cosmic`` theme from ``adi-doctools``.
