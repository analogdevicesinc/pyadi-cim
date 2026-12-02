Commands
========

Creating a workspace
--------------------

:func:`adicim.init` runs ``cim init`` and returns a :class:`adicim.Workspace`.

.. code-block:: python

   import adicim

   ws = adicim.init(
       "adi-linux",
       source="https://github.com/tfcollins/datax-manifests.git",
       version="6efed11c826f35f5e3a5da3c10ebd54c309f25fa",
       workspace="/scratch/adi-linux",
   )

``workspace`` is required, so the caller always knows where the workspace is.
Confirmation prompts are always skipped. To open a workspace that already exists,
use ``adicim.Workspace(path)``.

Working in a workspace
----------------------

.. code-block:: python

   ws.makefile()
   ws.make("sdk-build", jobs=8, KERNEL_PLATFORM="zynqmp")

   ws.update()
   ws.install_pip(profile="dev")
   ws.install_toolchains()
   ws.foreach("git status --short")

Keyword arguments mirror cim's long flags. Group filters accept a list:
``include_group=["kernel", "boot"]`` becomes ``--include-group kernel,boot``.

.. list-table::
   :header-rows: 1
   :widths: 34 66

   * - Method
     - cim command
   * - :meth:`~adicim.Workspace.makefile`
     - ``cim makefile``
   * - :meth:`~adicim.Workspace.update`
     - ``cim update``
   * - :meth:`~adicim.Workspace.foreach`
     - ``cim foreach``
   * - :meth:`~adicim.Workspace.add`
     - ``cim add``
   * - :meth:`~adicim.Workspace.install_os_deps`
     - ``cim install os-deps``
   * - :meth:`~adicim.Workspace.install_pip`
     - ``cim install pip``
   * - :meth:`~adicim.Workspace.install_toolchains`
     - ``cim install toolchains``
   * - :meth:`~adicim.Workspace.install_tools`
     - ``cim install tools``
   * - :meth:`~adicim.Workspace.make`
     - ``make`` on the generated Makefile

:meth:`~adicim.Workspace.make` passes any other keyword as a ``NAME=value`` make
variable. A variable whose name is also an option of the method, such as
``capture``, goes in ``variables={...}``.

Checks the typed methods make
-----------------------------

cim exits with status 0 for some failures: running outside a workspace, or with an
``sdk.yml`` that does not parse. The typed :class:`~adicim.Workspace` methods check
for these before running and raise, so a returned result means the command ran in a
real workspace.

Everything else
---------------

Subcommands without a typed method go through :func:`adicim.run` or
:meth:`adicim.Workspace.run`, which check nothing:

.. code-block:: python

   ws.run("docs", "build", "--format", "html")
   adicim.run("config", "--list", capture=True).stdout

Output
------

By default a command writes to the calling process's own stdout and stderr. Every
command also accepts these options:

.. list-table::
   :header-rows: 1
   :widths: 30 70

   * - Option
     - Effect
   * - ``stdout=``, ``stderr=``
     - Send output to a file object, as with ``subprocess.run``
   * - ``capture=True``
     - Collect output as text in ``result.stdout`` and ``result.stderr``
   * - ``check=False``
     - Return the result on a non-zero exit, without raising
   * - ``timeout=``
     - Seconds before the command is killed

Standard input is always closed, and ``--yes`` is passed wherever cim has it, so a
command never waits on a prompt.

Errors
------

.. list-table::
   :header-rows: 1
   :widths: 30 70

   * - Exception
     - Raised when
   * - :class:`~adicim.CimCommandError`
     - cim or ``make`` exited non-zero. Carries ``argv``, ``returncode``, ``stdout``
       and ``stderr``
   * - :class:`~adicim.CimNotFoundError`
     - no usable ``cim`` executable could be located
   * - :class:`~adicim.ManifestError`
     - a manifest, dependency file or marker is missing or invalid
   * - :class:`~adicim.CimError`
     - the base class of the three above; also timeouts and failed checks

.. code-block:: python

   try:
       adicim.init("adi-linux", source=url, workspace=path, capture=True)
   except adicim.CimCommandError as err:
       print(err.returncode, err.stderr)

Which cim runs
--------------

:func:`adicim.find_cim_bin` returns the executable in use. The lookup order is:

1. the ``cim=`` argument, where given;
2. the ``ADICIM_CIM_BIN`` environment variable;
3. the executable installed with this package;
4. ``cim`` on ``PATH``, only if it reports the same cim version and commit this
   package was built for.

A different cim on ``PATH`` is refused with an error that names it, because an older
cim may not accept the options this package passes. Set ``ADICIM_CIM_BIN`` to use it
anyway.
