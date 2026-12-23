use clap::{Parser, Subcommand};
use std::path::PathBuf;

/// Command-line arguments for `sedrix`.
#[derive(Parser, Debug)]
#[command(name = "Sedrix")]
#[command(version)]
#[command(about = "Python Build system built in Rust")]
pub struct Args {
    /// Project directory or settings file to load; defaults to the build containing the current directory
    #[arg(short, long, global = true, value_name("DIR/FILE"))]
    pub project: Option<PathBuf>,

    /// The command to run, if one was given.
    #[command(subcommand)]
    pub command: Option<Command>,
}

/// The commands `sedrix` can run.
#[derive(Subcommand, Debug, Clone, PartialEq, Eq)]
pub enum Command {
    /// List the projects in the build
    Projects,
}
