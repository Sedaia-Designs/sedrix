use sedrix_core::error::LoadError;
use sedrix_core::models::shared::{License, ProjectType, Readme};
use sedrix_core::project::load_project;
use sedrix_core::project::warning::SettingsWarning;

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
        let project = load_project(Some(path)).unwrap().project;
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
        version = "4.0.0"
        requires-python = ">=3.11"
        classifiers = ["Programming Language :: Python :: 3"]
        dynamic = ["readme"]

        [project.scripts]
        demo = "demo:main"
        other = "demo:other"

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
        "name = \"from-sedrix\"\n[daemon]\nidle-timeout = 10\n[python.scripts]\ndemo = \"sedrix:main\"",
    )
    .unwrap();

    let project = load_project(Some(dir.clone())).unwrap().project;
    let _ = std::fs::remove_dir_all(dir);

    assert_eq!(project.name.as_deref(), Some("from-sedrix"));
    assert_eq!(project.description.as_deref(), Some("from project"));
    assert_eq!(project.version.as_deref(), Some("4.0.0"));
    assert_eq!(project.python.requires_python.as_deref(), Some(">=3.11"));
    assert_eq!(project.python.classifiers.unwrap().len(), 1);
    assert_eq!(project.python.dynamic.unwrap(), ["readme"]);
    let scripts = project.python.scripts.unwrap();
    assert_eq!(scripts["demo"], "sedrix:main");
    assert_eq!(scripts["other"], "demo:other");
    assert_eq!(project.build_logic, "uv-logic");
    assert!(!project.daemon.enabled);
    assert_eq!(project.daemon.idle_timeout, 10);
}

#[test]
fn readme_and_license_tables_are_replaced_whole() {
    let dir = std::env::temp_dir().join(format!("sedrix_whole_test_{}", std::process::id()));
    std::fs::create_dir_all(&dir).unwrap();
    std::fs::write(
        dir.join("pyproject.toml"),
        r#"
        [project]
        name = "demo"
        version = "1.0"
        readme = { file = "README.md", content-type = "text/markdown" }
        license = { file = "LICENSE" }
        "#,
    )
    .unwrap();
    std::fs::write(
        dir.join("settings.sedrix.toml"),
        "readme = { text = \"Hello\" }\nlicense = { text = \"Free\" }",
    )
    .unwrap();

    let loaded = load_project(Some(dir.clone())).unwrap();
    let _ = std::fs::remove_dir_all(dir);

    assert_eq!(
        loaded.project.readme,
        Some(Readme::Text {
            text: "Hello".into(),
            content_type: None
        })
    );
    assert_eq!(
        loaded.project.license,
        Some(License::Text {
            text: "Free".into()
        })
    );
    assert_eq!(loaded.warnings.len(), 2, "{:?}", loaded.warnings);
    for key in ["readme", "license"] {
        let expected = SettingsWarning::Overridden { key: key.into() };
        assert!(loaded.warnings.contains(&expected));
    }
}

#[test]
fn parse_error_names_the_invalid_file_of_a_directory() {
    let dir = std::env::temp_dir().join(format!("sedrix_blame_test_{}", std::process::id()));
    std::fs::create_dir_all(&dir).unwrap();
    let files = ["settings.sedrix.toml", "pyproject.toml"];

    for invalid in files {
        for file in files {
            let contents = if file == invalid { "not toml" } else { "" };
            std::fs::write(dir.join(file), contents).unwrap();
        }
        let err = load_project(Some(dir.clone())).unwrap_err();
        assert!(
            matches!(&err, LoadError::Parse { path, .. } if *path == dir.join(invalid)),
            "{err}"
        );
    }
    let _ = std::fs::remove_dir_all(&dir);
}

const INCLUDE: &str = "include = [\"libs/*\", { name = \"tools\", path = \"tools\" }]";

#[test]
fn uv_workspace_takes_priority_over_include() {
    let dir = std::env::temp_dir().join(format!("sedrix_priority_test_{}", std::process::id()));
    std::fs::create_dir_all(&dir).unwrap();
    let pyproject = dir.join("pyproject.toml");
    std::fs::write(
        &pyproject,
        format!(
            "[project]\nname = \"demo\"\nversion = \"1.0\"\n\
             [tool.uv.workspace]\nmembers = [\"packages/*\"]\n\
             [tool.sedrix]\n{INCLUDE}"
        ),
    )
    .unwrap();
    std::fs::write(dir.join("settings.sedrix.toml"), INCLUDE).unwrap();

    let from_dir = load_project(Some(dir.clone())).unwrap();
    let from_file = load_project(Some(pyproject)).unwrap();
    let _ = std::fs::remove_dir_all(dir);

    for loaded in [&from_dir, &from_file] {
        assert!(loaded.project.include.is_empty());
        assert_eq!(loaded.workspace.as_ref().unwrap().members, ["packages/*"]);
    }
    let ignored = |file| SettingsWarning::IncludeIgnored { file };
    assert_eq!(
        from_dir.warnings,
        [ignored(ProjectType::Uv), ignored(ProjectType::Sedrix)]
    );
    assert_eq!(from_file.warnings, [ignored(ProjectType::Uv)]);
}

#[test]
fn uv_project_without_a_workspace_uses_include() {
    let dir = std::env::temp_dir().join(format!("sedrix_include_test_{}", std::process::id()));
    std::fs::create_dir_all(&dir).unwrap();
    std::fs::write(
        dir.join("pyproject.toml"),
        format!("[project]\nname = \"demo\"\nversion = \"1.0\"\n[tool.sedrix]\n{INCLUDE}"),
    )
    .unwrap();

    let loaded = load_project(Some(dir.clone())).unwrap();
    let _ = std::fs::remove_dir_all(dir);

    assert_eq!(loaded.project.include.len(), 2);
    assert_eq!(loaded.workspace, None);
    assert!(loaded.warnings.is_empty(), "{:?}", loaded.warnings);
}
