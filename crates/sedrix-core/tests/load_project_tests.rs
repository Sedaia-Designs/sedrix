use sedrix_core::error::LoadError;
use sedrix_core::project::load_project;

#[test]
fn empty_directory_has_no_settings_file() {
    let dir = std::env::temp_dir().join("sedrix_empty_dir_test");
    std::fs::create_dir_all(&dir).unwrap();
    let err = load_project(Some(dir)).unwrap_err();
    assert!(matches!(err, LoadError::NoSettingsFile(_)));
}

#[test]
fn pyproject_is_read_with_the_uv_parser() {
    let dir = std::env::temp_dir().join("sedrix_uv_load_test");
    std::fs::create_dir_all(&dir).unwrap();
    let file = dir.join("pyproject.toml");
    std::fs::write(&file, "[project]\nname = \"demo\"").unwrap();

    // Both the directory and the file itself should select the uv parser.
    for path in [dir.clone(), file] {
        let project = load_project(Some(path)).unwrap();
        assert_eq!(project.name.as_deref(), Some("demo"));
    }
    let _ = std::fs::remove_dir_all(&dir);
}

#[test]
fn missing_path_has_no_settings_file() {
    let err = load_project(Some("does/not/exist".into())).unwrap_err();
    assert!(matches!(err, LoadError::NoSettingsFile(_)));
}

#[test]
fn sedrix_file_takes_precedence_over_pyproject() {
    let dir = std::env::temp_dir().join(format!("sedrix_combine_test_{}", std::process::id()));
    std::fs::create_dir_all(&dir).unwrap();
    std::fs::write(
        dir.join("pyproject.toml"),
        r#"
        [project]
        name = "from-project"
        description = "from project"

        [tool.sedrix]
        build-logic = "uv-logic"

        [tool.sedrix.daemon]
        enabled = false
        idle-timeout = 5
        "#,
    )
    .unwrap();
    std::fs::write(
        dir.join("settings.sedrix.toml"),
        "name = \"from-sedrix\"\n[daemon]\nidle-timeout = 10",
    )
    .unwrap();

    let project = load_project(Some(dir.clone())).unwrap();
    let _ = std::fs::remove_dir_all(dir);

    assert_eq!(project.name.as_deref(), Some("from-sedrix"));
    assert_eq!(project.description.as_deref(), Some("from project"));
    assert_eq!(project.build_logic, "uv-logic");
    assert!(!project.daemon.enabled);
    assert_eq!(project.daemon.idle_timeout, 10);
}
