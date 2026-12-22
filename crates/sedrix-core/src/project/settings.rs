// Parses settings.sedrix.toml or pyproject.toml

use crate::models::project::SedrixProject;
use crate::models::shared::ProjectType;
use crate::models::uv::UvProject;
use toml::de;

/// Parses project settings from the provided contents according to the given project type.
///
/// This function dispatches to the appropriate parser based on `project_type`:
/// - [`ProjectType::Sedrix`] uses the Sedrix settings parser.
/// - [`ProjectType::Uv`] uses the UV settings parser.
///
/// # Arguments
///
/// * `contents` - The raw settings file contents to parse.
/// * `project_type` - The type of project whose settings format should be used.
///
/// # Returns
///
/// Returns a [`SedrixProject`] if parsing succeeds.
///
/// # Errors
///
/// Returns a [`de::Error`] if the contents cannot be parsed as the specified project type.
pub fn parse_settings(
    contents: &str,
    project_type: ProjectType,
) -> Result<SedrixProject, de::Error> {
    match project_type {
        ProjectType::Sedrix => parse_settings_sedrix(contents),
        ProjectType::Uv => parse_settings_uv(contents),
    }
}

fn parse_settings_sedrix(contents: &str) -> Result<SedrixProject, de::Error> {
    toml::from_str(contents)
}

/// Handles the loading and parsing of the Sedrix config from UV Projects
fn parse_settings_uv(contents: &str) -> Result<SedrixProject, de::Error> {
    let uv: UvProject = toml::from_str(contents)?;
    let mut settings = uv.tool.sedrix.unwrap_or_default();

    settings.name = settings.name.or(uv.project.name);
    settings.description = settings.description.or(uv.project.description);
    settings.version = settings.version.or(uv.project.version);
    settings.readme = settings.readme.or(uv.project.readme);
    settings.license = settings.license.or(uv.project.license);

    let python = &mut settings.python;
    python.requires_python = python.requires_python.take().or(uv.project.requires_python);
    python.classifiers = python.classifiers.take().or(uv.project.classifiers);
    python.scripts = python.scripts.take().or(uv.project.scripts);
    python.dynamic = python.dynamic.take().or(uv.project.dynamic);

    Ok(settings)
}
