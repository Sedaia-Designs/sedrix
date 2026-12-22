# sedrix

The Sedrix command-line binary. This is the main way users interact with Sedrix, and it is invoked from the terminal.

It is a thin layer: it parses arguments (via `clap`) and hands the work to [`sedrix-core`](../sedrix-core). Argument definitions live in `src/lib.rs` (`Args`) so they can be tested without running the binary.

## Usage

```sh
cargo run -- --project <DIR/FILE>
```

`--project` (`-p`) takes a project directory, or a single `settings.sedrix.toml` or `pyproject.toml`. Without it, Sedrix searches the current directory and its parents for the build root, and uses the current directory if there is none.

Currently the binary loads the project's settings and prints its name and version, when set, and its build logic directory. Problems with the settings, such as a key set in both files, are printed as warnings.

## Layout

- `src/main.rs`: entry point.
- `src/lib.rs`: CLI argument definitions.
- `tests/`: argument parsing and project discovery tests.
