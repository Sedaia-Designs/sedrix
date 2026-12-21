//! Reading `settings.sedrix.toml`.

use crate::models::project::SedrixProject;
use std::fs::File;
use std::io::Read;
use std::path::PathBuf;

/// Reads the file at `file_path` into a string.
pub fn file_to_string(file_path: &PathBuf) -> String {
    let mut file = File::open(file_path).expect("Failed to open file");
    let mut contents: String = String::new();

    file.read_to_string(&mut contents)
        .expect("Failed to read file");

    return contents
}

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
    todo!("Write a parser for UV pyproject.toml, that returns the [SedrixProject] from the embedded version used in pyproject.toml. Until then this is an empty stub")
}