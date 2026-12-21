//! Reading `settings.sedrix.toml`.

use crate::models::project::SedrixProject;
use std::fs::File;
use std::io::Read;
use std::path::PathBuf;

/// Reads the file at `file_path` into a string.
pub fn file_to_string(file_path: &PathBuf) -> String {
    let mut file = File::open(file_path).expect("Failed to open file");
    let mut contents: String = String::new();

    file.read_to_string(&mut contents)
        .expect("Failed to read file");

    return contents
}

/// Parses the contents of a `settings.sedrix.toml` into a [`SedrixProject`].
pub fn parse(contents: &str) -> Result<SedrixProject, toml::de::Error> {
    toml::from_str(contents)
}

pub fn parse_uv(contents: &str) -> () {
    todo!("Write a parser for UV pyproject.toml, that returns the [SedrixProject] from the embedded version used in pyproject.toml. Until then this is an empty stub")
}