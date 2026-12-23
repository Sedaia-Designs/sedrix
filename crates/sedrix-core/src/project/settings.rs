//! Parses the text of a `settings.sedrix.toml` or `pyproject.toml`.

use crate::models::sedrix::SedrixProject;
use crate::models::shared::ProjectType;
use crate::models::uv::{UvProject, UvWorkspace};
use toml::{Table, Value, de};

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

/// The `[tool.uv.workspace]` table of a settings file, if it has one.
pub(crate) fn uv_workspace(
    contents: &str,
    project_type: ProjectType,
) -> Result<Option<UvWorkspace>, de::Error> {
    match project_type {
        ProjectType::Sedrix => Ok(None),
        ProjectType::Uv => Ok(toml::from_str::<UvProject>(contents)?.workspace().cloned()),
    }
}

/// Keys that `[tool.sedrix]` can leave for `[project]` to supply.
///
/// Keep this and [`PYTHON_KEYS`] in step with the fields `parse_settings` fills in
/// from `[project]`.
const PROJECT_KEYS: [&str; 5] = ["name", "description", "version", "readme", "license"];

/// Keys that `[tool.sedrix.python]` can leave for `[project]` to supply.
const PYTHON_KEYS: [&str; 4] = ["requires-python", "classifiers", "scripts", "dynamic"];

/// The Sedrix keys a settings file actually sets, without any defaults.
pub(crate) fn settings_table(
    contents: &str,
    project_type: ProjectType,
) -> Result<Table, de::Error> {
    let mut file: Table = toml::from_str(contents)?;
    if project_type == ProjectType::Sedrix {
        return Ok(file);
    }

    let mut settings = match file.remove("tool") {
        Some(Value::Table(mut tool)) => match tool.remove("sedrix") {
            Some(Value::Table(sedrix)) => sedrix,
            _ => Table::new(),
        },
        _ => Table::new(),
    };
    if let Some(Value::Table(mut project)) = file.remove("project") {
        fill_gaps(&mut settings, &mut project, &PROJECT_KEYS);

        let python = settings
            .entry("python")
            .or_insert_with(|| Value::Table(Table::new()));
        if let Value::Table(python) = python {
            fill_gaps(python, &mut project, &PYTHON_KEYS);
        }
    }

    Ok(settings)
}

/// Moves each of `keys` that `settings` doesn't set over from `project`.
fn fill_gaps(settings: &mut Table, project: &mut Table, keys: &[&str]) {
    for key in keys {
        if let Some(value) = project.remove(*key) {
            settings.entry(*key).or_insert(value);
        }
    }
}
