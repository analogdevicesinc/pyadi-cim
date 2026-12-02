# pyadi-cim design

Status: approved 2026-12-01. This is the design the first implementation was built
from, followed by notes on what changed while building it.

## Context

`cim` (github.com/analogdevicesinc/cim, Rust, v1.2.7) manages multi-repo workspaces.
Python projects use it today only by shelling out to a binary that each CI downloads
itself: `pyadi-dt` curls a pinned v1.2.4 release with a SHA-256 check
(`.github/scripts/install-adidt-venv.sh:54-78`) and builds argv by hand
(`.github/scripts/prepare_cim_kernel.py:63-118`); `datax-manifests` tests and the
`gr-adi` CI workflow do the same. Nothing can read a manifest from Python.

Goal: one pip-installable package that gives Python
1. a pinned `cim` (`pip install pyadi-cim==1.2.7` puts `cim` 1.2.7 in the venv),
2. cim commands as typed Python calls with structured errors,
3. manifests as Python data, resolved by cim's own Rust code.

Running commands in-process was explicitly **not** requested, so no upstream refactor.

### Facts that shape the design
- cim is one crate, `dsdk-cli`: `[[bin]] cim` plus an auto-detected lib `dsdk_cli`.
- The lib (`dsdk-cli/src/lib.rs`) exposes only building blocks: `config`, `workspace`,
  `manifest_index`, `overlay`, `host`, `git_operations`, ... Every command handler
  (`init_cmd.rs`, `update_cmd.rs`, `install_cmd.rs`, `makefile.rs`, ...) is bin-only,
  `pub(crate)`, with 40 `process::exit` calls. So commands must go through the binary.
- Config structs derive `Serialize + Deserialize + Clone` (YAML via `noyalib`), so a
  serde bridge to Python is cheap. Lib error types are mixed (`Box<dyn Error>`,
  `anyhow`, `String`, `io::Error`).
- `build.rs` embeds `GIT_HASH` from `git rev-parse` in the crate directory.
- `pycim` and `cim` are taken on PyPI (PyCIM, power-systems CIM). `pyadi-cim` is free.

## Approaches considered
- **A. Binary in wheel + hand-written Python manifest models.** Simplest build, but
  re-implements `extends`/overlay/variable logic in Python and drifts each cim release.
- **B. Binary in wheel + Rust extension over cim's lib for manifests. (chosen)**
  Same command API; manifest semantics come from the pinned cim source itself.
- **C. Upstream refactor so commands run in-process.** Not wanted; ~10k lines upstream.

## Decisions
Decided by the maintainer:
- Approach B.
- Distribution name **`pyadi-cim`**, import name **`adicim`**.
- **cim source: pin upstream `main` at `f9b3dac` now, move to the next upstream tag
  later.** Tag v1.2.7 lacks `manifest_index.rs` (added 4df670ca3), the
  `--manifest-path` flag (4b2a35609) and the fix for `cim init` exiting 0 on failure
  (7b0cbc9b9). The package is versioned **`1.2.8.dev0`** so it never claims to be
  release 1.2.7 (`cim --version` itself still prints `v1.2.7` plus commit `f9b3dacd`).
  The first non-dev release waits for upstream's next tag.

My calls (flagged for review):
- **Separate repo** cim vendored as
  a git submodule `vendor/cim` pinned to that commit. Binary and extension build from
  that one checkout, so they cannot disagree.
- **Same dependency versions for both artifacts**: the bin builds with cim's own
  `Cargo.lock` (`--locked`); pycim's `Cargo.lock` is seeded from `vendor/cim/Cargo.lock`
  so the extension parses YAML with the same `noyalib` (cim locks 0.0.11; a fresh
  resolve would pick 0.0.64).
- **sdist is best-effort**: it is published, but a build from sdist has no `.git`, so
  the embedded cim commit reads `unknown`. The "real commit" check applies to wheels.
- **Build backend: setuptools + setuptools-rust**, which builds a PyO3 extension
  (`[[tool.setuptools-rust.ext-modules]]`) and a Rust executable
  (`[[tool.setuptools-rust.bins]]`) in a single PEP 517 build. maturin cannot do both in
  one project without a pre-build step. Reviewed against setuptools-rust 1.14.0 source
  (not yet built): each entry runs its own `cargo --manifest-path`, the bin lands in
  `*.data/scripts/`, and the abi3 wheel tag comes from `[bdist_wheel]
  py_limited_api = cp310` in `setup.cfg`, not from the per-extension key.
- **Toolchain versions**: pyo3 0.30.x (`abi3-py310`, MSRV 1.85), pythonize 0.30,
  setuptools-rust 1.14, cibuildwheel 4.x (default manylinux_2_28).
