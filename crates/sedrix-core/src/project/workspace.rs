//! Decides which directories belong to a uv workspace, and checks its members' settings.

use crate::error::LoadError;
use crate::models::shared::ProjectType;
use crate::models::uv::UvWorkspace;
use crate::project::pyproject::read_pyproject;
use glob::{MatchOptions, Pattern};
use std::path::Path;

/// As in uv, `*` in `members` matches within a single directory level.
const MEMBERS: MatchOptions = MatchOptions {
    case_sensitive: true,
    require_literal_separator: true,
    require_literal_leading_dot: false,
};

/// As in uv, `*` in `exclude` also matches the directories below.
const EXCLUDE: MatchOptions = MatchOptions {
    require_literal_separator: false,
    ..MEMBERS
};

/// Finds the highest directory above `project` whose uv workspace includes it.
pub(crate) fn find_workspace_root(project: &Path) -> Result<Option<&Path>, LoadError> {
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

/// Checks that `member` has none of the settings that only its workspace's `root` may have.
pub(crate) fn check_member(member: &Path, root: &Path) -> Result<(), LoadError> {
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

/// Whether `workspace` includes the directory `member`, given relative to the workspace root.
///
/// Only compares paths, so it doesn't check that `member` exists or contains a project.
/// `config_path` is the file `workspace` came from, for errors.
///
/// # Errors
///
/// Returns [`LoadError::InvalidGlob`] if an entry in `members` or `exclude` isn't a valid glob.
pub(crate) fn is_member(
    workspace: &UvWorkspace,
    member: &Path,
    config_path: &Path,
) -> Result<bool, LoadError> {
    // Check both lists in full, so whether a bad glob is reported doesn't depend on `member`.
    let included = matches_any(&workspace.members, member, MEMBERS, config_path)?;
    let excluded = matches_any(&workspace.exclude, member, EXCLUDE, config_path)?;
    Ok(included && !excluded)
}

/// Whether any of `globs` matches `path`.
fn matches_any(
    globs: &[String],
    path: &Path,
    options: MatchOptions,
    config_path: &Path,
) -> Result<bool, LoadError> {
    let mut matched = false;
    for glob in globs {
        let pattern = Pattern::new(&normalize(glob)).map_err(|source| LoadError::InvalidGlob {
            path: config_path.to_path_buf(),
            glob: glob.clone(),
            source,
        })?;
        matched |= pattern.matches_path_with(path, options);
    }
    Ok(matched)
}

/// Resolves `.` and `..` in `glob` and drops extra slashes, so it can match a plain relative path.
fn normalize(glob: &str) -> String {
    let mut parts: Vec<&str> = Vec::new();
    for part in glob.split('/') {
        match part {
            "" | "." => {}
            ".." if parts.last().is_some_and(|last| *last != "..") => {
                parts.pop();
            }
            _ => parts.push(part),
        }
    }
    parts.join("/")
}
