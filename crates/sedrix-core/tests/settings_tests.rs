use sedrix_core::error::LoadError;
use sedrix_core::models::project::ProjectType;
use sedrix_core::project::load_project;
use sedrix_core::project::settings::parse_settings;
use std::fs;

/// Writes `contents` to `file_name` in a fresh temp directory, then loads that file.
fn load_file(test: &str, file_name: &str, contents: &str) -> LoadError {
    let dir = std::env::temp_dir().join(format!("sedrix_{test}_{}", std::process::id()));
    fs::create_dir_all(&dir).unwrap();
    let path = dir.join(file_name);
    fs::write(&path, contents).unwrap();
    let result = load_project(Some(path));
    let _ = fs::remove_dir_all(dir);
    result.unwrap_err()
}

#[test]
fn invalid_toml_is_parse_error() {
    let err = load_file("invalid_toml", "settings.sedrix.toml", "name = = nope");
    assert!(matches!(err, LoadError::Parse(_)));
}

#[test]
fn unknown_file_name_is_unsupported() {
    let err = load_file("unsupported", "Cargo.toml", "");
    assert!(matches!(err, LoadError::UnsupportedFile(_)));
}

#[test]
fn sedrix_settings_are_read_from_the_root() {
    let settings = parse_settings("name = \"demo\"", ProjectType::Sedrix).unwrap();

    assert_eq!(settings.name.as_deref(), Some("demo"));
    assert_eq!(settings.build_logic, "build-logic");
}

#[test]
fn uv_settings_fill_gaps_from_project_table() {
    let settings = parse_settings(
        r#"
        [project]
        name = "demo"
        description = "from project"
        version = "4.0.0"

        [tool.sedrix]
        description = "from sedrix"
        "#,
        ProjectType::Uv,
    )
    .unwrap();

    assert_eq!(settings.name.as_deref(), Some("demo"));
    assert_eq!(settings.description.as_deref(), Some("from sedrix"));
    assert_eq!(settings.version, None);
    assert_eq!(settings.build_logic, "build-logic");
}

#[test]
fn invalid_toml_is_rejected_for_every_type() {
    for project_type in ProjectType::ALL {
        assert!(parse_settings("[project", project_type).is_err());
    }
}
