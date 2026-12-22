//! Utilities for discovering and detecting Sedrix paths.

use crate::error::LoadError;
use crate::file::read::file_to_string;
use crate::models::shared::ProjectType;
use crate::models::uv::UvProject;
use crate::project::workspace::is_member;
use std::path::{Path, PathBuf};

/// Finds the root directory of the build containing `active_dir`, or the current
/// directory if `active_dir` is `None`.
///
/// The nearest directory with a settings file, starting from `active_dir` and going up, is
/// the current project. If a `[tool.uv.workspace]` above it lists it as a member, that
/// workspace is the root, or the highest one if there are several. Otherwise the project is
/// its own root. Returns `None` if there are no settings files.
///
/// # Errors
///
/// - [`LoadError::CurrentDir`] if the current directory is needed but can't be found.
/// - [`LoadError::Io`] if `active_dir` doesn't exist or a file can't be read.
/// - [`LoadError::Parse`] if the `pyproject.toml` of the project, or of any directory above
///   it, isn't valid.
/// - [`LoadError::InvalidGlob`] if a workspace above the project has an invalid glob.
/// - [`LoadError::SettingsInMember`] if the project is a workspace member with a
///   `settings.sedrix.toml` or a `[tool.sedrix]` table.
/// - [`LoadError::NestedWorkspace`] if the project, or the workspace it is in, is a member of
///   a workspace but has its own `[tool.uv.workspace]` table.
pub fn discover_project_root(active_dir: Option<&Path>) -> Result<Option<PathBuf>, LoadError> {
    let start = match active_dir {
        // Membership compares paths, so `..` and symlinks have to be resolved first.
        Some(path) => path.canonicalize().map_err(LoadError::io(path))?,
        None => std::env::current_dir().map_err(LoadError::CurrentDir)?,
    };

    let Some(project) = start
        .ancestors()
        .find(|dir| !ProjectType::detect(dir).is_empty())
    else {
        return Ok(None);
    };
    // Report an invalid project here, instead of loading a workspace above it.
    read_pyproject(project)?;

    let Some(root) = find_workspace_root(project)? else {
        return Ok(Some(project.to_path_buf()));
    };
    check_member(project, root)?;
    // The root can be a member too, of a workspace that doesn't list `project` itself.
    if let Some(outer) = find_workspace_root(root)? {
        check_member(root, outer)?;
    }
    Ok(Some(root.to_path_buf()))
}

/// Checks that `member` has none of the settings that only its workspace's `root` may have.
fn check_member(member: &Path, root: &Path) -> Result<(), LoadError> {
    let pyproject = read_pyproject(member)?;
    if let Some((path, uv)) = &pyproject
        && uv.workspace().is_some()
    {
        return Err(LoadError::NestedWorkspace {
            path: path.clone(),
            root: root.to_path_buf(),
        });
    }

    let settings = member.join(ProjectType::Sedrix.settings_file());
    let path = if settings.is_file() {
        settings
    } else {
        match pyproject {
            Some((path, uv)) if uv.sedrix().is_some() => path,
            _ => return Ok(()),
        }
    };
    Err(LoadError::SettingsInMember {
        path,
        root: root.to_path_buf(),
    })
}

/// Finds the highest directory above `project` whose uv workspace includes it.
fn find_workspace_root(project: &Path) -> Result<Option<&Path>, LoadError> {
    let mut root = None;
    for dir in project.ancestors().skip(1) {
        let Some((path, uv)) = read_pyproject(dir)? else {
            continue;
        };
        if let Some(workspace) = uv.workspace()
            && let Ok(member) = project.strip_prefix(dir)
            && is_member(workspace, member, &path)?
        {
            root = Some(dir);
        }
    }
    Ok(root)
}

/// Reads the `pyproject.toml` in `dir` and returns it with its path, or `None` if there isn't one.
fn read_pyproject(dir: &Path) -> Result<Option<(PathBuf, UvProject)>, LoadError> {
    let path = dir.join(ProjectType::Uv.settings_file());
    if !path.is_file() {
        return Ok(None);
    }
    let contents = file_to_string(&path).map_err(LoadError::io(&path))?;
    let uv = toml::from_str(&contents).map_err(LoadError::parse(&path))?;
    Ok(Some((path, uv)))
}
