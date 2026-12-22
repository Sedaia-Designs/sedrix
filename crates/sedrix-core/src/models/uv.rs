//! The parts of a uv project's `pyproject.toml` that Sedrix reads.

use crate::models::project::SedrixProject;
use crate::models::shared::{License, Readme};
use serde::Deserialize;
use std::collections::BTreeMap;

/// Root of `pyproject.toml`.
///
/// Tables and keys not listed here are ignored.
#[derive(Debug, Clone, Default, Deserialize)]
#[serde(default)]
pub struct UvProject {
    /// `[project]` table.
    pub project: UvMetadata,
    /// `[tool]` table.
    pub tool: UvTool,
}

impl UvProject {
    /// The `[tool.uv.workspace]` table, or `None` if this isn't a workspace root.
    pub fn workspace(&self) -> Option<&UvWorkspace> {
        self.tool.uv.as_ref()?.workspace.as_ref()
    }

    /// The `[tool.sedrix]` table, or `None` if there isn't one.
    pub fn sedrix(&self) -> Option<&SedrixProject> {
        self.tool.sedrix.as_ref()
    }
}

/// `[project]` table: the standard Python project metadata (PEP 621).
#[derive(Debug, Clone, Default, Deserialize)]
#[serde(rename_all = "kebab-case", default)]
pub struct UvMetadata {
    /// Project name, if set.
    pub name: Option<String>,
    /// Short project description, if set.
    pub description: Option<String>,
    /// The package's version, if set.
    pub version: Option<String>,
    /// The package's README, if set.
    pub readme: Option<Readme>,
    /// The package's license, if set.
    pub license: Option<License>,
    /// Supported Python versions, if set.
    pub requires_python: Option<String>,
    /// Trove classifiers, if set.
    pub classifiers: Option<Vec<String>>,
    /// Console commands, if set.
    pub scripts: Option<BTreeMap<String, String>>,
    /// Metadata keys supplied by the build instead of this file, if any.
    pub dynamic: Option<Vec<String>>,
}

/// `[tool]` table, limited to the entries Sedrix cares about.
#[derive(Debug, Clone, Default, Deserialize)]
#[serde(default)]
pub struct UvTool {
    /// `[tool.sedrix]` table: same keys as `settings.sedrix.toml`, if present.
    pub sedrix: Option<SedrixProject>,
    /// `[tool.uv]` table: uv's own settings, if present.
    pub uv: Option<UvSettings>,
}

/// `[tool.uv]` table, limited to the entries Sedrix cares about.
#[derive(Debug, Clone, Default, Deserialize)]
#[serde(default)]
pub struct UvSettings {
    /// `[tool.uv.workspace]` table. Present only in a workspace's root, even if empty.
    pub workspace: Option<UvWorkspace>,
}

/// `[tool.uv.workspace]` table: the packages that make up a uv workspace.
///
/// Entries are kept as written: paths or globs, relative to the workspace root.
#[derive(Debug, Clone, Default, PartialEq, Eq, Deserialize)]
#[serde(default)]
pub struct UvWorkspace {
    /// Directories to include as workspace members.
    pub members: Vec<String>,
    /// Directories to leave out, even if they match `members`.
    pub exclude: Vec<String>,
}
