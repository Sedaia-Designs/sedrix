//! The Sedrix engine, shared by the `sedrix` command and the Python bindings.

#[cfg(feature = "testing")]
pub mod test;

pub mod error;
pub mod file;
pub mod models;
pub mod project;
