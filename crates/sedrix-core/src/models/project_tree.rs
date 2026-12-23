//! The projects that make up a build: the root and its children.
//!
//! The tree is one level deep, so every child's parent is the root.

use crate::models::sedrix::SedrixProject;
use std::fmt;
use std::path::PathBuf;

/// Every project in a build, along with the root's settings. Can't be changed once built.
#[derive(Debug, Clone)]
pub struct ProjectTree {
    settings: SedrixProject,
    /// Never empty: the root is always first.
    projects: Vec<Project>,
}

impl ProjectTree {
    /// Builds a tree from the root project, its `settings` and its `children`, in order.
    ///
    /// Doesn't check that names are valid or unique.
    pub fn new(settings: SedrixProject, root: Project, children: Vec<Project>) -> Self {
        let mut projects = vec![root];
        projects.extend(children);
        Self { settings, projects }
    }

    /// The root project.
    pub fn root(&self) -> &Project {
        &self.projects[0]
    }

    /// Every project except the root.
    pub fn children(&self) -> &[Project] {
        &self.projects[1..]
    }

    /// Every project: the root first, then its children.
    pub fn projects(&self) -> &[Project] {
        &self.projects
    }

    /// Finds a project by its path, such as `:` or `:tools`.
    ///
    /// Names are compared as Python packaging does, so `:foo-bar` finds `:Foo_Bar`.
    pub fn get(&self, path: &str) -> Option<&Project> {
        let path = normalize(path);
        self.projects
            .iter()
            .find(|project| normalize(project.path.as_str()) == path)
    }

    /// The root's settings, which apply to the whole build.
    pub fn settings(&self) -> &SedrixProject {
        &self.settings
    }
}

/// A single project in a [`ProjectTree`].
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct Project {
    /// The project's path within the build.
    pub path: ProjectPath,
    /// The project's name, in its original spelling.
    pub name: String,
    /// The project's directory, as an absolute path.
    pub dir: PathBuf,
    /// The project's version, if it has one.
    pub version: Option<Version>,
    /// Supported Python versions, if set.
    pub requires_python: Option<String>,
    /// The project's `build.sedrix.pyb`, if there is one.
    pub build_script: Option<PathBuf>,
}

/// Identifies a project within a build: `:` for the root, or `:name` for a child.
#[derive(Debug, Clone, PartialEq, Eq, Hash)]
pub struct ProjectPath(String);

impl ProjectPath {
    /// The root project's path, `:`.
    pub fn root() -> Self {
        Self(":".into())
    }

    /// The path of the child called `name`. Doesn't check that the name is valid.
    pub fn child(name: &str) -> Self {
        Self(format!(":{name}"))
    }

    /// The path as text, including the leading `:`.
    pub fn as_str(&self) -> &str {
        &self.0
    }
}

impl fmt::Display for ProjectPath {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        f.write_str(&self.0)
    }
}

/// Where a project's version comes from.
#[derive(Debug, Clone, PartialEq, Eq)]
pub enum Version {
    /// Written in the settings file.
    Static(String),
    /// Supplied by the build, because `version` is listed in `dynamic`.
    Dynamic,
}

/// Normalizes the name in a project path as in PEP 503: lowercase, with each run of `.`, `_`
/// and `-` replaced by one `-`.
fn normalize(path: &str) -> String {
    let mut normalized = String::with_capacity(path.len());
    let mut in_separator = false;
    for c in path.chars() {
        let is_separator = matches!(c, '.' | '_' | '-');
        if !is_separator {
            normalized.push(c.to_ascii_lowercase());
        } else if !in_separator {
            normalized.push('-');
        }
        in_separator = is_separator;
    }
    normalized
}
