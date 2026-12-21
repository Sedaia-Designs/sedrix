#[cfg(feature = "testing")]
pub mod test;

pub mod file;
pub mod models;

use std::fs::File;
use std::io::Read;
use std::path::{Path, PathBuf};

/// Reads the file at `project_path` into a string.
pub fn read_file(file_path: &PathBuf) -> String {
    let mut file = File::open(file_path).expect("Failed to open file");
    let mut contents: String = String::new();
    file.read_to_string(&mut contents)
        .expect("Failed to read file");

    return contents
}
