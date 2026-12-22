use serde::Deserialize;
use std::path::PathBuf;

#[derive(Clone, Copy, Debug, PartialEq, Eq, Deserialize)]
#[serde(rename_all = "kebab-case")]
pub enum ProjectType {
    Uv,
    Sedrix,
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

#[derive(Debug, Clone, Deserialize)]
#[serde[rename_all = "kebab-case"]]
pub struct DiscoveredProjectType {
    /// The Type of Project
    pub project_type: ProjectType,

    /// Where it's project file is located
    pub settings_file: PathBuf,
}

/// The `readme` key, in any form `[project]` allows.
#[derive(Debug, Clone, PartialEq, Eq, Deserialize)]
#[serde(
    untagged,
    rename_all_fields = "kebab-case",
    expecting = "`readme` must be a path or a table with a `file` or `text` string"
)]
pub enum Readme {
    /// Path to the README, relative to the project root.
    Path(String),
    /// A README file, given as a table.
    File {
        /// Path to the README, relative to the project root.
        file: String,
        /// Media type such as `text/markdown`, if set.
        content_type: Option<String>,
    },
    /// The README's contents, written in the settings file.
    Text {
        /// The contents themselves.
        text: String,
        /// Media type such as `text/markdown`, if set.
        content_type: Option<String>,
    },
}

/// The `license` key, in any form `[project]` allows.
#[derive(Debug, Clone, PartialEq, Eq, Deserialize)]
#[serde(
    untagged,
    expecting = "`license` must be an SPDX expression or a table with a `file` or `text` string"
)]
pub enum License {
    /// An SPDX license expression such as `GPL-3.0-or-later`. Not validated yet.
    Spdx(String),
    /// A license file, given as a table. The older form, from before SPDX expressions.
    File {
        /// Path to the license, relative to the project root.
        file: String,
    },
    /// The license's text, given as a table. The older form, from before SPDX expressions.
    Text {
        /// The text itself.
        text: String,
    },
}
