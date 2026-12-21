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
            project_type: ProjectType::Sedrix,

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
impl ProjectType {
    /// Every project type in detection precedence order (first match wins).
    pub const ALL: [ProjectType; 2] = [ProjectType::Sedrix, ProjectType::Uv];

    /// The settings file that defines a project of this type
    pub fn settings_file(self) -> &'static str {
        match self {
            ProjectType::Sedrix => "settings.sedrix.toml",
            ProjectType::Uv => "pyproject.toml",
        }
    }

    /// Detects the type by checking which settings file exists in `dir`.
    pub fn detect(dir: &std::path::Path) -> Option<ProjectType> {
        Self::ALL
            .into_iter()
            .find(|t| dir.join(t.settings_file()).exists())
    }

    /// Identifies the type from a settings file's name, or `None` if it isn't one.
    pub fn from_file_name(file: &std::path::Path) -> Option<ProjectType> {
        let name = file.file_name()?;
        Self::ALL.into_iter().find(|t| name == t.settings_file())
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::fs;
    use std::path::Path;

    /// Creates a fresh, unique temp directory for one test.
    fn temp_dir(name: &str) -> std::path::PathBuf {
        let dir = std::env::temp_dir().join(format!("sedrix_{name}_{}", std::process::id()));
        let _ = fs::remove_dir_all(&dir);
        fs::create_dir_all(&dir).unwrap();
        dir
    }

    #[test]
    fn settings_file_names_are_correct() {
        assert_eq!(ProjectType::Sedrix.settings_file(), "settings.sedrix.toml");
        assert_eq!(ProjectType::Uv.settings_file(), "pyproject.toml");
    }

    #[test]
    fn from_file_name_recognises_settings_files() {
        assert_eq!(
            ProjectType::from_file_name(Path::new("a/b/settings.sedrix.toml")),
            Some(ProjectType::Sedrix)
        );
        assert_eq!(
            ProjectType::from_file_name(Path::new("pyproject.toml")),
            Some(ProjectType::Uv)
        );
    }

    #[test]
    fn from_file_name_rejects_other_files() {
        assert_eq!(ProjectType::from_file_name(Path::new("Cargo.toml")), None);
        assert_eq!(
            ProjectType::from_file_name(Path::new("pyproject.toml.bak")),
            None
        );
        assert_eq!(ProjectType::from_file_name(Path::new("")), None);
    }

    #[test]
    fn detect_finds_each_type() {
        let sedrix = temp_dir("detect_sedrix");
        fs::write(sedrix.join("settings.sedrix.toml"), "").unwrap();
        assert_eq!(ProjectType::detect(&sedrix), Some(ProjectType::Sedrix));

        let uv = temp_dir("detect_uv");
        fs::write(uv.join("pyproject.toml"), "").unwrap();
        assert_eq!(ProjectType::detect(&uv), Some(ProjectType::Uv));

        let _ = fs::remove_dir_all(sedrix);
        let _ = fs::remove_dir_all(uv);
    }

    #[test]
    fn detect_prefers_sedrix_when_both_exist() {
        let dir = temp_dir("detect_both");
        fs::write(dir.join("settings.sedrix.toml"), "").unwrap();
        fs::write(dir.join("pyproject.toml"), "").unwrap();
        assert_eq!(ProjectType::detect(&dir), Some(ProjectType::Sedrix));
        let _ = fs::remove_dir_all(dir);
    }

    #[test]
    fn detect_ignores_backup_files() {
        let dir = temp_dir("detect_bak");
        fs::write(dir.join("pyproject.toml.bak"), "").unwrap();
        assert_eq!(ProjectType::detect(&dir), None);
        let _ = fs::remove_dir_all(dir);
    }
}
