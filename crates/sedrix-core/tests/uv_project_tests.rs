use sedrix_core::models::project::{ProjectType, UvProject};
use sedrix_core::project::settings::parse_settings_uv;

#[test]
fn reads_metadata_and_sedrix_table() {
    let uv: UvProject = toml::from_str(
        r#"
        [project]
        name = "demo"
        version = "4.0.0"
        requires-python = ">=3.13"

        [tool.sedrix]
        build-logic = "logic"

        [tool.sedrix.daemon]
        idle-timeout = 5

        [tool.pyright]
        include = ["src"]
        "#,
    )
    .unwrap();

    assert_eq!(uv.project.name.as_deref(), Some("demo"));
    assert_eq!(uv.project.version.as_deref(), Some("4.0.0"));
    assert_eq!(uv.project.description, None);

    let sedrix = uv.tool.sedrix.unwrap();
    assert_eq!(sedrix.build_logic, "logic");
    assert_eq!(sedrix.daemon.idle_timeout, 5);
    assert!(sedrix.cache.enabled);
}

#[test]
fn missing_tables_fall_back_to_defaults() {
    let uv: UvProject = toml::from_str("").unwrap();

    assert_eq!(uv.project.name, None);
    assert!(uv.tool.sedrix.is_none());
}

#[test]
fn parser_fills_gaps_from_project_table() {
    let settings = parse_settings_uv(
        r#"
        [project]
        name = "demo"
        description = "from project"
        version = "4.0.0"

        [tool.sedrix]
        description = "from sedrix"
        "#,
    )
    .unwrap();

    assert_eq!(settings.name.as_deref(), Some("demo"));
    assert_eq!(settings.description.as_deref(), Some("from sedrix"));
    assert_eq!(settings.version, None);
    assert_eq!(settings.build_logic, "build-logic");
    assert_eq!(settings.project_type, ProjectType::Uv);
}

#[test]
fn parser_rejects_invalid_toml() {
    assert!(parse_settings_uv("[project").is_err());
}
