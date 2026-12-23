//! Finds, reads and combines the settings files that define a project.

use crate::error::LoadError;
use crate::file::read::file_to_string;
use crate::models::sedrix::SedrixProject;
use crate::models::shared::{DiscoveredProjectType, ProjectType};
use crate::models::uv::{UvProject, UvWorkspace};
use crate::project::discovery::discover_project_root;
use crate::project::settings::parse_settings;
use crate::project::warning::SettingsWarning;
use std::path::{Path, PathBuf};
use toml::{Table, Value};

pub mod discovery;
pub mod pyproject;
pub mod settings;
pub mod tree;
pub mod warning;
mod workspace;

/// A project's settings, along with any problems that didn't stop them loading.
#[derive(Debug, Clone)]
pub struct LoadedProject {
    /// The combined settings.
    pub project: SedrixProject,
    /// The project's `[tool.uv.workspace]`, if it has one.
    ///
    /// Its members are then the child projects, and `project.include` is empty.
    pub workspace: Option<UvWorkspace>,
    /// Problems worth showing the user. Empty if there are none.
    pub warnings: Vec<SettingsWarning>,
}

/// Loads the project at `path`, or the build containing the current directory if `path`
/// is `None`.
///
/// A given `path` is used as is: a directory combines every settings file in it; a file
/// is read on its own. Otherwise the build root is found with [`discover_project_root`],
/// falling back to the current directory if there isn't one.
///
/// # Errors
///
/// If `path` is `None`, returns any error from [`discover_project_root`]. Otherwise returns
/// [`LoadError::Io`] if a file can't be read, [`LoadError::Parse`] if it isn't valid,
/// [`LoadError::NoSettingsFile`] if the directory has no settings file and
/// [`LoadError::UnsupportedFile`] if the given file isn't a settings file.
pub fn load_project(path: Option<PathBuf>) -> Result<LoadedProject, LoadError> {
    let dir = match path {
        Some(path) => path,
        None => match discover_project_root(None)? {
            Some(root) => root,
            None => std::env::current_dir().map_err(LoadError::CurrentDir)?,
        },
    };

    let mut warnings = Vec::new();
    let (project, workspace) = if dir.is_file() {
        load_project_from_file(&dir, &mut warnings)?
    } else {
        assemble_config_from_root(&dir, &mut warnings)?
    };
    warn_missing(&project, &mut warnings);

    Ok(LoadedProject {
        project,
        workspace,
        warnings,
    })
}

/// Loads a single settings file, choosing the format from its name.
fn load_project_from_file(
    file_path: &Path,
    warnings: &mut Vec<SettingsWarning>,
) -> Result<(SedrixProject, Option<UvWorkspace>), LoadError> {
    let kind = ProjectType::from_file_name(file_path)
        .ok_or_else(|| LoadError::UnsupportedFile(PathBuf::from(file_path)))?;

    let contents: String = file_to_string(file_path).map_err(LoadError::io(file_path))?;
    let settings = parse_settings(&contents, kind).map_err(LoadError::parse(file_path))?;

    let workspace = uv_workspace(&contents, kind).map_err(LoadError::parse(file_path))?;
    if workspace.is_some() {
        let mut table = settings_table(&contents, kind).map_err(LoadError::parse(file_path))?;
        ignore_include(&mut table, kind, warnings);
    }

    Ok((settings, workspace))
}

/// The `[tool.uv.workspace]` table of a settings file, if it has one.
fn uv_workspace(
    contents: &str,
    project_type: ProjectType,
) -> Result<Option<UvWorkspace>, toml::de::Error> {
    match project_type {
        ProjectType::Sedrix => Ok(None),
        ProjectType::Uv => Ok(toml::from_str::<UvProject>(contents)?.workspace().cloned()),
    }
}

/// Removes `include` from the settings of a uv workspace, with a warning if it was set.
fn ignore_include(settings: &mut Table, file: ProjectType, warnings: &mut Vec<SettingsWarning>) {
    if settings.remove("include").is_some() {
        warnings.push(SettingsWarning::IncludeIgnored { file });
    }
}