- **`cim` installs into the venv `bin/`** (wheel scripts), like `ruff`. `pyadi-dt`'s
  existing `$VENV/bin/cim` usage keeps working unchanged.
- **abi3 wheels (`cp310-abi3`)**: one wheel per platform covers Python 3.10–3.14.
- **Platforms**: manylinux x86_64 + aarch64, macOS x86_64 + arm64, Windows x86_64
  (upstream's release targets). No musllinux, no armhf in v1.
- **Version tracks cim**: `1.2.8.devN` while pinned to `main`; from the next upstream
  tag on, version = cim version and wrapper-only fixes are `X.Y.Z.postN`.
- **No runtime Python dependencies**: stdlib dataclasses, not pydantic.
- **License Apache-2.0**, matching cim (the wheel redistributes its binary).
- **Typed commands in v1**: `init`, `makefile`, `update`, `foreach`, `add`,
  `list-targets`, `install {os-deps,pip,toolchains,tools}`. Everything else (`docs`,
  `docker`, `release`, `config`, `utils`, `bootstrap`) through a generic `run()`.

Non-goals for v1: in-process commands; upstream changes; migrating `pyadi-dt`
(follow-up PR once a release exists); creating the GitHub repo or publishing to PyPI
(outward-facing, needs an explicit go-ahead).

## Layout

```
pycim/
  pyproject.toml          setuptools + setuptools-rust, name pyadi-cim, requires-python >=3.10
  Cargo.toml              workspace: members ["native"], exclude ["vendor/cim"]
  native/Cargo.toml       crate adicim-native, cdylib; pyo3 (abi3-py310), pythonize,
                          noyalib, dsdk-cli = { path = "../vendor/cim/dsdk-cli" }
  native/src/lib.rs       PyO3 module adicim._native
  vendor/cim/             git submodule @ v1.2.7
  src/adicim/
    __init__.py           public API re-exports, __version__, CIM_VERSION
    errors.py             CimError > CimNotFoundError, CimCommandError, ManifestError
    _binary.py            find_cim_bin(), cim_version()
    _run.py               run(): argv -> subprocess, error mapping
    commands.py           init(), list_targets(), Workspace
    manifest.py           dataclasses + load/validate/dump wrappers
    _native.pyi, py.typed
  tests/                  unit/, native/, integration/, fixtures/
  .github/workflows/      ci.yml (lint+test), wheels.yml (cibuildwheel)
  docs/superpowers/specs/2026-12-01-pyadi-cim-design.md
  README.md, LICENSE, MANIFEST.in (graft vendor/cim, native)
```

## Python API

```python
import adicim

adicim.find_cim_bin()  # Path to the bundled binary
adicim.cim_version()  # CimVersion(version="1.2.7", sha256=..., commit=...)

ws = adicim.init(target="adi-linux", source=url, version=sha, workspace=path)
ws.makefile()
ws.make("sdk-build", jobs=8, KERNEL_PLATFORM="zynqmp")
ws.update()
ws.foreach("git status")
ws.install_pip(profile="dev")
ws.marker  # WorkspaceMarker dataclass
ws.manifest  # Manifest, extends resolved

adicim.list_targets(repo_path)  # local repo: via the Rust lib
adicim.list_targets(source=url)  # remote: `cim list-targets -f json`
m = adicim.load_manifest("targets/adi-linux/sdk.yml")
m.gits[0].commit
m.toolchains
m.variables
adicim.validate_manifest(path)  # dependency + clone-order checks
adicim.dump_manifest(m)  # YAML text, round-tripped through cim's schema
adicim.run("docs", "build", cwd=ws.path)  # escape hatch
```

**Commands (`_run.py`, `commands.py`)**
- Binary lookup order: explicit `cim=` argument, `ADICIM_CIM_BIN` env var, the scripts
  directory of the installed package (`sysconfig`), then `PATH`. `CimNotFoundError` otherwise.
- Always `stdin=DEVNULL`; pass `--yes` wherever the subcommand has it, so nothing prompts.
- `stdout=` / `stderr=` accept file objects like `subprocess` (default: inherit), plus
  `capture=True`. This covers `pyadi-dt`'s "send cim's stdout to stderr".
- Non-zero exit raises `CimCommandError(argv, returncode, stdout, stderr)`.
- Keyword arguments mirror the clap flags in `dsdk-cli/src/cli.rs`
  (`WorkspaceSelectionArgs`: `source, manifest_path, version, workspace, no_mirror,
  mirror, match, include_group, exclude_group, verbose, cert_validation`; init adds
  `force, install, full, no_sudo, symlink`). Group arguments accept a list and are
  joined with commas.
- `Workspace(path)` runs commands with `cwd=path`; `make()` runs `make` with
  `NAME=value` variables.

**Manifests (`native/src/lib.rs`, `manifest.py`)** — functions bound from `dsdk_cli`:

| Python | Rust (vendor/cim/dsdk-cli/src) |
|---|---|
| `load_manifest(path, resolve_extends=True)` | `workspace::load_config_with_extends` / `config::load_config` |
| `load_os_dependencies`, `load_python_dependencies` | `config::load_os_dependencies`, `config::load_python_dependencies` |
| `list_targets(repo)`, `resolve_manifest_path(repo, target, manifest_path=None)` | `manifest_index::discover_targets`, `resolve_manifest_path` |
| `validate_manifest` | `overlay::validate_dependencies` + `config::resolve_clone_order` |
| `clone_order(manifest)` | `config::resolve_clone_order` |
| `apply_overlay(base, derived, overlay=None)` | `overlay::apply_overlay(base, derived, &OverlayConfig)`; default is `derived.overlay` |
| `read_workspace_marker(path)` | `noyalib` into `workspace::WorkspaceMarker` |
| `dump_manifest(manifest)` | dict → `SdkConfig` (validates) → `noyalib::to_string` |
| `host_info()` | `host::detect_host_info` (`HostInfo` has no `Serialize`; mapped by hand) |

- Rust returns plain dicts through `pythonize`; `manifest.py` builds frozen dataclasses
  (`Manifest`, `GitRepo`, `Toolchain`, `CopyFile`, `InstallStep`, `Extends`,
  `WorkspaceMarker`, `DiscoveredTarget`, ...). Construction is **strict on unknown
  keys**, so a field added upstream fails loudly in CI at the next cim bump.
- All Rust errors map to `ManifestError`; file IO runs with the GIL released.
- `find_workspace_root(start)` is implemented in Python (the Rust one is cwd-only).

Known limits to document:
- `resolve_extends=True` resolves from `.cim/target-overlays/` beside the file, which
  exists only in an initialised workspace. A raw source-repo manifest with `extends:`
  loads unresolved (`resolve_extends=False`) or is merged manually with `apply_overlay`.
- cim's lib prints through `println!` when verbose, which bypasses `sys.stdout`.
  Verbose stays off in the extension.
- The lib API has no stability promise upstream; a cim bump can need small binding fixes.
- In a submodule `../.git` is a file, so cim's `build.rs` rerun trigger never matches and
  `dsdk-cli` recompiles on every build. Slow, not wrong.

## Implementation steps
Tests are written first for each step (superpowers:test-driven-development).

1. **Scaffold + packaging spike.** `git init`; add submodule at `f9b3dac`; minimal
   `pyproject.toml`, `setup.cfg` (`py_limited_api = cp310`), `Cargo.toml` (lock seeded
   from `vendor/cim/Cargo.lock`), a `_native` module exposing only `cim_lib_version()`.
   The bin entry uses `cargo-manifest-args = ["--locked"]`.
   Build a wheel and prove it contains both `adicim/_native.abi3.so` and
   `pyadi_cim-1.2.8.dev0.data/scripts/cim`. If `setuptools-rust` cannot place the bin from
   the vendored workspace, fall back to a small custom `build_py` step that runs
   `cargo build --locked --manifest-path vendor/cim/dsdk-cli/Cargo.toml --bin cim`.
   Write the design doc into `docs/superpowers/specs/`.
2. **Binary discovery + runner.** `errors.py`, `_binary.py`, `_run.py`; unit tests with a
   fake `cim` script asserting argv, cwd, env, error mapping.
3. **Typed commands + `Workspace`.** `commands.py`; argv unit tests per command, including
   the exact argv `pyadi-dt` uses today (`test/test_cim_kernel_preparation.py:93,107`).
4. **Native manifest bindings.** `native/src/lib.rs`, `manifest.py`, `_native.pyi`.
5. **Integration tests** against the real bundled binary, no network: build a fixture
   manifest repo in `tmp_path` (local git repos, `--no-mirror`), `init` → `makefile` →
   `ws.marker`, `ws.manifest`, `list_targets`.
6. **Drift guards.** A test that every flag the wrapper can emit appears in
   `cim <subcommand> --help`; a test that the pinned submodule commit, `CIM_COMMIT` in
   the package and the commit printed by `cim --version` agree, and that the package
   version is consistent with the cim version in `vendor/cim/dsdk-cli/Cargo.toml`.
7. **CI.** `ci.yml` (ruff, pytest, `cargo fmt`/`clippy` on `native/`); `wheels.yml`
   (cibuildwheel, the five platforms, checkout with `submodules: true`, wheel test =
   `cim --version` + pytest). `before-all`: install rustup (>= 1.85),
   `git config --global --add safe.directory '*'` and
   `git -C vendor/cim update-index --refresh`, so the embedded commit is neither
   `unknown` nor falsely `-dirty` after the tree is copied into the container.
   aws-lc-sys uses prebuilt NASM objects, so only a C compiler is needed (macOS unchecked).
   Written and linted locally; it first runs when the repo exists on GitHub.
8. **README** with install, API, limits, and a "replacing the curl install" section for
   `pyadi-dt` / `gr-adi`.

Commits are local and signed off (`git commit -s`); no remote exists yet, nothing is pushed.

## Verification
- `uv build --wheel` then `unzip -l dist/*.whl`: extension and `cim` script both present,
  tag `cp310-abi3-manylinux*`/`linux_x86_64`.
- Fresh venv: `pip install dist/*.whl`; `cim --version` prints `cim: v1.2.7` with commit
  `f9b3dacd` (not `unknown`, not `-dirty`); `python -c "import adicim; print(adicim.cim_version())"`.
- A deliberately failing `adicim.init(...)` (unknown target) raises `CimCommandError`.
- `pytest` (unit, native, integration) green on Python 3.10 and 3.14 via `uv run --python`.
- Real-manifest check: `adicim.load_manifest` and `list_targets` over every target in
  the `datax-manifests` targets (`adi-linux`, `hdl`, `hdl-boot`, `u-boot-xlnx`,
  `arm-trusted-firmware`) and `sdk-manager-manifests`, with no unknown-key failures.
- `pyadi-dt` parity (network, marked slow): `adicim.init(target="adi-linux",
  source="https://github.com/tfcollins/datax-manifests.git", version=<pinned SHA>,
  workspace=tmp)` then `ws.makefile()` produces the same workspace as the current
  `prepare_cim_kernel.py` calls. The kernel build itself is not run.
- Only Linux x86_64 is verified locally. macOS, Windows and aarch64 wheels stay
  unverified until the workflow runs on GitHub.

## Open after this plan
- Where the repo lives (analogdevicesinc vs personal) and PyPI trusted publishing.
- `pyadi-dt` follow-up: add a `cim` extra, drop the curl block, switch
  `prepare_cim_kernel.py` to `adicim`.
- Whether to offer the bindings upstream as `python/` in the cim repo later.

## As built

Decisions taken during implementation that differ from, or add to, the design above.

- `adicim.init()` requires `workspace=`. cim's default (`$HOME/dsdk-<target>`) depends
  on the user's cim config, so the returned `Workspace` could point at the wrong place.
- `adicim.list_targets(source=...)` returns target names; `list_target_versions()` was
  added for the `--target` form, whose JSON has a different shape.
- `dump_manifest` passes the manifest through cim's schema, drops unset fields and
  serialises with the YAML library cim uses. Serialising cim's struct directly writes
  `key: null` for every unset field.
- The `overlay:` section of a manifest stays a plain dict.
- `Workspace.add` re-reads `sdk.yml` after `cim add` and restores it if it no longer
  parses. cim f9b3dac runs the new entry into the following section when no blank line
  separates them.
- `Workspace.foreach` cannot raise for a command that fails in a repository: cim exits 0.
- A missing working directory is reported as such, not as a missing cim (the OS raises
  the same error for both).
- The extension records the cim version and commit it was compiled from
  (`adicim.CIM_VERSION`, `adicim.CIM_COMMIT`); a test compares them with the bundled
  executable and the pinned submodule.
- The layout tree above says the submodule is at v1.2.7; it is pinned to `f9b3dac`,
  as the Decisions section states.
- After review: the typed `Workspace` commands check for the `.workspace` marker (and,
  for `makefile` and `update`, that `sdk.yml` parses) before running, because cim exits 0
  for "Not in a workspace" and for an unparseable manifest. `Workspace.run` stays unchecked.
- After review: `Workspace.add` also requires the new repository to be in `gits` with the
  rest of the manifest unchanged, and refuses a name that already exists.
- After review: a cim found on `PATH` is used only if it reports the version and commit
  this package was built for. The bundled executable is located through the
  distribution's record of installed files.
- After review: `Workspace.make` takes `stdout`, `stderr`, `capture`, `check` and
  `timeout` as options; other keywords and the `variables` mapping are make variables.
- After review: the extension refuses a circular `extends:` chain before calling cim,
  which would otherwise recurse until the interpreter crashes.
- After review: a phase with dependencies and no commands is written as
  `{depends_on: [...]}`; cim reads `{commands: [], depends_on: [...]}` as no phase.
