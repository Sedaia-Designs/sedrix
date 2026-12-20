#[cfg(feature = "testing")]
pub mod test;

use std::fs::read_to_string;
use std::io;
use std::path::Path;

/// Adds two numbers, returning `None` if the result would overflow `u64`.
pub fn add(left: u64, right: u64) -> Option<u64> {
    left.checked_add(right)
}

/// Reads the file at `project_path` into a string.
pub fn read_file(project_path: impl AsRef<Path>) -> io::Result<String> {
    read_to_string(project_path)
}
