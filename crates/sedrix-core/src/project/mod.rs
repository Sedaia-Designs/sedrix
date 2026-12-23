//! Finds, reads and combines the settings files that define a project.

pub mod discovery;
mod load;
mod merge;
mod pyproject;
pub mod settings;
pub mod tree;
pub mod warning;
mod workspace;

pub use load::{LoadedProject, load_project};
