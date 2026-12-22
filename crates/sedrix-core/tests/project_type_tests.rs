use sedrix_core::models::project::ProjectType;
use std::fs;
use std::path::Path;

/// Creates a fresh, unique temp directory for one test.
fn temp_dir(name: &str) -> std::path::PathBuf {
    let dir = std::env::temp_dir().join(format!("sedrix_{name}_{}", std::process::id()));
    let _ = fs::remove_dir_all(&dir);
    fs::create_dir_all(&dir).unwrap();
    dir
}

#[test]
fn settings_file_names_are_correct() {
    assert_eq!(ProjectType::Sedrix.settings_file(), "settings.sedrix.toml");
    assert_eq!(ProjectType::Uv.settings_file(), "pyproject.toml");
}

#[test]
fn from_file_name_recognises_settings_files() {
    assert_eq!(
        ProjectType::from_file_name(Path::new("a/b/settings.sedrix.toml")),
        Some(ProjectType::Sedrix)
    );
    assert_eq!(
        ProjectType::from_file_name(Path::new("pyproject.toml")),
        Some(ProjectType::Uv)
    );
}

#[test]
fn from_file_name_rejects_other_files() {
    assert_eq!(ProjectType::from_file_name(Path::new("Cargo.toml")), None);
    assert_eq!(
        ProjectType::from_file_name(Path::new("pyproject.toml.bak")),
        None
    );
    assert_eq!(ProjectType::from_file_name(Path::new("")), None);
}

#[test]
fn detect_finds_each_type() {
    let sedrix = temp_dir("detect_sedrix");
    fs::write(sedrix.join("settings.sedrix.toml"), "").unwrap();
    assert_eq!(ProjectType::detect(&sedrix), Some(ProjectType::Sedrix));

    let uv = temp_dir("detect_uv");
    fs::write(uv.join("pyproject.toml"), "").unwrap();
    assert_eq!(ProjectType::detect(&uv), Some(ProjectType::Uv));

    let _ = fs::remove_dir_all(sedrix);
    let _ = fs::remove_dir_all(uv);
}

#[test]
fn detect_prefers_sedrix_when_both_exist() {
    let dir = temp_dir("detect_both");
    fs::write(dir.join("settings.sedrix.toml"), "").unwrap();
    fs::write(dir.join("pyproject.toml"), "").unwrap();
    assert_eq!(ProjectType::detect(&dir), Some(ProjectType::Sedrix));
    let _ = fs::remove_dir_all(dir);
}

#[test]
fn detect_ignores_backup_files() {
    let dir = temp_dir("detect_bak");
    fs::write(dir.join("pyproject.toml.bak"), "").unwrap();
    assert_eq!(ProjectType::detect(&dir), None);
    let _ = fs::remove_dir_all(dir);
}
