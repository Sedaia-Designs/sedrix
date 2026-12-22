use sedrix_core::error::LoadError;
use sedrix_core::project::load_project;

#[test]
fn empty_directory_has_no_settings_file() {
    let dir = std::env::temp_dir().join("sedrix_empty_dir_test");
    std::fs::create_dir_all(&dir).unwrap();
    let err = load_project(Some(dir)).unwrap_err();
    assert!(matches!(err, LoadError::NoSettingsFile(_)));
}
