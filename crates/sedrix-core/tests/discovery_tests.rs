use sedrix_core::error::LoadError;
use sedrix_core::project::discovery::discover_project_root;
use std::path::{Path, PathBuf};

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

/// Checks whether a project at `member` belongs to a workspace with these lists, written as TOML.
fn is_member(name: &str, members: &str, exclude: &str, member: &str) -> bool {
    let tree = TempTree::new(name);
    tree.file(
        "pyproject.toml",
        &format!("[tool.uv.workspace]\nmembers = {members}\nexclude = {exclude}"),
    );
    tree.file(&format!("{member}/pyproject.toml"), "");

    let project = tree.0.join(member);
    let found = discover_project_root(Some(&project)).unwrap().unwrap();
    assert!(found == tree.0 || found == project, "{found:?}");
    found == tree.0
}

#[test]
fn unlisted_projects_are_their_own_root() {
    assert!(!is_member("unlisted", r#"["packages/*"]"#, "[]", "other"));
    assert!(!is_member("no_members", "[]", "[]", "packages/app"));
}

#[test]
fn excluded_projects_are_their_own_root() {
    let exclude = r#"["packages/app"]"#;
    assert!(!is_member(
        "excluded",
        r#"["packages/*"]"#,
        exclude,
        "packages/app"
    ));
    assert!(is_member(
        "kept",
        r#"["packages/*"]"#,
        exclude,
        "packages/other"
    ));
}

/// These match what uv 0.11.7 does.
#[test]
fn workspace_globs_match_as_in_uv() {
    // `*` stays within one level in `members`, but not in `exclude`.
    assert!(!is_member(
        "star",
        r#"["packages/*"]"#,
        "[]",
        "packages/a/b"
    ));
    assert!(is_member(
        "star_star",
        r#"["packages/**"]"#,
        "[]",
        "packages/a/b"
    ));
    assert!(!is_member(
        "ex_star",
        r#"["**"]"#,
        r#"["packages/*"]"#,
        "packages/a/b"
    ));
    // Excluding a directory by name keeps the ones below it.
    assert!(is_member(
        "ex_name",
        r#"["packages/**"]"#,
        r#"["packages/a"]"#,
        "packages/a/b"
    ));

    assert!(is_member(
        "dot",
        r#"["./packages/*"]"#,
        "[]",
        "packages/app"
    ));
    assert!(is_member(
        "slash",
        r#"["packages/app/"]"#,
        "[]",
        "packages/app"
    ));
    assert!(is_member(
        "dot_dot",
        r#"["x/../packages/*"]"#,
        "[]",
        "packages/app"
    ));
    assert!(is_member("hidden", r#"["*"]"#, "[]", ".hidden"));
    assert!(!is_member(
        "ex_dot",
        r#"["packages/*"]"#,
        r#"["./packages/app/"]"#,
        "packages/app"
    ));
}

#[test]
fn invalid_workspace_globs_are_errors() {
    for list in ["members", "exclude"] {
        let tree = TempTree::new(&format!("glob_{list}"));
        let contents = format!("[tool.uv.workspace]\n{list} = [\"pack[ages\"]");
        tree.file("pyproject.toml", &contents);
        tree.file("app/pyproject.toml", "");

        let err = discover_project_root(Some(&tree.0.join("app"))).unwrap_err();
        let config = tree.0.join("pyproject.toml");
        assert!(err.to_string().contains(&config.display().to_string()));
        assert!(
            matches!(err, LoadError::InvalidGlob { path, glob, .. } if path == config && glob == "pack[ages")
        );
    }
}

#[test]
fn discovery_picks_the_highest_workspace_listing_the_project() {
    let tree = TempTree::new("highest");
    tree.file("pyproject.toml", "[tool.uv.workspace]\nmembers = [\"a/b\"]");
    tree.file("a/pyproject.toml", "[tool.uv.workspace]\nmembers = [\"b\"]");
    tree.file("a/b/pyproject.toml", "");

    let found = discover_project_root(Some(&tree.0.join("a/b"))).unwrap();
    assert_eq!(found, Some(tree.0.clone()));
}

#[test]
fn sedrix_settings_in_a_member_are_an_error() {
    for (name, file, contents) in [
        ("member_table", "pyproject.toml", "[tool.sedrix]"),
        ("member_file", "settings.sedrix.toml", ""),
    ] {
        let tree = TempTree::new(name);
        tree.file("pyproject.toml", "[tool.uv.workspace]\nmembers = [\"app\"]");
        tree.file("app/pyproject.toml", "");
        tree.file(&format!("app/{file}"), contents);
        let start = tree.dir("app/src");

        let err = discover_project_root(Some(&start)).unwrap_err();
        let config = tree.0.join("app").join(file);
        assert!(err.to_string().contains(&config.display().to_string()));
        assert!(
            matches!(err, LoadError::SettingsInMember { path, root } if path == config && root == tree.0)
        );
    }
}

#[test]
fn sedrix_settings_are_allowed_outside_the_workspace() {
    let tree = TempTree::new("excluded_settings");
    tree.file(
        "pyproject.toml",
        "[tool.uv.workspace]\nmembers = [\"*\"]\nexclude = [\"app\"]",
    );
    tree.file("app/pyproject.toml", "[tool.sedrix]");

    let found = discover_project_root(Some(&tree.0.join("app"))).unwrap();
    assert_eq!(found, Some(tree.0.join("app")));
}

#[test]
fn nested_workspaces_are_an_error() {
    let tree = TempTree::new("nested");
    tree.file("pyproject.toml", "[tool.uv.workspace]\nmembers = [\"a\"]");
    tree.file("a/pyproject.toml", "[tool.uv.workspace]\nmembers = [\"b\"]");
    tree.file("a/b/pyproject.toml", "");

    // From the nested root, and from a member that only the nested root lists.
    for start in ["a", "a/b"] {
        let err = discover_project_root(Some(&tree.0.join(start))).unwrap_err();
        let config = tree.0.join("a/pyproject.toml");
        assert!(
            matches!(err, LoadError::NestedWorkspace { path, root } if path == config && root == tree.0)
        );
    }
}

#[test]
fn projects_below_a_standalone_root_are_their_own_root() {
    let tree = TempTree::new("standalone");
    tree.file("settings.sedrix.toml", "");
    tree.file("inner/pyproject.toml", "");
    let start = tree.dir("inner/src");

    let found = discover_project_root(Some(&start)).unwrap();
    assert_eq!(found, Some(tree.0.join("inner")));
}

#[test]
fn discovery_reports_an_invalid_pyproject_above_the_project() {
    let tree = TempTree::new("invalid_above");
    tree.file("pyproject.toml", "not toml");
    tree.file("inner/pyproject.toml", "[tool.sedrix]");

    let err = discover_project_root(Some(&tree.0.join("inner"))).unwrap_err();
    let invalid = tree.0.join("pyproject.toml");
    assert!(matches!(err, LoadError::Parse { path, .. } if path == invalid));
}

#[test]
fn discovery_resolves_parent_components() {
    let tree = TempTree::new("dot_dot_start");
    tree.file("pyproject.toml", "[tool.uv.workspace]\nmembers = [\"app\"]");
    tree.file("app/pyproject.toml", "");
    tree.dir("other");

    let found = discover_project_root(Some(&tree.0.join("other/../app"))).unwrap();
    assert_eq!(found, Some(tree.0.clone()));
}

#[test]
fn discovery_reports_a_missing_starting_directory() {
    let missing = Path::new("does/not/exist");
    let err = discover_project_root(Some(missing)).unwrap_err();
    assert!(matches!(err, LoadError::Io { path, .. } if path == missing));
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
