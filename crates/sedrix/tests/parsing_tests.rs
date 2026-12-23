use clap::Parser;
use sedrix::{Args, Command};
use sedrix_core::test::fixture_path;
use std::fs;

#[test]
fn parses_project_path_and_reads_file() {
    let path = fixture_path("file_read_test.txt");
    let path_str = path.to_str().expect("fixture path is valid UTF-8");

    let args = Args::try_parse_from(["sedrix", "--project", path_str]).unwrap();
    assert_eq!(args.project.as_deref(), Some(path.as_path()));

    let contents = fs::read_to_string(args.project.as_ref().unwrap()).unwrap();
    assert_eq!(contents.trim_end(), "I am a silly little cat");
}

#[test]
fn accepts_short_flag() {
    let path = fixture_path("file_read_test.txt");
    let path_str = path.to_str().expect("fixture path is valid UTF-8");

    let args = Args::try_parse_from(["sedrix", "-p", path_str]).unwrap();
    assert_eq!(args.project.as_deref(), Some(path.as_path()));
}

#[test]
fn project_is_optional() {
    let args = Args::try_parse_from(["sedrix"]).unwrap();
    assert!(args.project.is_none());
}

#[test]
fn nonexistent_file_fails_to_read() {
    let args = Args::try_parse_from(["sedrix", "--project", "does_not_exist.txt"]).unwrap();
    assert!(fs::read_to_string(args.project.as_ref().unwrap()).is_err());
}

#[test]
fn command_is_optional() {
    let args = Args::try_parse_from(["sedrix"]).unwrap();
    assert_eq!(args.command, None);
}

#[test]
fn project_is_accepted_on_both_sides_of_the_projects_command() {
    for argv in [
        ["sedrix", "--project", "app", "projects"],
        ["sedrix", "projects", "--project", "app"],
    ] {
        let args = Args::try_parse_from(argv).unwrap();
        assert_eq!(args.command, Some(Command::Projects));
        assert_eq!(args.project.as_deref(), Some("app".as_ref()));
    }
}
