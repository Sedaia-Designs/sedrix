//! The `[daemon]` settings table.

use serde::Deserialize;

/// `[daemon]` table: settings for the long-running Sedrix daemon.
#[derive(Debug, Clone, Deserialize)]
#[serde(rename_all = "kebab-case", default)]
pub struct Daemon {
    /// Whether the daemon is enabled. Defaults to `true`.
    pub enabled: bool,
    /// Idle timeout in minutes before the daemon shuts down. Defaults to 180 (3h).
    pub idle_timeout: u32, // TODO: We can use a custom deserialize_with to convert "3h" into 180 for compatibility and readability
}
impl Default for Daemon {
    fn default() -> Self {
        Self {
            enabled: true,
            idle_timeout: 180,
        }
    }
}
