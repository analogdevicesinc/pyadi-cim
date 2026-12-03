Limits
======

``extends:`` resolves inside a workspace
   cim copies base manifests into ``.cim/target-overlays/`` at init time, and
   :func:`adicim.load_manifest` resolves from there. A manifest still in its source
   repository loads with ``resolve_extends=False``; merge it with
   :func:`adicim.apply_overlay`.

``foreach`` does not raise on a failing command
   cim prints the failure and exits 0. Use ``capture=True`` and read the output
   when the result matters.

``add`` checks cim's edit
   cim edits ``sdk.yml`` as text and reports success either way, and the bundled
   cim can put the new entry in the wrong place. :meth:`adicim.Workspace.add`
   re-reads the file. If the repository is not in ``gits``, or anything else
   changed, it restores the file and raises :class:`adicim.CimError`.

``run`` checks nothing
   :func:`adicim.run` and :meth:`adicim.Workspace.run` return whatever cim
   returns, including status 0 for "Not in a workspace".

Commands run the executable
   Only manifest handling is in-process. Each command starts a ``cim`` process.

User configuration is not applied to loaded manifests
   :func:`adicim.load_manifest` returns the manifest as written, with ``extends:``
   resolved. The overrides from cim's user configuration file and environment
   variable expansion, which cim applies when it runs a command, are not applied.

No wheels for musl or 32-bit ARM
   See :doc:`install`.
