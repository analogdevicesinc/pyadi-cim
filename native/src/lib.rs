//! PyO3 bindings over cim's `dsdk_cli` library.
//!
//! Everything here is a thin bridge: Python passes paths and plain
//! dict/list data, cim's own code does the work, and results come back as
//! plain dict/list data (via serde). The typed Python layer lives in
//! `adicim/manifest.py`.

use std::path::{Path, PathBuf};

use dsdk_cli::config::{self, SdkConfig};
use dsdk_cli::manifest_index::{self, ManifestSelection};
use dsdk_cli::overlay::{self, OverlayConfig};
use dsdk_cli::workspace::{self, WorkspaceMarker};
use pyo3::create_exception;
use pyo3::exceptions::PyException;
use pyo3::prelude::*;
use pythonize::{depythonize, pythonize};

create_exception!(
    _native,
    NativeError,
    PyException,
    "Raised when cim's library rejects a file or a piece of data."
);

fn err(message: impl std::fmt::Display) -> PyErr {
    NativeError::new_err(message.to_string())
}

fn to_py<'py, T: serde::Serialize>(py: Python<'py>, value: &T) -> PyResult<Bound<'py, PyAny>> {
    pythonize(py, value).map_err(|e| err(format!("cannot convert cim data to Python: {e}")))
}

fn config_from_py(what: &str, obj: &Bound<'_, PyAny>) -> PyResult<SdkConfig> {
    depythonize(obj).map_err(|e| err(format!("invalid {what}: {e}")))
}

fn path_string(path: &Path) -> String {
    path.to_string_lossy().into_owned()
}

/// Version of the cim library this extension was compiled against.
#[pyfunction]
fn cim_lib_version() -> &'static str {
    env!("CIM_LIB_VERSION")
}

/// Short commit of the cim source this extension was compiled against.
#[pyfunction]
fn cim_lib_commit() -> &'static str {
    env!("CIM_LIB_COMMIT")
}

/// Refuse an `extends:` chain that loops back on itself.
///
/// cim follows the chain recursively with no cycle check, so a loop would
/// overflow the stack and take the Python interpreter down with it.
fn check_extends_chain(path: &Path) -> Result<(), String> {
    let overlays = path
        .parent()
        .unwrap_or_else(|| Path::new("."))
        .join(workspace::OVERLAYS_DIR);
    let mut current = config::load_config(path).map_err(|e| e.to_string())?;
    let mut seen: Vec<String> = Vec::new();
    while let Some(extends) = current.extends.take() {
        if seen.contains(&extends.target) {
            seen.push(extends.target);
            return Err(format!(
                "circular extends chain in {}: {}",
                path.display(),
                seen.join(" -> ")
            ));
        }
        let base = overlays.join(format!("{}-{}", extends.target, workspace::SDK_CONFIG_FILE));
        seen.push(extends.target);
        if !base.exists() {
            return Ok(()); // cim reports the missing base itself
        }
        current = config::load_config(&base).map_err(|e| e.to_string())?;
    }
    Ok(())
}

/// Load an `sdk.yml`. With `resolve_extends`, an `extends:` chain is merged
/// from the `.cim/target-overlays/` directory beside the file.
#[pyfunction]
fn load_config<'py>(
    py: Python<'py>,
    path: PathBuf,
    resolve_extends: bool,
) -> PyResult<Bound<'py, PyAny>> {
    let loaded = py
        .detach(|| {
            if resolve_extends {
                check_extends_chain(&path)?;
                workspace::load_config_with_extends(&path).map_err(|e| e.to_string())
            } else {
                config::load_config(&path).map_err(|e| e.to_string())
            }
        })
        .map_err(err)?;
    to_py(py, &loaded)
}

/// Load an `os-dependencies.yml`.
#[pyfunction]
fn load_os_dependencies<'py>(py: Python<'py>, path: PathBuf) -> PyResult<Bound<'py, PyAny>> {
    let loaded = py
        .detach(|| config::load_os_dependencies(&path).map_err(|e| e.to_string()))
        .map_err(err)?;
    to_py(py, &loaded)
}

/// Load a `python-dependencies.yml`.
#[pyfunction]
fn load_python_dependencies<'py>(py: Python<'py>, path: PathBuf) -> PyResult<Bound<'py, PyAny>> {
    let loaded = py
        .detach(|| config::load_python_dependencies(&path).map_err(|e| e.to_string()))
        .map_err(err)?;
    to_py(py, &loaded)
}

/// List the targets a manifest source repository exposes, as
/// `(name, repository-relative manifest path)` pairs.
#[pyfunction]
fn discover_targets(py: Python<'_>, repo: PathBuf) -> PyResult<Vec<(String, String)>> {
    let targets = py
        .detach(|| manifest_index::discover_targets(&repo).map_err(|e| format!("{e:#}")))
        .map_err(err)?;
    Ok(targets
        .into_iter()
        .map(|t| (t.name, path_string(&t.manifest_path)))
        .collect())
}

/// Repository-relative path of the `sdk.yml` that `target` selects.
#[pyfunction]
#[pyo3(signature = (repo, target, manifest_path=None))]
fn resolve_manifest_path(
    py: Python<'_>,
    repo: PathBuf,
    target: String,
    manifest_path: Option<PathBuf>,
) -> PyResult<String> {
    py.detach(|| {
        let selection = ManifestSelection::from_override(manifest_path.as_deref());
        manifest_index::resolve_manifest_path(&repo, &target, selection)
            .map(|p| path_string(&p))
            .map_err(|e| format!("{e:#}"))
    })
    .map_err(err)
}

