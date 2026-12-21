use crate::error::LoadError;
use crate::models::project::{ProjectType, SedrixProject};
use std::path::PathBuf;

pub mod settings;

/// Locates and loads the project in `project_path`, or in the current directory if `None`.
///
/// # Errors
///
/// Returns a [`LoadError`] if the directory can't be determined, holds no settings file,
/// or the settings file can't be read or parsed.
pub fn load_project(project_path: Option<PathBuf>) -> Result<SedrixProject, LoadError> {
    let dir = match project_path {
        Some(path) => path,
        None => std::env::current_dir()?,
    };

    if dir.is_file() {
        ProjectType::from_file_name(&*dir)
            .ok_or_else(|| LoadError::UnsupportedFile(dir.clone()))?;
        settings::load_project(&dir)
    } else {
        let kind =
            ProjectType::detect(&dir).ok_or_else(|| LoadError::NoSettingsFile(dir.clone()))?;
        settings::load_project(&dir.join(kind.settings_file()))
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn empty_directory_has_no_settings_file() {
        let dir = std::env::temp_dir().join("sedrix_empty_dir_test");
        std::fs::create_dir_all(&dir).unwrap();
        let err = load_project(Some(dir)).unwrap_err();
        assert!(matches!(err, LoadError::NoSettingsFile(_)));
    }
}
