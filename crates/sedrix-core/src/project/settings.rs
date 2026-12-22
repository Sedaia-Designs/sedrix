// Parses the settings.sedrix.toml

use crate::error::LoadError;
use crate::file::read::{file_to_string, parse_settings};
use crate::models::project::SedrixProject;
use std::path::Path;

/// Reads and parses the settings file at `path`.
///
/// # Errors
///
/// Returns [`LoadError::Io`] if the file can't be read and [`LoadError::Parse`] if it isn't valid.
pub fn load_project(path: &Path) -> Result<SedrixProject, LoadError> {
    // TODO: Add logic that uses the appropriate parser, using `parse_settings_uv` from file::read
    let contents = file_to_string(path)?;
    Ok(parse_settings(&contents)?)
}
