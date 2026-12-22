//! Problems found in a project's settings that don't stop it loading.

use crate::models::project::ProjectType;
use std::fmt;

/// Something about a project's settings that the user probably wants to fix.
#[derive(Debug, Clone, PartialEq, Eq)]
pub enum SettingsWarning {
    /// Both settings files set this key, so the `pyproject.toml` value is unused.
    Overridden {
        /// Dotted path of the key, such as `daemon.idle-timeout`.
        key: String,
    },
    /// An expected setting is not set.
    Missing {
        /// Dotted path of the key.
        key: String,
    },
}

impl fmt::Display for SettingsWarning {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        match self {
            SettingsWarning::Overridden { key } => {
                let sedrix = ProjectType::Sedrix.settings_file();
                let uv = ProjectType::Uv.settings_file();
                write!(
                    f,
                    "`{key}` is set in both {sedrix} and {uv}; using the value from {sedrix}"
                )
            }
            SettingsWarning::Missing { key } => write!(f, "the project does not set `{key}`"),
        }
    }
}
