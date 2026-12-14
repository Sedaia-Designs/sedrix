# Changelog

All notable changes to this project are documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and this
project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Added

- A project model: a `build.py` creates a `Project`, edits typed configuration with
  `project.configure(T)` and applies plugins with `project.apply(...)`.
- Tasks with descriptions and dependencies, run in dependency order, with progress printed
  as each task starts, finishes or fails, and a clear error for unknown tasks or dependency
  cycles.
- `Version` for semantic versions (ordering, display form and base version), and `lazy(...)`
  values for settings that are only worked out when a task runs.
- A `sedaia-build [TASK ...]` command with `--project-dir`, `--list`, `--help` and
  `--version`; exit code 0 on success, 1 when a task fails and 2 for usage or configuration
  errors.
- Environment keys and secrets: `project.env(...)` and `project.secret(...)`, read from the
  process environment, `.env.local` and (secrets, macOS) the Keychain; tasks name the keys
  they need and every missing one is reported before anything runs; an `env` task lists them;
  a `Secret` never shows its value in text, errors, task output or JSON, and CI runs mask it.
