// Parses the settings.sedrix.toml

use std::path::*;
use crate::file::read::{file_to_string, parse_settings};
use crate::models::project::SedrixProject;

pub fn load_project(project_path: String) -> SedrixProject {
    // TODO: Add logic that uses the appropriate parser, using `parse_uv` from file::read
    let filename = Path::new(&project_path).file_name();
    let path = PathBuf::from(&project_path);

    let contents = file_to_string(&path);
    parse_settings(&contents).expect("Failed to parse settings")
}
