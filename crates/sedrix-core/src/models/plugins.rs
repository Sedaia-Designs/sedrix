//! The `[plugins]` settings table.

use serde::Deserialize;

/// `[plugins]` table: where Sedrix plugins are resolved from.
#[derive(Debug, Clone, Default, Deserialize)]
#[serde(rename_all = "kebab-case", default)]
pub struct Plugins {
    /// Plugin index URLs. Empty means use uv's own configuration.
    pub index: Vec<String>,
}
