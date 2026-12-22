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
        let kind = ProjectType::from_file_name(&dir)
            .ok_or_else(|| LoadError::UnsupportedFile(dir.clone()))?;
        settings::load_project(&dir, kind)
    } else {
        let kind =
            ProjectType::detect(&dir).ok_or_else(|| LoadError::NoSettingsFile(dir.clone()))?;
        settings::load_project(&dir.join(kind.settings_file()), kind)
    }
}
