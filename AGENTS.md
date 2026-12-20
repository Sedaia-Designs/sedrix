# Agent Guidelines

Guidelines for AI agents working in this Rust project.

## Project Basics

- Language: Rust (2021 edition or later, see `Cargo.toml`).
- Build with `cargo build`, test with `cargo test`.
- Prefer the standard library and existing dependencies before adding new crates.

## Code Style

- Format all code with `cargo fmt` before finishing a task.
- Code must pass `cargo clippy -- -D warnings`.
- Follow standard Rust naming: `snake_case` for functions and variables, `CamelCase` for types, `SCREAMING_SNAKE_CASE` for constants.
- Avoid `unwrap()` and `expect()` in non-test code; propagate errors with `Result` and `?`.
- Avoid `unsafe` unless necessary, and document why it is sound with a `// SAFETY:` comment.
- Add doc comments (`///`) to public items.

## Testing

- Add or update tests for any behavior you change.
- Run `cargo test` and make sure it passes before considering a task complete.

## Commit Messages

All commit messages **must** follow this schema:

```
[Type: module] Description
```

- **Type** (required): the kind of change, e.g. `Feat`, `Fix`, `Refactor`, `Docs`, `Test`, `Chore`.
- **module** (optional): the part of the codebase affected. If the change is not specific to one module, omit it, along with the colon, and write `[Type] Description`.
- **Description** (required): a short, imperative summary of the change (e.g. "Add config parser", not "Added config parser").

### Examples

```
[Feat: parser] Add support for nested expressions
[Fix: cli] Handle missing config file
[Docs] Update README with build instructions
[Chore] Bump dependencies
```

### Rules

- Keep the first line concise (aim for 72 characters or fewer).
- One logical change per commit.
- Do not use any other commit message format.
