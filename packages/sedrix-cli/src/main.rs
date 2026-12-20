use clap::Parser;
use sedrix_cli::Args;
use sedrix_core::add;
use std::process::ExitCode;

// For this application, args are not required to be declared in the function parameters;
// instead they're defined in a struct like above, then loaded in below.
fn main() -> ExitCode {
    let args: Args = Args::parse();

    match add(args.first, args.second) {
        Some(sum) => {
            println!("{sum}");
            ExitCode::SUCCESS
        }
        None => {
            eprintln!("error: {} + {} overflows u64", args.first, args.second);
            ExitCode::FAILURE
        }
    }
}
