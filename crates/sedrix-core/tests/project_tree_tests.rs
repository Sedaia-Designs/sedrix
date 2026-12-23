use sedrix_core::models::project_tree::{Project, ProjectPath, ProjectTree};
use sedrix_core::models::sedrix::SedrixProject;
use std::path::PathBuf;

fn project(path: ProjectPath, name: &str) -> Project {
    Project {
        path,
        name: name.into(),
        dir: PathBuf::from("/work").join(name),
        version: None,
        requires_python: None,
        build_script: None,
    }
}

fn tree(children: &[&str]) -> ProjectTree {
    ProjectTree::new(
        SedrixProject::default(),
        project(ProjectPath::root(), "example"),
        children
            .iter()
            .map(|name| project(ProjectPath::child(name), name))
            .collect(),
    )
}

#[test]
fn root_comes_before_children_in_order() {
    let tree = tree(&["docs", "tools"]);
    let paths: Vec<_> = tree.projects().iter().map(|p| p.path.as_str()).collect();
    assert_eq!(paths, [":", ":docs", ":tools"]);
    assert_eq!(tree.root().name, "example");
    assert_eq!(tree.children().len(), 2);
}

#[test]
fn a_tree_can_have_no_children() {
    let tree = tree(&[]);
    assert_eq!(tree.projects().len(), 1);
    assert!(tree.children().is_empty());
}

#[test]
fn get_ignores_case_and_separator_style() {
    let tree = tree(&["Foo_Bar"]);
    for path in [":Foo_Bar", ":foo-bar", ":FOO.-_bar"] {
        assert_eq!(tree.get(path).map(|p| p.name.as_str()), Some("Foo_Bar"));
    }
}

#[test]
fn get_finds_the_root_only_by_its_path() {
    let tree = tree(&["tools"]);
    assert_eq!(tree.get(":"), Some(tree.root()));
    assert_eq!(tree.get(":example"), None);
    assert_eq!(tree.get("tools"), None);
}
