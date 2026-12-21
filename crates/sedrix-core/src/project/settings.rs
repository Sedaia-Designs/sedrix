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

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn missing_file_is_io_error() {
        let err = load_project(Path::new("does/not/exist.toml")).unwrap_err();
        assert!(matches!(err, LoadError::Io(_)));
    }

    #[test]
    fn invalid_toml_is_parse_error() {
        let path = std::env::temp_dir().join("sedrix_invalid_settings_test.toml");
        std::fs::write(&path, "name = = nope").unwrap();
        let err = load_project(&path).unwrap_err();
        let _ = std::fs::remove_file(&path);
        assert!(matches!(err, LoadError::Parse(_)));
    }
}
