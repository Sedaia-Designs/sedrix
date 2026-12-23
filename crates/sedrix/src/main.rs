use clap::Parser;
use sedrix::{Args, Command};
use sedrix_core::project::{LoadedProject, load_project};
use std::process::ExitCode;

// The command-line arguments are defined by `Args` in `lib.rs`.
fn main() -> ExitCode {
    let args = Args::parse();
    // TODO: Load and print the project tree.
    if let Some(Command::Projects) = args.command {
        eprintln!("sedrix: the `projects` command is not implemented yet");
        return ExitCode::FAILURE;
    }

    // Uses the path the user gave, or finds the build root from the folder the application was run from.
    let LoadedProject {
        project, warnings, ..
    } = match load_project(args.project) {
        Ok(loaded) => loaded,
        Err(err) => {
            eprintln!("sedrix: {err}");
            return ExitCode::FAILURE;
        }
    };

    for warning in &warnings {
        eprintln!("sedrix: warning: {warning}");
    }

    // TODO: Temporary output for testing; replace once Sedrix can run tasks.
    if let Some(name) = &project.name {
        println!("Name: {name}");
    }
    if let Some(version) = &project.version {
        println!("Version: {version}");
    }
    println!("Build Logic: {}", project.build_logic);

    ExitCode::SUCCESS
}
