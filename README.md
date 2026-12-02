# pyadi-cim

Python bindings for [cim (Code in Motion)](https://github.com/analogdevicesinc/cim),
the multi-repository workspace manager.

One package gives Python three things:

- **A pinned `cim`.** `pip install pyadi-cim` puts the `cim` executable in the
  environment's `bin/`, at the exact cim version this package was built from.
- **cim commands as Python calls.** `init`, `makefile`, `update`, `install ...` with
  keyword arguments and exceptions instead of hand-built `subprocess` argv.
- **Manifests as Python data.** `sdk.yml` files, `extends:` chains, target
  discovery and workspace markers, read and merged by cim's own Rust library.

```console
pip install pyadi-cim
```

The import name is `adicim`. Python 3.10 or newer; no Python dependencies.

Documentation: <https://tfcollins.github.io/pyadi-cim/>

pyadi-cim is not on PyPI yet. Until its first release, install the newest
development build, which is rebuilt from `main` on every push and kept on the
[`development` release](https://github.com/tfcollins/pyadi-cim/releases/tag/development):

```console
pip install --pre --no-index --find-links https://github.com/tfcollins/pyadi-cim/releases/expanded_assets/development pyadi-cim
```

## Commands

```python
import adicim

ws = adicim.init(
    "adi-linux",
    source="https://github.com/tfcollins/datax-manifests.git",
    version="6efed11c826f35f5e3a5da3c10ebd54c309f25fa",
    workspace="/scratch/adi-linux",
)
ws.makefile()
ws.make("sdk-build", jobs=8, KERNEL_PLATFORM="zynqmp")

ws.update()
ws.install_pip(profile="dev")
ws.foreach("git status --short")
```

`adicim.init` returns a `Workspace`; `adicim.Workspace(path)` opens an existing one.
Its methods are `makefile`, `update`, `foreach`, `add`, `install_os_deps`,
`install_pip`, `install_toolchains`, `install_tools` and `make`. Keyword arguments
mirror cim's long flags (`include_group=["kernel"]` is `--include-group kernel`).

`make` takes the same output options as the cim commands; any other keyword is a
make variable. A variable named like an option goes in `variables={...}`.

cim exits 0 for some failures, such as running outside a workspace or with an
`sdk.yml` that does not parse. The typed `Workspace` methods check for those before
running and raise, so a returned result means the command ran in a real workspace.

Anything without a typed wrapper goes through `run`, which checks nothing:

```python
ws.run("docs", "build", "--format", "html")
adicim.run("config", "--list", capture=True).stdout
```

### Output and errors

By default a command writes to your process's own stdout and stderr. Every command
also accepts:

| Option | Effect |
|---|---|
| `stdout=`, `stderr=` | Send output to a file object, as with `subprocess.run` |
| `capture=True` | Collect output as text in `result.stdout` / `result.stderr` |
| `check=False` | Return the result instead of raising on a non-zero exit |
| `timeout=` | Seconds before the command is killed |

Standard input is always closed and `--yes` is passed where cim has it, so a
command never waits on a prompt.

| Exception | Raised when |
|---|---|
| `CimCommandError` | cim (or `make`) exited non-zero. Has `argv`, `returncode`, `stdout`, `stderr` |
| `CimNotFoundError` | no `cim` executable could be located |
| `ManifestError` | a manifest, dependency file or marker is missing or invalid |
| `CimError` | base class of all three; also timeouts and other failures to run |

### Which `cim` runs

`adicim.find_cim_bin()` returns the executable in use. The lookup order is:

1. the `cim=` argument, where given;
2. the `ADICIM_CIM_BIN` environment variable;
3. the executable installed with this package;
4. `cim` on `PATH`, only if it reports the same cim version and commit this
   package was built for.

A different cim on `PATH` is refused with an error that names it, because an older
cim may not accept the options this package passes. Set `ADICIM_CIM_BIN` to use it
anyway.

`adicim.cim_version()` returns its version, SHA-256 and commit.

## Manifests

```python
manifest = adicim.load_manifest("workspace/sdk.yml")  # extends: chain resolved
for repo in manifest.gits:
    print(repo.name, repo.url, repo.commit)

adicim.list_targets("path/to/manifest-repo")  # [DiscoveredTarget(name=..., manifest_path=...)]
adicim.list_targets(source="https://example.com/manifests.git")  # ["adi-linux", ...]
adicim.list_target_versions("adi-linux", source="https://example.com/manifests.git")

adicim.validate_manifest(manifest)  # raises ManifestError on a bad dependency or a cycle
adicim.clone_order(manifest)  # [["linux"], ["hdl"], ...]

ws.marker  # the .workspace file: target, version, cim commit, ...
ws.manifest
adicim.find_workspace_root()  # walk up from the current directory
```

Manifests are immutable dataclasses (`Manifest`, `GitRepo`, `Toolchain`, `CopyFile`,
`InstallStep`, `Phase`, ...). To write one:

```python
manifest = adicim.Manifest.from_dict(
    {
        "gits": [
            {
                "name": "linux",
                "url": "https://github.com/analogdevicesinc/linux.git",
                "commit": "2023_R2",
                "build": "make",
            }
        ],
        "variables": {"JOBS": "8"},
    }
)
Path("sdk.yml").write_text(adicim.dump_manifest(manifest))
```

`from_dict` and `dump_manifest` pass the data through cim's schema, so shorthand is
expanded and mistakes are reported the way cim reports them.

Also available: `load_os_dependencies`, `load_python_dependencies`,
`resolve_manifest_path`, `apply_overlay`, `read_workspace_marker`, `host_info`.

## Replacing a downloaded cim in CI

A workflow that downloads a cim release and verifies its checksum can install this
package instead:

```console
pip install pyadi-cim==<version>
cim --version
```

The executable lands in the same `bin/` directory as `python`, so existing calls to
`cim` keep working.

## Limits

- **`extends:` resolves inside a workspace.** cim copies base manifests into
  `.cim/target-overlays/` at init time, and `load_manifest` resolves from there.
  A manifest still in its source repository loads with `resolve_extends=False`;
  merge it yourself with `apply_overlay(base, derived)`.
- **`foreach` does not raise on a failing command.** cim prints the failure and
  exits 0. Use `capture=True` and read the output when it matters.
- **`add` checks cim's edit.** cim edits `sdk.yml` as text and reports success
  either way; the bundled cim can put the new entry in the wrong place.
  `Workspace.add` re-reads the file, and if the repository is not in `gits` or
  anything else changed, it restores the file and raises `CimError`.
- **Commands run the executable.** Only manifest handling is in-process.
- **No wheels for musl or 32-bit ARM.** Linux x86_64 and aarch64 (glibc), macOS
  x86_64 and arm64, Windows x86_64.

## Versions

The package version follows the cim version it ships: `pyadi-cim 1.2.8` contains
cim 1.2.8, and wrapper-only fixes are `.postN` releases. A `.devN` version is built
from an unreleased cim commit. `adicim.CIM_VERSION` and `adicim.CIM_COMMIT` say
exactly which.

## Development

cim is vendored as a git submodule in `vendor/cim`. The wheel's `cim` executable and
the `adicim._native` extension are both built from it.

```console
git clone --recurse-submodules https://github.com/tfcollins/pyadi-cim.git
cd pyadi-cim
uv venv && uv pip install -e '.[dev]'
pytest                 # unit, native and integration tests; no network needed
uv build --wheel       # dist/pyadi_cim-<version>-cp310-abi3-<platform>.whl
```

An editable install builds cim unoptimised, which makes `cim --version` slow
(it hashes its own executable). Copy `vendor/cim/target/release/cim` over
`.venv/bin/cim` after a wheel build, or test against the built wheel.

To move to a newer cim: check out the new commit in `vendor/cim`, copy
`vendor/cim/Cargo.lock` over `Cargo.lock` and run `cargo metadata` to re-add the
binding dependencies, bump `version` in `pyproject.toml`, then run the tests.
`tests/integration/test_drift.py` fails if a wrapped flag no longer exists, and the
manifest classes fail loudly on any field cim has added.

The documentation is a Sphinx site in `doc/`:

```console
uv pip install -r doc/requirements.txt
make -C doc html SPHINXOPTS="-W --keep-going"
```

## License

Apache-2.0, the same as cim.
