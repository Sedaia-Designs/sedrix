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
}