/// Check that every dependency reference in a manifest resolves and that the
/// repository clone order has no cycles.
#[pyfunction]
fn validate_config(config: &Bound<'_, PyAny>) -> PyResult<()> {
    let config = config_from_py("manifest", config)?;
    overlay::validate_dependencies(&config).map_err(err)?;
    config::resolve_clone_order(&config.gits).map_err(err)?;
    Ok(())
}

/// Repository names grouped into tiers: every tier can be cloned in parallel
/// once the tiers before it are done.
#[pyfunction]
fn clone_order(config: &Bound<'_, PyAny>) -> PyResult<Vec<Vec<String>>> {
    let config = config_from_py("manifest", config)?;
    let tiers = config::resolve_clone_order(&config.gits).map_err(err)?;
    Ok(tiers
        .into_iter()
        .map(|tier| tier.into_iter().map(|g| g.name).collect())
        .collect())
}

/// Merge `derived` over `base` with cim's overlay engine. `overlay` defaults
/// to the `overlay:` section of `derived`.
#[pyfunction]
#[pyo3(signature = (base, derived, overlay=None))]
fn apply_overlay<'py>(
    py: Python<'py>,
    base: &Bound<'py, PyAny>,
    derived: &Bound<'py, PyAny>,
    overlay: Option<&Bound<'py, PyAny>>,
) -> PyResult<Bound<'py, PyAny>> {
    let base = config_from_py("base manifest", base)?;
    let derived = config_from_py("derived manifest", derived)?;
    let overlay_config: OverlayConfig = match overlay {
        Some(obj) => depythonize(obj).map_err(|e| err(format!("invalid overlay: {e}")))?,
        None => derived.overlay.clone().unwrap_or_default(),
    };
    let merged = overlay::apply_overlay(base, derived, &overlay_config).map_err(err)?;
    to_py(py, &merged)
}

/// Read a `.workspace` marker file.
#[pyfunction]
fn read_workspace_marker<'py>(py: Python<'py>, path: PathBuf) -> PyResult<Bound<'py, PyAny>> {
    let marker = py
        .detach(|| -> Result<WorkspaceMarker, String> {
            let content = std::fs::read_to_string(&path)
                .map_err(|e| format!("Cannot read workspace marker {}: {e}", path.display()))?;
            noyalib::from_str(&content)
                .map_err(|e| format!("Invalid workspace marker {}: {e}", path.display()))
        })
        .map_err(err)?;
    to_py(py, &marker)
}

/// Round-trip a manifest through cim's schema: checks every field and
/// expands shorthand forms into the canonical shape.
#[pyfunction]
fn normalize_config<'py>(
    py: Python<'py>,
    config: &Bound<'py, PyAny>,
) -> PyResult<Bound<'py, PyAny>> {
    let config = config_from_py("manifest", config)?;
    to_py(py, &config)
}

/// Serialise plain data (dicts, lists, strings, numbers, booleans) to YAML
/// text with the YAML library cim itself uses.
#[pyfunction]
fn dump_yaml(data: &Bound<'_, PyAny>) -> PyResult<String> {
    let value: noyalib::Value =
        depythonize(data).map_err(|e| err(format!("cannot convert data to YAML: {e}")))?;
    noyalib::to_string(&value).map_err(|e| err(format!("cannot serialise YAML: {e}")))
}

/// `(os, arch)` as cim detects them for host filtering.
#[pyfunction]
fn host_info() -> (String, String) {
    let info = dsdk_cli::host::detect_host_info();
    (info.os, info.arch)
}

#[pymodule]
fn _native(m: &Bound<'_, PyModule>) -> PyResult<()> {
    m.add("NativeError", m.py().get_type::<NativeError>())?;
    m.add("SDK_CONFIG_FILE", workspace::SDK_CONFIG_FILE)?;
    m.add("OS_DEPS_FILE", workspace::OS_DEPS_FILE)?;
    m.add("PYTHON_DEPS_FILE", workspace::PYTHON_DEPS_FILE)?;
    m.add("WORKSPACE_MARKER_FILE", workspace::WORKSPACE_MARKER_FILE)?;
    m.add("OVERLAYS_DIR", workspace::OVERLAYS_DIR)?;
    m.add("PROJECT_CONFIG_FILE", manifest_index::PROJECT_CONFIG_FILE)?;
    m.add_function(wrap_pyfunction!(cim_lib_version, m)?)?;
    m.add_function(wrap_pyfunction!(cim_lib_commit, m)?)?;
    m.add_function(wrap_pyfunction!(load_config, m)?)?;
    m.add_function(wrap_pyfunction!(load_os_dependencies, m)?)?;
    m.add_function(wrap_pyfunction!(load_python_dependencies, m)?)?;
    m.add_function(wrap_pyfunction!(discover_targets, m)?)?;
    m.add_function(wrap_pyfunction!(resolve_manifest_path, m)?)?;
    m.add_function(wrap_pyfunction!(validate_config, m)?)?;
    m.add_function(wrap_pyfunction!(clone_order, m)?)?;
    m.add_function(wrap_pyfunction!(apply_overlay, m)?)?;
    m.add_function(wrap_pyfunction!(read_workspace_marker, m)?)?;
    m.add_function(wrap_pyfunction!(normalize_config, m)?)?;
    m.add_function(wrap_pyfunction!(dump_yaml, m)?)?;
    m.add_function(wrap_pyfunction!(host_info, m)?)?;
    Ok(())
}
