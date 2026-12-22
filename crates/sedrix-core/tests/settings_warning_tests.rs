use sedrix_core::project::load_project;
use sedrix_core::project::warning::SettingsWarning;

/// Loads a directory holding the given settings files and returns the warnings.
fn warnings_for(test: &str, files: &[(&str, &str)]) -> Vec<SettingsWarning> {
    let dir = std::env::temp_dir().join(format!("sedrix_warn_{test}_{}", std::process::id()));
    std::fs::create_dir_all(&dir).unwrap();
    for (name, contents) in files {
        std::fs::write(dir.join(name), contents).unwrap();
    }

    let result = load_project(Some(dir.clone()));
    let _ = std::fs::remove_dir_all(dir);
    result.unwrap().warnings
}

fn overridden(key: &str) -> SettingsWarning {
    SettingsWarning::Overridden { key: key.into() }
}

fn missing(key: &str) -> SettingsWarning {
    SettingsWarning::Missing { key: key.into() }
}

#[test]
fn keys_set_in_both_files_are_reported() {
    let warnings = warnings_for(
        "both",
        &[
            (
                "pyproject.toml",
                r#"
                [project]
                name = "demo"
                version = "1.0"

                [tool.sedrix]
                build-logic = "uv-logic"

                [tool.sedrix.daemon]
                enabled = false
                idle-timeout = 5
                "#,
            ),
            (
                "settings.sedrix.toml",
                "name = \"demo\"\n[cache]\nenabled = true\n[daemon]\nidle-timeout = 10",
            ),
        ],
    );

    // `name` counts even though the values match and pyproject sets it in `[project]`.
    assert_eq!(warnings.len(), 2, "{warnings:?}");
    assert!(warnings.contains(&overridden("name")));
    assert!(warnings.contains(&overridden("daemon.idle-timeout")));
}

#[test]
fn files_setting_different_keys_do_not_warn() {
    let warnings = warnings_for(
        "disjoint",
        &[
            (
                "pyproject.toml",
                "[project]\nname = \"demo\"\nversion = \"1.0\"",
            ),
            ("settings.sedrix.toml", "[daemon]\nidle-timeout = 10"),
        ],
    );
    assert_eq!(warnings, []);
}

#[test]
fn name_set_twice_within_pyproject_does_not_warn() {
    let warnings = warnings_for(
        "one_file",
        &[(
            "pyproject.toml",
            "[project]\nname = \"a\"\nversion = \"1.0\"\n[tool.sedrix]\nname = \"b\"",
        )],
    );
    assert_eq!(warnings, []);
}

#[test]
fn name_and_version_in_neither_file_are_reported() {
    let warnings = warnings_for(
        "missing",
        &[("pyproject.toml", ""), ("settings.sedrix.toml", "")],
    );
    assert_eq!(warnings, [missing("name"), missing("version")]);
}

#[test]
fn python_keys_are_reported_under_their_table() {
    let warnings = warnings_for(
        "python",
        &[
            (
                "pyproject.toml",
                r#"
                [project]
                name = "demo"
                version = "1.0"
                requires-python = ">=3.11"

                [project.scripts]
                demo = "demo:main"
                other = "demo:other"
                "#,
            ),
            (
                "settings.sedrix.toml",
                r#"
                [python]
                requires-python = ">=3.13"

                [python.scripts]
                demo = "sedrix:main"
                "#,
            ),
        ],
    );

    assert_eq!(warnings.len(), 2, "{warnings:?}");
    assert!(warnings.contains(&overridden("python.requires-python")));
    assert!(warnings.contains(&overridden("python.scripts.demo")));
}

#[test]
fn dynamic_version_is_not_missing() {
    for (test, file, contents) in [
        (
            "dynamic_uv",
            "pyproject.toml",
            "[project]\nname = \"demo\"\ndynamic = [\"version\"]",
        ),
        (
            "dynamic_sedrix",
            "settings.sedrix.toml",
            "name = \"demo\"\n[python]\ndynamic = [\"version\"]",
        ),
    ] {
        assert_eq!(warnings_for(test, &[(file, contents)]), []);
    }
}

#[test]
fn other_dynamic_keys_do_not_hide_a_missing_version() {
    let warnings = warnings_for(
        "dynamic_other",
        &[(
            "pyproject.toml",
            "[project]\nname = \"demo\"\ndynamic = [\"readme\"]",
        )],
    );
    assert_eq!(warnings, [missing("version")]);
}

#[test]
fn messages_name_the_key_and_the_winning_file() {
    assert_eq!(
        overridden("daemon.enabled").to_string(),
        "`daemon.enabled` is set in both settings.sedrix.toml and pyproject.toml; \
         using the value from settings.sedrix.toml"
    );
    assert_eq!(
        missing("name").to_string(),
        "the project does not set `name`"
    );
}
