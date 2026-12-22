//! The Sedrix project model.
//!
//! Types here describe the shape and defaults of `settings.sedrix.toml`.
//! They are deliberately free of file I/O; loading lives in `file::sedrix_toml`.

use crate::models::cache::Cache;
use crate::models::daemon::Daemon;
use crate::models::plugins::Plugins;
use crate::models::python::PythonSettings;
use crate::models::shared::{License, Readme};
use serde::Deserialize;

/// Root of `settings.sedrix.toml`: Sedrix's project metadata, used in place of a
/// central pyproject.toml integration.
///
/// Every field is optional in the file; missing keys fall back to [`Default`].
#[derive(Debug, Clone, Deserialize)]
#[serde(rename_all = "kebab-case", default)]
pub struct SedrixProject {
    /// Project name, if set.
    pub name: Option<String>,
    /// Short human-readable project description, if set.
    pub description: Option<String>,
    /// The package's version, not a pinned Sedrix wrapper version.
    pub version: Option<String>,
    /// The package's README, if set.
    pub readme: Option<Readme>,
    /// The package's license, if set.
    pub license: Option<License>,
    /// Directory put on the Python path. Defaults to `build-logic`.
    pub build_logic: String,

    // Nested Tables
    /// `[python]` table.
    pub python: PythonSettings,
    /// `[plugins]` table.
    pub plugins: Plugins,
    /// `[cache]` table.
    pub cache: Cache,
    /// `[daemon]` table.
    pub daemon: Daemon,
}

impl Default for SedrixProject {
    fn default() -> Self {
        Self {
            name: None,
            description: None,
            version: None,
            readme: None,
            license: None,
            build_logic: "build-logic".into(),

            python: PythonSettings::default(),
            plugins: Plugins::default(),
            cache: Cache::default(),
            daemon: Daemon::default(),
        }
    }
}
