//! Utilities for discovering and detecting Sedrix paths.

use crate::error::LoadError;
use crate::file::read::file_to_string;
use crate::models::shared::ProjectType;
use crate::models::uv::UvProject;
use std::path::{Path, PathBuf};

/// Finds the root directory of the build containing `active_dir`, or the current
/// directory if `active_dir` is `None`.
///
/// Searches the starting directory, then each of its parents, and returns the first
/// with a settings file that [`is_project_root`] accepts. If there isn't one, returns the
/// nearest directory with any settings file, or `None` if there are no settings files.
///
/// # Errors
///
/// Returns [`LoadError::CurrentDir`] if the current directory is needed but can't be found,
/// [`LoadError::Io`] if a path can't be read and [`LoadError::Parse`] if a `pyproject.toml`
/// found along the way isn't valid.
pub fn discover_project_root(active_dir: Option<&Path>) -> Result<Option<PathBuf>, LoadError> {
    let start = match active_dir {
        Some(path) => std::path::absolute(path).map_err(LoadError::io(path))?,
        None => std::env::current_dir().map_err(LoadError::CurrentDir)?,
    };

    let mut nearest = None;
    for dir in start.ancestors() {
        for config in ProjectType::detect(dir) {
            nearest.get_or_insert(dir);
            if is_project_root(&config.config_path)? {
                return Ok(Some(dir.to_path_buf()));
            }
        }
    }
    Ok(nearest.map(Path::to_path_buf))
}

/// Whether the settings file at `path` marks the root of a build.
///
/// `settings.sedrix.toml` always does. `pyproject.toml` does if it has a
/// `[tool.uv.workspace]` or `[tool.sedrix]` table, as only the root may set those.
/// Any other file doesn't.
///
/// # Errors
///
/// Returns [`LoadError::Io`] if `pyproject.toml` can't be read and [`LoadError::Parse`]
/// if it isn't valid.
pub fn is_project_root(path: &Path) -> Result<bool, LoadError> {
    match ProjectType::from_file_name(path) {
        Some(ProjectType::Sedrix) => Ok(true),
        Some(ProjectType::Uv) => {
            let contents = file_to_string(path).map_err(LoadError::io(path))?;
            let uv: UvProject = toml::from_str(&contents).map_err(LoadError::parse(path))?;
            Ok(uv.workspace().is_some() || uv.sedrix().is_some())
        }
        None => Ok(false),
    }
}
