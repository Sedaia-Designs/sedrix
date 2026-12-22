use sedrix_core::error::LoadError;
use sedrix_core::models::child_projects::{Include, SedrixChild};
use sedrix_core::models::shared::{License, ProjectType, Readme};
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
    assert!(matches!(err, LoadError::Parse { .. }));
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
        requires-python = ">=3.11"
        classifiers = ["Programming Language :: Python :: 3"]
        dynamic = ["readme"]

        [project.scripts]
        demo = "demo:main"

        [tool.sedrix]
        description = "from sedrix"
        "#,
        ProjectType::Uv,
    )
    .unwrap();

    assert_eq!(settings.name.as_deref(), Some("demo"));
    assert_eq!(settings.description.as_deref(), Some("from sedrix"));
    assert_eq!(settings.version.as_deref(), Some("4.0.0"));
    assert_eq!(settings.python.requires_python.as_deref(), Some(">=3.11"));
    assert_eq!(settings.python.classifiers.unwrap().len(), 1);
    assert_eq!(settings.python.scripts.unwrap()["demo"], "demo:main");
    assert_eq!(settings.python.dynamic.unwrap(), ["readme"]);
    assert_eq!(settings.build_logic, "build-logic");
}

#[test]
fn readme_and_license_accept_every_project_form() {
    let load = |contents: &str| {
        let uv = parse_settings(&format!("[project]\n{contents}"), ProjectType::Uv).unwrap();
        let sedrix = parse_settings(contents, ProjectType::Sedrix).unwrap();
        assert_eq!(uv.readme, sedrix.readme);
        assert_eq!(uv.license, sedrix.license);
        (uv.readme.unwrap(), uv.license.unwrap())
    };

    assert_eq!(
        load("readme = \"README.md\"\nlicense = \"MIT\""),
        (
            Readme::Path("README.md".into()),
            License::Spdx("MIT".into())
        )
    );
    assert_eq!(
        load(
            "readme = { file = \"README\", content-type = \"text/plain\" }\n\
             license = { file = \"LICENSE\" }"
        ),
        (
            Readme::File {
                file: "README".into(),
                content_type: Some("text/plain".into())
            },
            License::File {
                file: "LICENSE".into()
            }
        )
    );
    assert_eq!(
        load("readme = { text = \"Hello\" }\nlicense = { text = \"Free\" }"),
        (
            Readme::Text {
                text: "Hello".into(),
                content_type: None
            },
            License::Text {
                text: "Free".into()
            }
        )
    );
}

#[test]
fn malformed_readme_and_license_explain_the_expected_form() {
    for key in ["readme", "license"] {
        let err = parse_settings(&format!("{key} = 3"), ProjectType::Sedrix).unwrap_err();
        assert!(
            err.to_string().contains(&format!("`{key}` must be")),
            "{err}"
        );
    }
}

#[test]
fn invalid_toml_is_rejected_for_every_type() {
    for project_type in ProjectType::ALL {
        assert!(parse_settings("[project", project_type).is_err());
    }
}

#[test]
fn tool_sedrix_python_overrides_project_key_by_key() {
    let settings = parse_settings(
        r#"
        [project]
        requires-python = ">=3.11"
        classifiers = ["from project"]

        [tool.sedrix.python]
        requires-python = ">=3.13"
        "#,
        ProjectType::Uv,
    )
    .unwrap();

    assert_eq!(settings.python.requires_python.as_deref(), Some(">=3.13"));
    assert_eq!(settings.python.classifiers.unwrap(), ["from project"]);
}

#[test]
fn include_accepts_globs_and_named_children_in_both_file_types() {
    let include = r#"include = ["libs/*", { name = "tools", path = "packages/tools" }]"#;
    let expected = [
        Include::Glob("libs/*".into()),
        Include::Child(SedrixChild {
            name: "tools".into(),
            path: "packages/tools".into(),
        }),
    ];

    let sedrix = parse_settings(include, ProjectType::Sedrix).unwrap();
    let uv = parse_settings(&format!("[tool.sedrix]\n{include}"), ProjectType::Uv).unwrap();
    assert_eq!(sedrix.include, expected);
    assert_eq!(uv.include, expected);
}

#[test]
fn include_defaults_to_empty() {
    for project_type in ProjectType::ALL {
        assert!(parse_settings("", project_type).unwrap().include.is_empty());
    }
}

#[test]
fn malformed_include_entries_explain_the_expected_form() {
    for entry in ["3", "{ name = \"tools\" }", "{ path = \"tools\" }"] {
        let err = parse_settings(&format!("include = [{entry}]"), ProjectType::Sedrix).unwrap_err();
        assert!(
            err.to_string().contains("`include` entries must be"),
            "{err}"
        );
    }
}
