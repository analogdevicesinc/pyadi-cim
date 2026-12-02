//! Records which cim source the extension is built from, so Python can check
//! that the extension and the bundled `cim` binary come from the same checkout.

use std::path::Path;
use std::process::Command;

fn main() {
    let cim_dir = Path::new(env!("CARGO_MANIFEST_DIR")).join("../vendor/cim");
    let cargo_toml = cim_dir.join("dsdk-cli/Cargo.toml");
    println!("cargo:rerun-if-changed={}", cargo_toml.display());

    let manifest = std::fs::read_to_string(&cargo_toml).expect("vendor/cim submodule is missing");
    let version = manifest
        .lines()
        .find_map(|l| l.strip_prefix("version = "))
        .map(|v| v.trim().trim_matches('"').to_string())
        .expect("no version in dsdk-cli/Cargo.toml");
    println!("cargo:rustc-env=CIM_LIB_VERSION={version}");

    let commit = Command::new("git")
        .args(["rev-parse", "--short=8", "HEAD"])
        .current_dir(&cim_dir)
        .output()
        .ok()
        .filter(|o| o.status.success())
        .and_then(|o| String::from_utf8(o.stdout).ok())
        .map(|s| s.trim().to_string())
        .unwrap_or_else(|| "unknown".to_string());
    println!("cargo:rustc-env=CIM_LIB_COMMIT={commit}");
}
