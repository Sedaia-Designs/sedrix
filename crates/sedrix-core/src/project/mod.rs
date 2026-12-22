use crate::error::LoadError;
use crate::file::read::file_to_string;
use crate::models::project::{DiscoveredProjectType, ProjectType, SedrixProject};
use crate::project::settings::parse_settings;
use std::path::{Path, PathBuf};
use toml::{Table, Value};

pub mod settings;

/// Reads the settings file at `path` and parses it as a `project_type` file.
///
/// # Errors
///
/// Returns [`LoadError::Io`] if the file can't be read and [`LoadError::Parse`] if it isn't valid.
pub fn load_project(path: Option<PathBuf>) -> Result<SedrixProject, LoadError> {
    let dir = match path {
        Some(path) => path,
        None => std::env::current_dir()?,
    };

    if dir.is_file() {
        // This needs an explicit return due to Rust's return ordering and conversions
        return match load_project_from_file(&*dir) {
            Ok(project) => Ok(project),
            Err(e) => return Err(e),
        };
    };

    match assemble_config_from_root(&*dir) {
        Ok(project) => Ok(project),
        Err(e) => return Err(e),
    }
}

fn load_project_from_file(file_path: &Path) -> Result<SedrixProject, LoadError> {
    let kind = ProjectType::from_file_name(file_path)
        .ok_or_else(|| LoadError::UnsupportedFile(PathBuf::from(file_path)))?;

    let contents: String = file_to_string(file_path)?;
    let settings = parse_settings(&*contents, kind)?;

    Ok(settings)
}

/// Loads the project rooted at `dir_path`, combining every settings file in it.
///
/// Files are merged key by key, so `settings.sedrix.toml` only overrides what it
/// actually sets; everything else comes from `pyproject.toml`, then the defaults.
fn assemble_config_from_root(dir_path: &Path) -> Result<SedrixProject, LoadError> {
    let detected_configs: Vec<DiscoveredProjectType> = ProjectType::detect(dir_path);
    if detected_configs.is_empty() {
        return Err(LoadError::NoSettingsFile(dir_path.to_path_buf()));
    }

    let mut combined = Table::new();
    // `detect` lists the highest precedence first, so apply it last.
    for config in detected_configs.iter().rev() {
        let contents = file_to_string(&config.settings_file)?;
        // Parse each file alone first, so errors point at a line in that file.
        parse_settings(&contents, config.project_type)?;
        overlay(
            &mut combined,
            settings_table(&contents, config.project_type)?,
        );
    }

    Ok(combined.try_into()?)
}

/// The Sedrix keys a settings file actually sets, without any defaults.
fn settings_table(contents: &str, project_type: ProjectType) -> Result<Table, LoadError> {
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
        for key in ["name", "description"] {
            if let Some(value) = project.remove(key) {
                settings.entry(key).or_insert(value);
            }
        }
    }

    Ok(settings)
}

/// Writes `over` onto `base`. Nested tables merge; any other value is replaced.
fn overlay(base: &mut Table, over: Table) {
    for (key, value) in over {
        match (base.get_mut(&key), value) {
            (Some(Value::Table(base)), Value::Table(over)) => overlay(base, over),
            (_, value) => {
                base.insert(key, value);
            }
        }
    }
}
