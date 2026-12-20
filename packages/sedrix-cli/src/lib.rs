use clap::Parser;
use std::path::PathBuf;

#[derive(Parser, Debug)]
#[command(version, about = "Add two unsigned integers", long_about = None)]
pub struct Args {
    #[arg(short, long)]
    pub project: PathBuf,
}
