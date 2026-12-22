use sedrix_core::models::uv::UvProject;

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
fn reads_uv_workspace() {
    let uv: UvProject = toml::from_str(
        r#"
        [tool.uv.workspace]
        members = ["packages/*", "tools/cli"]
        exclude = ["packages/legacy"]
        "#,
    )
    .unwrap();

    let workspace = uv.workspace().unwrap();
    assert_eq!(workspace.members, ["packages/*", "tools/cli"]);
    assert_eq!(workspace.exclude, ["packages/legacy"]);
}

#[test]
fn empty_uv_workspace_is_still_a_workspace() {
    let uv: UvProject = toml::from_str("[tool.uv.workspace]").unwrap();

    let workspace = uv.workspace().unwrap();
    assert!(workspace.members.is_empty());
    assert!(workspace.exclude.is_empty());
}

#[test]
fn uv_settings_without_workspace_are_not_a_workspace() {
    let uv: UvProject = toml::from_str("[tool.uv]\npackage = false").unwrap();

    assert!(uv.workspace().is_none());
}
