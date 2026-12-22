//! Decides which directories belong to a uv workspace.

use crate::error::LoadError;
use crate::models::uv::UvWorkspace;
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
