use sedrix_core::error::LoadError;
use sedrix_core::project::discovery::{discover_project_root, is_project_root};
use std::path::{Path, PathBuf};

/// Runs `is_project_root` on a `pyproject.toml` with the given contents.
fn check_pyproject(name: &str, contents: &str) -> Result<bool, LoadError> {
    let dir = std::env::temp_dir().join(format!("sedrix_root_{name}_{}", std::process::id()));
    std::fs::create_dir_all(&dir).unwrap();
    let file = dir.join("pyproject.toml");
    std::fs::write(&file, contents).unwrap();

    let result = is_project_root(&file);
    let _ = std::fs::remove_dir_all(dir);
    result
}

#[test]
fn sedrix_settings_file_is_a_root() {
    assert!(is_project_root(Path::new("settings.sedrix.toml")).unwrap());
}

#[test]
fn pyproject_with_workspace_is_a_root() {
    assert!(check_pyproject("workspace", "[tool.uv.workspace]\nmembers = [\"a\"]").unwrap());
}

#[test]
fn pyproject_with_sedrix_table_is_a_root() {
    assert!(check_pyproject("sedrix", "[tool.sedrix]").unwrap());
}

#[test]
fn plain_pyproject_is_not_a_root() {
    assert!(!check_pyproject("plain", "[project]\nname = \"demo\"").unwrap());
}

#[test]
fn other_files_are_not_roots() {
    assert!(!is_project_root(Path::new("Cargo.toml")).unwrap());
    assert!(!is_project_root(Path::new("..")).unwrap());
}

#[test]
fn unreadable_or_invalid_pyproject_is_an_error() {
    let missing = Path::new("does/not/exist/pyproject.toml");
    let err = is_project_root(missing).unwrap_err();
    assert!(err.to_string().contains(&missing.display().to_string()));
    assert!(matches!(err, LoadError::Io { path, .. } if path == missing));

    let err = check_pyproject("invalid", "not toml").unwrap_err();
    assert!(matches!(err, LoadError::Parse { .. }));
}

/// A temporary directory tree, removed when dropped so failed tests clean up too.
struct TempTree(PathBuf);

impl TempTree {
    fn new(name: &str) -> Self {
        let dir =
            std::env::temp_dir().join(format!("sedrix_discover_{name}_{}", std::process::id()));
        std::fs::create_dir_all(&dir).unwrap();
        // The temp directory can be behind a symlink, which `current_dir` resolves.
        TempTree(dir.canonicalize().unwrap())
    }

    /// Creates the directory `path` and its parents, returning its full path.
    fn dir(&self, path: &str) -> PathBuf {
        let dir = self.0.join(path);
        std::fs::create_dir_all(&dir).unwrap();
        dir
    }

    /// Writes the file `path`, creating its parent directories.
    fn file(&self, path: &str, contents: &str) {
        let file = self.0.join(path);
        std::fs::create_dir_all(file.parent().unwrap()).unwrap();
        std::fs::write(file, contents).unwrap();
    }
}

impl Drop for TempTree {
    fn drop(&mut self) {
        let _ = std::fs::remove_dir_all(&self.0);
    }
}

#[test]
fn discovers_root_in_the_starting_directory() {
    let tree = TempTree::new("start");
    tree.file("settings.sedrix.toml", "");

    let found = discover_project_root(Some(&tree.0)).unwrap();
    assert_eq!(found, Some(tree.0.clone()));
}

#[test]
fn discovers_root_above_the_starting_directory() {
    let tree = TempTree::new("above");
    tree.file("settings.sedrix.toml", "");
    let start = tree.dir("packages/app/src");

    let found = discover_project_root(Some(&start)).unwrap();
    assert_eq!(found, Some(tree.0.clone()));
}

#[test]
fn discovery_passes_over_workspace_members() {
    let tree = TempTree::new("member");
    tree.file(
        "pyproject.toml",
        "[tool.uv.workspace]\nmembers = [\"packages/*\"]",
    );
    tree.file("packages/app/pyproject.toml", "[project]\nname = \"app\"");

    let found = discover_project_root(Some(&tree.0.join("packages/app"))).unwrap();
    assert_eq!(found, Some(tree.0.clone()));
}

#[test]
fn discovery_stops_at_the_nearest_root() {
    let tree = TempTree::new("nearest");
    tree.file("settings.sedrix.toml", "");
    tree.file("inner/pyproject.toml", "[tool.sedrix]");
    let start = tree.dir("inner/src");

    let found = discover_project_root(Some(&start)).unwrap();
    assert_eq!(found, Some(tree.0.join("inner")));
}

/// Assumes no directory above the system's temporary directory has a settings file.
#[test]
fn discovery_finds_nothing_without_settings_files() {
    let tree = TempTree::new("none");
    let start = tree.dir("src");

    assert_eq!(discover_project_root(Some(&start)).unwrap(), None);
}

#[test]
fn discovers_a_plain_project_from_a_subdirectory() {
    let tree = TempTree::new("plain");
    tree.file("pyproject.toml", "[project]\nname = \"demo\"");
    let start = tree.dir("src/demo");

    let found = discover_project_root(Some(&start)).unwrap();
    assert_eq!(found, Some(tree.0.clone()));
}

#[test]
fn discovery_reports_an_invalid_pyproject_below_the_root() {
    let tree = TempTree::new("invalid");
    tree.file("settings.sedrix.toml", "");
    tree.file("inner/pyproject.toml", "not toml");

    let err = discover_project_root(Some(&tree.0.join("inner"))).unwrap_err();
    let invalid = tree.0.join("inner/pyproject.toml");
    assert!(err.to_string().contains(&invalid.display().to_string()));
    assert!(matches!(err, LoadError::Parse { path, .. } if path == invalid));
}

/// The working directory is shared by every test in this file, so only this test may
/// change it, and no other test may depend on it.
#[test]
fn discovery_resolves_against_the_working_directory() {
    let tree = TempTree::new("cwd");
    tree.file("settings.sedrix.toml", "");
    let start = tree.dir("packages/app");

    let original = std::env::current_dir().unwrap();
    std::env::set_current_dir(start).unwrap();
    let from_default = discover_project_root(None);
    let from_relative = discover_project_root(Some(Path::new(".")));
    std::env::set_current_dir(original).unwrap();

    assert_eq!(from_default.unwrap(), Some(tree.0.clone()));
    assert_eq!(from_relative.unwrap(), Some(tree.0.clone()));
}
