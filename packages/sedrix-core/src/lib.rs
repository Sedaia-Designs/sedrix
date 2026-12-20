#[cfg(feature = "testing")]
pub mod test;

use std::path::PathBuf;
use std::fs::read_to_string;

/// Adds two numbers, returning `None` if the result would overflow `u64`.
pub fn add(left: u64, right: u64) -> Option<u64> {
    left.checked_add(right)
}

pub fn read_file(project_path: PathBuf) {
    let content = read_to_string(project_path)
        .expect("Should have been able to read the file");

    println!("{}", content);
}