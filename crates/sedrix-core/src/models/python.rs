//! Settings that only make sense for Python projects.
//!
//! Kept apart from the language-neutral project model so that Python support can move
//! into a plugin later.

use serde::Deserialize;
use std::collections::BTreeMap;

/// `[python]` table: Python package metadata.
///
/// Keys have the same names and meanings as in `[project]` in `pyproject.toml`.
#[derive(Debug, Clone, Default, Deserialize)]
#[serde(rename_all = "kebab-case", default)]
pub struct PythonSettings {
    /// Supported Python versions as a version specifier, such as `>=3.11`. Not validated yet.
    pub requires_python: Option<String>,
    /// Trove classifiers describing the package, if set.
    pub classifiers: Option<Vec<String>>,
    /// Console commands the package installs, from command name to `module:function`.
    pub scripts: Option<BTreeMap<String, String>>,
    /// Metadata keys left out on purpose because the build supplies them, such as `version`.
    pub dynamic: Option<Vec<String>>,
}

impl PythonSettings {
    /// Whether the build supplies the metadata key `key`, going by `dynamic`.
    pub fn is_dynamic(&self, key: &str) -> bool {
        self.dynamic
            .as_ref()
            .is_some_and(|keys| keys.iter().any(|k| k == key))
    }
}
