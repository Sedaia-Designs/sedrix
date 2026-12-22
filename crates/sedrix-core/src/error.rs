//! Errors produced while loading a Sedrix project.

use std::fmt;
use std::io;
use std::path::{Path, PathBuf};

/// Anything that can go wrong while locating, reading and parsing a project's settings.
#[derive(Debug)]
pub enum LoadError {
    /// The current directory could not be found.
    CurrentDir(io::Error),
    /// A settings file could not be read.
    Io {
        /// The path that could not be read.
        path: PathBuf,
        /// The underlying error.
        source: io::Error,
    },
    /// A settings file was not valid TOML, or a setting had the wrong type.
    Parse {
        /// The invalid file, or the project directory if its files are only invalid combined.
        path: PathBuf,
        /// The underlying error, including the line and column if known.
        source: toml::de::Error,
    },
    /// An entry in `[tool.uv.workspace]` was not a valid glob.
    InvalidGlob {
        /// The `pyproject.toml` containing the entry.
        path: PathBuf,
        /// The entry, as written.
        glob: String,
        /// The underlying error.
        source: glob::PatternError,
    },
    /// A workspace member has Sedrix settings, which only the root may have.
    SettingsInMember {
        /// The member's `settings.sedrix.toml`, or its `pyproject.toml` with `[tool.sedrix]`.
        path: PathBuf,
        /// The root directory of the workspace.
        root: PathBuf,
    },
    /// A workspace member has a `[tool.uv.workspace]` table of its own.
    NestedWorkspace {
        /// The member's `pyproject.toml`.
        path: PathBuf,
        /// The root directory of the outer workspace.
        root: PathBuf,
    },
    /// Neither `settings.sedrix.toml` nor `pyproject.toml` exists in this directory.
    NoSettingsFile(PathBuf),
    /// The given file is not named `settings.sedrix.toml` or `pyproject.toml`.
    UnsupportedFile(PathBuf),
}

impl fmt::Display for LoadError {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        match self {
            LoadError::CurrentDir(e) => write!(f, "could not find the current directory: {e}"),
            LoadError::Io { path, source } => {
                write!(f, "could not read {}: {source}", path.display())
            }
            LoadError::Parse { path, source } => {
                write!(f, "invalid settings in {}: {source}", path.display())
            }
            LoadError::InvalidGlob { path, glob, source } => {
                write!(
                    f,
                    "invalid workspace glob `{glob}` in {}: {source}",
                    path.display()
                )
            }
            LoadError::SettingsInMember { path, root } => write!(
                f,
                "{} has Sedrix settings, but only the workspace root may have them: {}",
                path.display(),
                root.display()
            ),
            LoadError::NestedWorkspace { path, root } => write!(
                f,
                "{} has a [tool.uv.workspace] table, but is already in the workspace at {}",
                path.display(),
                root.display()
            ),
            LoadError::NoSettingsFile(dir) => {
                write!(f, "no settings file found in {}", dir.display())
            }
            LoadError::UnsupportedFile(dir) => {
                write!(f, "{} is an unsupported settings file", dir.display())
            }
        }
    }
}

impl std::error::Error for LoadError {
    fn source(&self) -> Option<&(dyn std::error::Error + 'static)> {
        match self {
            LoadError::CurrentDir(e) => Some(e),
            LoadError::Io { source, .. } => Some(source),
            LoadError::Parse { source, .. } => Some(source),
            LoadError::InvalidGlob { source, .. } => Some(source),
            LoadError::SettingsInMember { .. } => None,
            LoadError::NestedWorkspace { .. } => None,
            LoadError::NoSettingsFile(_) => None,
            LoadError::UnsupportedFile(_) => None,
        }
    }
}

// There are no `From` impls for the underlying errors, as `?` would lose the path.
impl LoadError {
    /// Wraps an error from reading `path`, for use with `map_err`.
    pub(crate) fn io(path: &Path) -> impl FnOnce(io::Error) -> Self {
        move |source| LoadError::Io {
            path: path.to_path_buf(),
            source,
        }
    }

    /// Wraps an error from parsing `path`, for use with `map_err`.
    pub(crate) fn parse(path: &Path) -> impl FnOnce(toml::de::Error) -> Self {
        move |source| LoadError::Parse {
            path: path.to_path_buf(),
            source,
        }
    }
}
