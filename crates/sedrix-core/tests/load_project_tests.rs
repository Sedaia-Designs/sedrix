use sedrix_core::error::LoadError;
use sedrix_core::models::project::ProjectType;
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
        assert_eq!(project.project_type, ProjectType::Uv);
    }
    let _ = std::fs::remove_dir_all(&dir);
}
