use sedrix_core::error::LoadError;
use sedrix_core::models::project::ProjectType;
use sedrix_core::project::settings::load_project;
use std::path::Path;

#[test]
fn missing_file_is_io_error() {
    let err = load_project(Path::new("does/not/exist.toml"), ProjectType::Sedrix).unwrap_err();
    assert!(matches!(err, LoadError::Io(_)));
}

#[test]
fn invalid_toml_is_parse_error() {
    let path = std::env::temp_dir().join("sedrix_invalid_settings_test.toml");
    std::fs::write(&path, "name = = nope").unwrap();
    let err = load_project(&path, ProjectType::Sedrix).unwrap_err();
    let _ = std::fs::remove_file(&path);
    assert!(matches!(err, LoadError::Parse(_)));
}
