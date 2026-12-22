use pyo3::prelude::*;

/// Python bindings for `sedrix-core`, exposed as `sedrix._sedrix`.
#[pymodule]
mod _sedrix {
    use pyo3::exceptions::PyValueError;
    use pyo3::prelude::*;
    use sedrix_core::models::shared::{License, ProjectType, Readme};
    use sedrix_core::models::{cache, child_projects, daemon, plugins, python, sedrix};
    use sedrix_core::project::settings;
    use std::collections::BTreeMap;
    use std::path::PathBuf;

    /// `include` entry with an explicit name.
    #[pyclass(frozen, name = "SedrixChild", module = "sedrix._sedrix")]
    struct SedrixChild(child_projects::SedrixChild);

    #[pymethods]
    impl SedrixChild {
        #[getter]
        fn name(&self) -> String {
            self.0.name.clone()
        }

        #[getter]
        fn path(&self) -> PathBuf {
            self.0.path.clone()
        }

        fn __repr__(&self) -> String {
            format!("{:?}", self.0)
        }
    }

    /// An `include` entry: a glob, or a child with an explicit name.
    #[derive(IntoPyObject)]
    enum Include {
        Glob(String),
        Child(SedrixChild),
    }

    impl From<child_projects::Include> for Include {
        fn from(include: child_projects::Include) -> Self {
            match include {
                child_projects::Include::Glob(glob) => Self::Glob(glob),
                child_projects::Include::Child(child) => Self::Child(SedrixChild(child)),
            }
        }
    }

    /// `[plugins]` table.
    #[pyclass(frozen, name = "Plugins", module = "sedrix._sedrix")]
    struct Plugins(plugins::Plugins);

    #[pymethods]
    impl Plugins {
        #[getter]
        fn index(&self) -> Vec<String> {
            self.0.index.clone()
        }

        fn __repr__(&self) -> String {
            format!("{:?}", self.0)
        }
    }

    /// `[cache]` table.
    #[pyclass(frozen, name = "Cache", module = "sedrix._sedrix")]
    struct Cache(cache::Cache);

    #[pymethods]
    impl Cache {
        #[getter]
        fn enabled(&self) -> bool {
            self.0.enabled
        }

        #[getter]
        fn dir(&self) -> String {
            self.0.dir.clone()
        }

        fn __repr__(&self) -> String {
            format!("{:?}", self.0)
        }
    }

    /// `[daemon]` table.
    #[pyclass(frozen, name = "Daemon", module = "sedrix._sedrix")]
    struct Daemon(daemon::Daemon);

    #[pymethods]
    impl Daemon {
        #[getter]
        fn enabled(&self) -> bool {
            self.0.enabled
        }

        /// Idle timeout in minutes.
        #[getter]
        fn idle_timeout(&self) -> u32 {
            self.0.idle_timeout
        }

        fn __repr__(&self) -> String {
            format!("{:?}", self.0)
        }
    }

    /// `[python]` table.
    #[pyclass(frozen, name = "PythonSettings", module = "sedrix._sedrix")]
    struct PythonSettings(python::PythonSettings);

    #[pymethods]
    impl PythonSettings {
        #[getter]
        fn requires_python(&self) -> Option<String> {
            self.0.requires_python.clone()
        }

        #[getter]
        fn classifiers(&self) -> Option<Vec<String>> {
            self.0.classifiers.clone()
        }

        #[getter]
        fn scripts(&self) -> Option<BTreeMap<String, String>> {
            self.0.scripts.clone()
        }

        #[getter]
        fn dynamic(&self) -> Option<Vec<String>> {
            self.0.dynamic.clone()
        }

        fn __repr__(&self) -> String {
            format!("{:?}", self.0)
        }
    }

    /// A setting that is either a string or a table of strings.
    #[derive(IntoPyObject)]
    enum StringOrTable {
        String(String),
        Table(BTreeMap<&'static str, String>),
    }

    impl From<Readme> for StringOrTable {
        fn from(readme: Readme) -> Self {
            let (key, value, content_type) = match readme {
                Readme::Path(path) => return Self::String(path),
                Readme::File { file, content_type } => ("file", file, content_type),
                Readme::Text { text, content_type } => ("text", text, content_type),
            };
            let mut table = BTreeMap::from([(key, value)]);
            table.extend(content_type.map(|t| ("content-type", t)));
            Self::Table(table)
        }
    }

    impl From<License> for StringOrTable {
        fn from(license: License) -> Self {
            match license {
                License::Spdx(expression) => Self::String(expression),
                License::File { file } => Self::Table(BTreeMap::from([("file", file)])),
                License::Text { text } => Self::Table(BTreeMap::from([("text", text)])),
            }
        }
    }

    /// Root of `settings.sedrix.toml`.
    #[pyclass(frozen, name = "SedrixProject", module = "sedrix._sedrix")]
    struct SedrixProject(sedrix::SedrixProject);

    #[pymethods]
    impl SedrixProject {
        /// A project with every field at its default.
        #[new]
        fn new() -> Self {
            Self(sedrix::SedrixProject::default())
        }

        /// Parse the text of a `settings.sedrix.toml`.
        #[staticmethod]
        fn from_toml(contents: &str) -> PyResult<Self> {
            settings::parse_settings(contents, ProjectType::Sedrix)
                .map(Self)
                .map_err(|e| PyValueError::new_err(e.to_string()))
        }

        #[getter]
        fn name(&self) -> Option<String> {
            self.0.name.clone()
        }

        #[getter]
        fn description(&self) -> Option<String> {
            self.0.description.clone()
        }

        #[getter]
        fn version(&self) -> Option<String> {
            self.0.version.clone()
        }

        #[getter]
        fn readme(&self) -> Option<StringOrTable> {
            self.0.readme.clone().map(Into::into)
        }

        #[getter]
        fn license(&self) -> Option<StringOrTable> {
            self.0.license.clone().map(Into::into)
        }

        #[getter]
        fn build_logic(&self) -> String {
            self.0.build_logic.clone()
        }

        #[getter]
        fn include(&self) -> Vec<Include> {
            self.0.include.iter().cloned().map(Into::into).collect()
        }

        #[getter]
        fn python(&self) -> PythonSettings {
            PythonSettings(self.0.python.clone())
        }

        #[getter]
        fn plugins(&self) -> Plugins {
            Plugins(self.0.plugins.clone())
        }

        #[getter]
        fn cache(&self) -> Cache {
            Cache(self.0.cache.clone())
        }

        #[getter]
        fn daemon(&self) -> Daemon {
            Daemon(self.0.daemon.clone())
        }

        fn __repr__(&self) -> String {
            format!("{:?}", self.0)
        }
    }
}
