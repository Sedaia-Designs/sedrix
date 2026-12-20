use clap::Parser;
use sedrix_cli::Args;
use sedrix_core::read_file;
use std::process::ExitCode;

// For this application, args are not required to be declared in the function parameters;
// instead they're defined in a struct (see `Args`), then loaded in below.
fn main() -> ExitCode {
    let args = Args::parse();

    match read_file(&args.project) {
        Ok(contents) => {
            println!("{contents}");
            ExitCode::SUCCESS
        }
        Err(err) => {
            eprintln!("error: cannot read {}: {err}", args.project.display());
            ExitCode::FAILURE
        }
    }
}