/// Loads the project rooted at `dir_path`, combining every settings file in it.
///
/// Files are merged key by key, so `settings.sedrix.toml` only overrides what it
/// actually sets; everything else comes from `pyproject.toml`, then the defaults.
/// Every key set by more than one file is added to `warnings`. In a uv workspace, `include`
/// is ignored in both files.
fn assemble_config_from_root(
    dir_path: &Path,
    warnings: &mut Vec<SettingsWarning>,
) -> Result<(SedrixProject, Option<UvWorkspace>), LoadError> {
    let detected_configs: Vec<DiscoveredProjectType> = ProjectType::detect(dir_path);
    if detected_configs.is_empty() {
        return Err(LoadError::NoSettingsFile(dir_path.to_path_buf()));
    }

    let mut combined = Table::new();
    let mut workspace = None;
    // `detect` lists the highest precedence first, so apply it last. That also reads
    // `pyproject.toml` first, so `workspace` is known before `settings.sedrix.toml` is applied.
    for config in detected_configs.iter().rev() {
        let path = &config.config_path;
        let contents = file_to_string(path).map_err(LoadError::io(path))?;
        // Parse each file alone first, so errors point at a line in that file.
        parse_settings(&contents, config.project_type).map_err(LoadError::parse(path))?;
        let mut table =
            settings_table(&contents, config.project_type).map_err(LoadError::parse(path))?;
        if config.project_type == ProjectType::Uv {
            workspace =
                uv_workspace(&contents, config.project_type).map_err(LoadError::parse(path))?;
        }
        if workspace.is_some() {
            ignore_include(&mut table, config.project_type, warnings);
        }
        overlay(&mut combined, table, "", warnings);
    }

    let project = combined.try_into().map_err(LoadError::parse(dir_path))?;
    Ok((project, workspace))
}

/// Keys that `[tool.sedrix]` can leave for `[project]` to supply.
///
/// Keep this and [`PYTHON_KEYS`] in step with the fields `parse_settings` fills in
/// from `[project]`.
const PROJECT_KEYS: [&str; 5] = ["name", "description", "version", "readme", "license"];

/// Keys that `[tool.sedrix.python]` can leave for `[project]` to supply.
const PYTHON_KEYS: [&str; 4] = ["requires-python", "classifiers", "scripts", "dynamic"];

/// Keys whose tables are a single value, so merging two of them would mix their contents.
const WHOLE_KEYS: [&str; 2] = ["readme", "license"];

/// The Sedrix keys a settings file actually sets, without any defaults.
fn settings_table(contents: &str, project_type: ProjectType) -> Result<Table, toml::de::Error> {
    let mut file: Table = toml::from_str(contents)?;
    if project_type == ProjectType::Sedrix {
        return Ok(file);
    }

    let mut settings = match file.remove("tool") {
        Some(Value::Table(mut tool)) => match tool.remove("sedrix") {
            Some(Value::Table(sedrix)) => sedrix,
            _ => Table::new(),
        },
        _ => Table::new(),
    };
    if let Some(Value::Table(mut project)) = file.remove("project") {
        fill_gaps(&mut settings, &mut project, &PROJECT_KEYS);

        let python = settings
            .entry("python")
            .or_insert_with(|| Value::Table(Table::new()));
        if let Value::Table(python) = python {
            fill_gaps(python, &mut project, &PYTHON_KEYS);
        }
    }

    Ok(settings)
}

/// Moves each of `keys` that `settings` doesn't set over from `project`.
fn fill_gaps(settings: &mut Table, project: &mut Table, keys: &[&str]) {
    for key in keys {
        if let Some(value) = project.remove(*key) {
            settings.entry(*key).or_insert(value);
        }
    }
}

/// Writes `over` onto `base`. Nested tables merge, except [`WHOLE_KEYS`]; any other
/// value is replaced.
///
/// Each replaced value is added to `warnings`. `prefix` is the dotted path of the
/// tables being merged, such as `daemon.`, and is empty at the root.
fn overlay(base: &mut Table, over: Table, prefix: &str, warnings: &mut Vec<SettingsWarning>) {
    for (key, value) in over {
        let path = format!("{prefix}{key}");
        match (base.get_mut(&key), value) {
            (Some(Value::Table(base)), Value::Table(over))
                if !WHOLE_KEYS.contains(&path.as_str()) =>
            {
                overlay(base, over, &format!("{path}."), warnings);
            }
            (existing, value) => {
                if existing.is_some() {
                    warnings.push(SettingsWarning::Overridden { key: path });
                }
                base.insert(key, value);
            }
        }
    }
}

/// Adds a warning for each expected setting that `project` ended up without.
///
/// Only `name` and `version` are expected, matching what uv requires of `[project]`.
/// As in uv, listing `version` in `python.dynamic` counts as setting it.
fn warn_missing(project: &SedrixProject, warnings: &mut Vec<SettingsWarning>) {
    if project.name.is_none() {
        warnings.push(SettingsWarning::Missing { key: "name".into() });
    }

    if project.version.is_none() && !project.python.is_dynamic("version") {
        warnings.push(SettingsWarning::Missing {
            key: "version".into(),
        });
    }
}
