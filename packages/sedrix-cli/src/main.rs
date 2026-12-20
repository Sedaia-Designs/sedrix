use clap::Parser;
use sedrix_core::add;
use std::process::ExitCode;

#[derive(Parser, Debug)]
#[command(version, about = "Add two unsigned integers", long_about = None)]
struct Args {
    /// First number to add
    first: u64,

    /// Second number to add
    second: u64,
}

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

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn parses_two_numbers() {
        let args = Args::try_parse_from(["sedrix-cli", "2", "3"]).unwrap();
        assert_eq!((args.first, args.second), (2, 3));
    }

    #[test]
    fn rejects_negative_and_missing() {
        assert!(Args::try_parse_from(["sedrix-cli", "-1", "3"]).is_err());
        assert!(Args::try_parse_from(["sedrix-cli", "1"]).is_err());
    }
}
