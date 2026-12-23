//! Builds the tree of projects in a build.

use crate::models::project_tree::ProjectTree;
use crate::project::warning::SettingsWarning;

/// A build's projects, along with any problems that didn't stop them loading.
#[derive(Debug, Clone)]
pub struct LoadedTree {
    /// The root project and its children.
    pub tree: ProjectTree,
    /// Problems worth showing the user. Empty if there are none.
    pub warnings: Vec<SettingsWarning>,
}
