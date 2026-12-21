use clap::Parser;
use std::path::PathBuf;

/// Command-line arguments for `sedrix`.
#[derive(Parser, Debug)]
#[command(name = "Sedrix")]
#[command(version)]
#[command(about = "Python Build system built in Rust")]
pub struct Args {
    /// Path to the project file to read
    #[arg(short, long, value_name("DIR/FILE"))]
    pub project: Option<PathBuf>,
}

// TODO: Write the command enum to run the appropriate commands when provided.
