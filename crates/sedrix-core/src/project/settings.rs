// Parses settings.sedrix.toml or pyproject.toml

use crate::error::LoadError;
use crate::file::read::file_to_string;
use crate::models::project::{ProjectType, SedrixProject, UvProject};
use std::path::Path;
use toml::de;

/// Parses a TOML string into a [`SedrixProject`].
///
/// # Errors
///
/// Returns a [`toml::de::Error`] if `contents` is not valid TOML or does not
/// match the expected structure of [`SedrixProject`].
pub fn parse_settings(contents: &str) -> Result<SedrixProject, de::Error> {
    toml::from_str(contents)
}

/// Parses a `uv`-managed `pyproject.toml` string into a [`SedrixProject`].
///
/// Settings come from `[tool.sedrix]`, falling back to the defaults. A missing
/// name or description is filled in from `[project]`. The `[project]` version
/// is the user's own, so it never sets [`SedrixProject::version`].
///
/// # Errors
///
/// Returns a [`toml::de::Error`] if `contents` is not valid TOML or a table
/// Sedrix reads does not match its expected structure.
pub fn parse_settings_uv(contents: &str) -> Result<SedrixProject, de::Error> {
    let uv: UvProject = toml::from_str(contents)?;
    let mut settings = uv.tool.sedrix.unwrap_or_default();

    settings.name = settings.name.or(uv.project.name);
    settings.description = settings.description.or(uv.project.description);
    settings.project_type = ProjectType::Uv;

    Ok(settings)
}

/// Reads the settings file at `path` and parses it as a `project_type` file.
///
/// # Errors
///
/// Returns [`LoadError::Io`] if the file can't be read and [`LoadError::Parse`] if it isn't valid.
pub fn load_project(path: &Path, project_type: ProjectType) -> Result<SedrixProject, LoadError> {
    let contents = file_to_string(path)?;

    let project = match project_type {
        ProjectType::Sedrix => parse_settings(&contents)?,
        ProjectType::Uv => parse_settings_uv(&contents)?,
    };

    Ok(project)
}
