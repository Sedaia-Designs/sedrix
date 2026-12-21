use clap::Parser;
use sedrix::Args;
use sedrix_core::file::read::file_to_string;

// For this application, args are not required to be declared in the function parameters;
// instead they're defined in a struct (see `Args`), then loaded in below.
fn main() {
    let args = Args::parse();

    println!("{}", file_to_string(&args.project));
}
