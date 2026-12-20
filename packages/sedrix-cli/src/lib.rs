use clap::Parser;
use std::path::PathBuf;

/// Command-line arguments for `sedrix-cli`.
#[derive(Parser, Debug)]
#[command(version, about = "Read a Sedrix project file", long_about = None)]
pub struct Args {
    /// Path to the project file to read
    #[arg(short, long)]
    pub project: PathBuf,
}
