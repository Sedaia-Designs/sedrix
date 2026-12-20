use clap::Parser;
use sedrix_cli::Args;
use sedrix_core::test::fixture_path;
use std::fs;

#[test]
fn parses_project_path_and_reads_file() {
    let path = fixture_path("file_read_test.txt");
    let path_str = path.to_str().expect("fixture path is valid UTF-8");

    let args = Args::try_parse_from(["sedrix-cli", "--project", path_str]).unwrap();
    assert_eq!(args.project, path);

    let contents = fs::read_to_string(&args.project).unwrap();
    assert_eq!(contents.trim_end(), "I am a silly little cat");
}

#[test]
fn accepts_short_flag() {
    let path = fixture_path("file_read_test.txt");
    let path_str = path.to_str().expect("fixture path is valid UTF-8");

    let args = Args::try_parse_from(["sedrix-cli", "-p", path_str]).unwrap();
    assert_eq!(args.project, path);
}

#[test]
fn rejects_missing_project() {
    assert!(Args::try_parse_from(["sedrix-cli"]).is_err());
}

#[test]
fn nonexistent_file_fails_to_read() {
    let args = Args::try_parse_from(["sedrix-cli", "--project", "does_not_exist.txt"]).unwrap();
    assert!(fs::read_to_string(&args.project).is_err());
}
