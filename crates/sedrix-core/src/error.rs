//! Errors produced while loading a Sedrix project.

use std::fmt;
use std::io;
use std::path::PathBuf;

/// Anything that can go wrong while locating, reading and parsing a project's settings.
#[derive(Debug)]
pub enum LoadError {
    /// A settings file (or the working directory) could not be read.
    Io(io::Error),
    /// A settings file was not valid TOML, or a setting had the wrong type.
    Parse(toml::de::Error),
    /// Neither `settings.sedrix.toml` nor `pyproject.toml` exists in this directory.
    NoSettingsFile(PathBuf),
    /// The given file is not named `settings.sedrix.toml` or `pyproject.toml`.
    UnsupportedFile(PathBuf),
}

impl fmt::Display for LoadError {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        match self {
            LoadError::Io(e) => write!(f, "could not read settings file: {e}"),
            LoadError::Parse(e) => write!(f, "invalid settings file: {e}"),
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
            LoadError::Io(e) => Some(e),
            LoadError::Parse(e) => Some(e),
            LoadError::NoSettingsFile(_) => None,
            LoadError::UnsupportedFile(_) => None,
        }
    }
}

impl From<io::Error> for LoadError {
    fn from(e: io::Error) -> Self {
        LoadError::Io(e)
    }
}

impl From<toml::de::Error> for LoadError {
    fn from(e: toml::de::Error) -> Self {
        LoadError::Parse(e)
    }
}
