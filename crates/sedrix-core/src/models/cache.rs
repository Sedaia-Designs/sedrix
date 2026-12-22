//! The `[cache]` settings table.

use serde::Deserialize;

/// `[cache]` table: Sedrix's build cache settings.
#[derive(Debug, Clone, Deserialize)]
#[serde(rename_all = "kebab-case", default)]
pub struct Cache {
    /// Whether caching is enabled. Defaults to `true`.
    pub enabled: bool,
    /// Cache directory, relative to the project root. Defaults to `.sedrix/cache`.
    pub dir: String,
}
impl Default for Cache {
    fn default() -> Self {
        Self {
            enabled: true,
            dir: ".sedrix/cache".into(),
        }
    }
}
