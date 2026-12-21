use clap::Parser;
use std::path::PathBuf;

/// Command-line arguments for `sedrix`.
#[derive(Parser, Debug)]
#[command(version, about = "Read a Sedrix project file", long_about = None)]
pub struct Args {
    /// Path to the project file to read
    #[arg(short, long, value_name("FILE"))]
    pub project: Option<PathBuf>,
}
