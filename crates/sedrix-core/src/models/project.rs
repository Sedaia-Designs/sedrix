//! The Sedrix project model.
//!
//! Types here describe the shape and defaults of `settings.sedrix.toml`.
//! They are deliberately free of file I/O; loading lives in `file::sedrix_toml`.

// TODO: Integrate UV's pyproject, we're going to focus on making our own settings.sedrix.toml that defines settings for our project.

use std::path::PathBuf;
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
    /// Directory put on the Python path. Defaults to `build-logic`.
    pub build_logic: String,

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

#[derive(Clone, Copy, Debug, PartialEq, Eq, Deserialize)]
#[serde(rename_all = "kebab-case")]
pub enum ProjectType {
    Uv,
    Sedrix,
}

#[derive(Debug, Clone, Deserialize)]
#[serde[rename_all = "kebab-case"]]
pub struct DiscoveredProjectType {
    /// The Type of Project
    pub project_type: ProjectType,

    /// Where it's project file is located
    pub settings_file: PathBuf
}

impl ProjectType {
    /// Every project type in detection precedence order.
    pub const ALL: [ProjectType; 2] = [ProjectType::Sedrix, ProjectType::Uv];

    /// The settings file that defines a project of this type
    pub fn settings_file(self) -> &'static str {
        match self {
            ProjectType::Sedrix => "settings.sedrix.toml",
            ProjectType::Uv => "pyproject.toml",
        }
    }

    /// Detects every type whose settings file exists in `dir`.
    ///
    /// Results follow the order of [`ProjectType::ALL`]; empty if none exist.
    pub fn detect(dir: &std::path::Path) -> Vec<DiscoveredProjectType> {
        Self::ALL
            .into_iter()
            .filter_map(|t| {
                let file = dir.join(t.settings_file());
                file.exists().then_some(DiscoveredProjectType {
                    project_type: t,
                    settings_file: file,
                })
            })
            .collect::<Vec<DiscoveredProjectType>>()
    }

    /// Identifies the type from a settings file's name, or `None` if it isn't one.
    pub fn from_file_name(file: &std::path::Path) -> Option<ProjectType> {
        let name = file.file_name()?;
        Self::ALL.into_iter().find(|t| name == t.settings_file())
    }
}

/// The parts of a `uv` `pyproject.toml` that Sedrix reads.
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
#[serde(default)]
pub struct UvMetadata {
    /// Project name, if set.
    pub name: Option<String>,
    /// Short project description, if set.
    pub description: Option<String>,
    /// The package's version, if set.
    pub version: Option<String>,
}

/// `[tool]` table, limited to the entries Sedrix cares about.
#[derive(Debug, Clone, Default, Deserialize)]
#[serde(default)]
pub struct UvTool {
    /// `[tool.sedrix]` table: same keys as `settings.sedrix.toml`, if present.
    pub sedrix: Option<SedrixProject>,
}
