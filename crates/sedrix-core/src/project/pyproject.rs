//! Reads a directory's `pyproject.toml`.

use crate::error::LoadError;
use crate::file::read::file_to_string;
use crate::models::shared::ProjectType;
use crate::models::uv::UvProject;
use std::path::{Path, PathBuf};

/// Reads the `pyproject.toml` in `dir` and returns it with its path, or `None` if there isn't one.
///
/// # Errors
///
/// Returns [`LoadError::Io`] if the file can't be read and [`LoadError::Parse`] if it isn't valid.
pub(crate) fn read_pyproject(dir: &Path) -> Result<Option<(PathBuf, UvProject)>, LoadError> {
    let path = dir.join(ProjectType::Uv.settings_file());
    if !path.is_file() {
        return Ok(None);
    }
    let contents = file_to_string(&path).map_err(LoadError::io(&path))?;
    let uv = toml::from_str(&contents).map_err(LoadError::parse(&path))?;
    Ok(Some((path, uv)))
}
