// Parses the settings.sedrix.toml

use crate::error::LoadError;
use crate::file::read::file_to_string;
use crate::models::project::SedrixProject;
use std::path::Path;

/// Parses a TOML string into a [`SedrixProject`].
///
/// # Errors
///
/// Returns a [`toml::de::Error`] if `contents` is not valid TOML or does not
/// match the expected structure of [`SedrixProject`].
pub fn parse_settings(contents: &str) -> Result<SedrixProject, toml::de::Error> {
    toml::from_str(contents)
}

/// Parses a `uv`-managed `pyproject.toml` file.
///
/// This function is intended to extract and return a `SedrixProject` from the
/// embedded project metadata used by `uv` in `pyproject.toml`.
///
/// # Panics
///
/// This function is currently a stub and will always panic because it calls
/// `todo!()`.
pub fn parse_settings_uv(_contents: &str) -> () {
    todo!(
        "Write a parser for UV pyproject.toml, that returns the [SedrixProject] from the embedded version used in pyproject.toml. Until then this is an empty stub"
    )
}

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
