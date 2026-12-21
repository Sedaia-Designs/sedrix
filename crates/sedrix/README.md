# sedrix

The Sedrix command-line binary. This is the main way users interact with Sedrix, and it is invoked from the terminal.

It is a thin layer: it parses arguments (via `clap`) and hands the work to [`sedrix-core`](../sedrix-core). Argument definitions live in `src/lib.rs` (`Args`) so they can be tested without running the binary.

## Usage

```sh
cargo run -- --project <PROJECT>
```

Currently the binary reads the given project file and prints its contents.

## Layout

- `src/main.rs`: entry point.
- `src/lib.rs`: CLI argument definitions.
- `tests/`: argument parsing tests.
