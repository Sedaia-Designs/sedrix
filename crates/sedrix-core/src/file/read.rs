//! Reading files.

use std::io;
use std::path::Path;

/// Reads the file at `file_path` into a string.
///
/// # Errors
///
/// Returns an [`std::io::Error`] if the file cannot be opened or read.
pub fn file_to_string(file_path: &Path) -> io::Result<String> {
    std::fs::read_to_string(file_path)
}
