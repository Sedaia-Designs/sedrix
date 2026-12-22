use pyo3::prelude::*;

/// Python bindings for `sedrix-core`, exposed as `sedrix._sedrix`.
#[pymodule]
mod _sedrix {
    use pyo3::exceptions::PyValueError;
    use pyo3::prelude::*;
    use sedrix_core::models::project as core;
    use sedrix_core::models::project::ProjectType;
    use sedrix_core::project::settings;

    /// `[plugins]` table.
    #[pyclass(frozen, name = "Plugins", module = "sedrix._sedrix")]
    struct Plugins(core::Plugins);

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
    struct Cache(core::Cache);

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
    struct Daemon(core::Daemon);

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

    /// Root of `settings.sedrix.toml`.
    #[pyclass(frozen, name = "SedrixProject", module = "sedrix._sedrix")]
    struct SedrixProject(core::SedrixProject);

    #[pymethods]
    impl SedrixProject {
        /// A project with every field at its default.
        #[new]
        fn new() -> Self {
            Self(core::SedrixProject::default())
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
        fn build_logic(&self) -> String {
            self.0.build_logic.clone()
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
