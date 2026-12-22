//! The entries of the `include` setting.

use serde::Deserialize;
use std::path::PathBuf;

/// An `include` entry: one or more child projects that are part of the root project's build.
///
/// Sedrix's equivalent of a member in `[tool.uv.workspace]`, which is read separately as
/// [`UvWorkspace`](crate::models::uv::UvWorkspace).
#[derive(Debug, Clone, PartialEq, Eq, Deserialize)]
#[serde(
    untagged,
    expecting = "`include` entries must be a path or glob, or a table with `name` and `path` strings"
)]
pub enum Include {
    /// A directory or glob, relative to the project root. Kept as written; not validated yet.
    Glob(String),
    /// A single child, given as a table.
    Child(SedrixChild),
}

/// A child project with an explicit name. Both keys are required.
#[derive(Debug, Clone, PartialEq, Eq, Deserialize)]
#[serde(rename_all = "kebab-case")]
pub struct SedrixChild {
    /// The child's name within the build.
    pub name: String,
    /// The child's directory, relative to the project root. Not a glob, and not checked yet.
    pub path: PathBuf,
}
