use clap::Parser;
use sedrix::Args;
use sedrix_core::read_file;

// For this application, args are not required to be declared in the function parameters;
// instead they're defined in a struct (see `Args`), then loaded in below.
fn main() {
    let args = Args::parse();

    println!("{}", read_file(&args.project));
}
