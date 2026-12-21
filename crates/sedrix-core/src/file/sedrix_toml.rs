//! Reading `settings.sedrix.toml`.

use crate::models::project::SedrixProject;

/// Parses the contents of a `settings.sedrix.toml` into a [`SedrixProject`].
pub fn parse(contents: &str) -> Result<SedrixProject, toml::de::Error> {
    toml::from_str(contents)
}
