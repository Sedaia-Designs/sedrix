//! The Sedrix project model.
//!
//! Types here describe the shape and defaults of `settings.sedrix.toml`.
//! They are deliberately free of file I/O; loading lives in `file::sedrix_toml`.

// TODO: Integrate UV's pyproject, we're going to focus on making our own settings.sedrix.toml that defines settings for our project.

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
    /// Pinned Sedrix wrapper version, if set.
    pub version: Option<String>,
    /// Directory put on the Python path. Defaults to `build-logic`.
    pub build_logic: String,
    /// Whether Sedrix is UV bound or independent
    pub project_type: ProjectType,

    // Nested Tables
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
            build_logic: "build-logic".into(),
            project_type: ProjectType::SEDRIX,

            plugins: Plugins::default(),
            cache: Cache::default(),
            daemon: Daemon::default(),
        }
    }
}

/// `[plugins]` table: where Sedrix plugins are resolved from.
#[derive(Debug, Clone, Default, Deserialize)]
#[serde(rename_all = "kebab-case", default)]
pub struct Plugins {
    /// Plugin index URLs. Empty means use uv's own configuration.
    pub index: Vec<String>,
}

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

#[derive(Clone, Debug, Deserialize)]
#[serde(rename_all = "kebab-case")]
pub enum ProjectType {
    UV,
    SEDRIX,
}

impl ProjectType {
    /// The settings file that defines a project of this type
    pub fn settings_file(&self) -> &'static str {
        match self {
            ProjectType::UV => "pyproject.toml",
            ProjectType::SEDRIX => "settings.sedrix.toml",
        }
    }
    /// Detects the type by checking which settings file exists in `dir`.
    pub fn detect(dir: &std::path::Path) -> Option<ProjectType> {
        if dir.join(ProjectType::SEDRIX.settings_file()).exists() {
            Some(ProjectType::SEDRIX)
        } else if dir.join(ProjectType::UV.settings_file()).exists() {
            Some(ProjectType::UV)
        } else {
            None
        }
    }
}
