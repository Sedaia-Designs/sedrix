use clap::Parser;
use sedrix::Args;
use sedrix_core::project::{LoadedProject, load_project};
use std::process::ExitCode;

// For this application, args are not required to be declared in the function parameters;
// instead they're defined in a struct (see `Args`), then loaded in below.
fn main() -> ExitCode {
    let args = Args::parse();
    // Uses the path the user gave, or the folder the application was run from.
    let LoadedProject { project, warnings } = match load_project(args.project) {
        Ok(loaded) => loaded,
        Err(err) => {
            eprintln!("sedrix: {err}");
            return ExitCode::FAILURE;
        }
    };

    for warning in &warnings {
        eprintln!("sedrix: warning: {warning}");
    }

    // TEST BLOCK, NOT FOR THE ACTUAL FINAL PROGRAM
    if let Some(name) = &project.name {
        println!("Name: {name}");
    }
    if let Some(version) = &project.version {
        println!("Version: {version}");
    }
    println!("Build Logic: {}", project.build_logic);

    // Return the exit code.
    ExitCode::SUCCESS
}
