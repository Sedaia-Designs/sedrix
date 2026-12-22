//! Parses the text of a `settings.sedrix.toml` or `pyproject.toml`.

use crate::models::sedrix::SedrixProject;
use crate::models::shared::ProjectType;
use crate::models::uv::UvProject;
use toml::de;

/// Parses the text of one settings file, using the format of `project_type`.
///
/// - [`ProjectType::Sedrix`] reads the settings from the root of the file.
/// - [`ProjectType::Uv`] reads them from `[tool.sedrix]`, then fills the gaps from `[project]`.
///
/// Anything still unset gets its default. If a `pyproject.toml` has a `[tool.uv.workspace]`
/// table, uv's members are the child projects, so `include` is left empty.
///
/// # Errors
///
/// Returns a [`de::Error`] if `contents` is not valid TOML or a setting has the wrong type.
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

/// Parses `pyproject.toml`: `[tool.sedrix]` first, then `[project]` for keys it leaves out.
fn parse_settings_uv(contents: &str) -> Result<SedrixProject, de::Error> {
    let uv: UvProject = toml::from_str(contents)?;
    let is_workspace = uv.workspace().is_some();
    let mut settings = uv.tool.sedrix.unwrap_or_default();
    if is_workspace {
        settings.include.clear();
    }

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
