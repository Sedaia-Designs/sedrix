//! Runs the `sedrix` binary, so each test can have its own working directory.

use std::fs;
use std::path::{Path, PathBuf};
use std::process::{Command, Output};

/// A temporary directory containing `packages/app`, removed when dropped.
struct TempBuild(PathBuf);

impl TempBuild {
    /// `root` and `app` are the `pyproject.toml` contents for the two directories.
    fn new(name: &str, root: &str, app: &str) -> Self {
        let dir = std::env::temp_dir().join(format!("sedrix_cli_{name}_{}", std::process::id()));
        let build = TempBuild(dir);
        fs::create_dir_all(build.app()).unwrap();
        fs::write(build.0.join("pyproject.toml"), root).unwrap();
        fs::write(build.app().join("pyproject.toml"), app).unwrap();
        build
    }

    fn app(&self) -> PathBuf {
        self.0.join("packages/app")
    }
}

impl Drop for TempBuild {
    fn drop(&mut self) {
        let _ = fs::remove_dir_all(&self.0);
    }
}

fn run_sedrix(dir: &Path, args: &[&str]) -> Output {
    Command::new(env!("CARGO_BIN_EXE_sedrix"))
        .args(args)
        .current_dir(dir)
        .output()
        .unwrap()
}

/// Checks that `output` is a success that loaded the project called `name`.
fn assert_loaded(output: &Output, name: &str) {
    let stdout = String::from_utf8_lossy(&output.stdout);
    assert!(output.status.success(), "{output:?}");
    assert!(
        stdout.lines().any(|l| l == format!("Name: {name}")),
        "{stdout}"
    );
}

const WORKSPACE: &str =
    "[project]\nname = \"root\"\n[tool.uv.workspace]\nmembers = [\"packages/*\"]";
const APP: &str = "[project]\nname = \"app\"";

#[test]
fn loads_the_build_root_from_a_member_directory() {
    let build = TempBuild::new("member", WORKSPACE, APP);
    assert_loaded(&run_sedrix(&build.app(), &[]), "root");
}

#[test]
fn explicit_project_is_not_searched_from() {
    let build = TempBuild::new("explicit", WORKSPACE, APP);
    assert_loaded(&run_sedrix(&build.app(), &["--project", "."]), "app");
}

#[test]
fn loads_a_plain_project_from_a_subdirectory() {
    let build = TempBuild::new("plain", "[project]\nname = \"root\"", APP);
    let src = build.app().join("src");
    fs::create_dir(&src).unwrap();

    assert_loaded(&run_sedrix(&build.app(), &[]), "app");
    assert_loaded(&run_sedrix(&src, &[]), "app");
}

#[test]
fn sedrix_settings_in_a_member_fail_and_name_both_paths() {
    let build = TempBuild::new("bad_member", WORKSPACE, "[tool.sedrix]");
    let output = run_sedrix(&build.app(), &[]);
    assert_eq!(output.status.code(), Some(1), "{output:?}");

    // The binary sees the resolved path if the temp directory is behind a symlink.
    let root = build.0.canonicalize().unwrap();
    let config = root.join("packages/app/pyproject.toml");
    let stderr = String::from_utf8_lossy(&output.stderr);
    assert!(stderr.contains(&config.display().to_string()), "{stderr}");
    assert!(
        stderr.trim_end().ends_with(&root.display().to_string()),
        "{stderr}"
    );
}
