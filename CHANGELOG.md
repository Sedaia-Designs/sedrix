# Changelog

All notable changes to this project are documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and this
project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [0.3.0] - Unreleased

An experimental rewrite of Sedrix in Rust, starting again from project loading. It does not run
builds yet and is not a replacement for 0.2.0.

### Added

- A Rust `sedrix` command that loads a project and prints its name and version, when set, and
  its build logic directory. It reads the directory or settings file given with `--project`
  (`-p`), or else finds the build root.
- Build root discovery: the nearest directory with a `settings.sedrix.toml` or `pyproject.toml`,
  starting from the current directory and going up, is the project. If a `[tool.uv.workspace]`
  above it lists it as a member, that workspace is the build root; otherwise the project is.
- Errors for a workspace member with its own Sedrix settings or `[tool.uv.workspace]`, and for an
  invalid glob in `[tool.uv.workspace]`, when running from inside a member.
- A `settings.sedrix.toml` settings file with `name`, `description`, `version` (the
  package version), `readme`, `license` and `build-logic` keys, and `[python]`, `[plugins]`,
  `[cache]` and `[daemon]` tables. `[python]` holds `requires-python`,
  `classifiers`, `scripts` and `dynamic`. Every key is optional. Apart from `name`, `version`
  and `python.dynamic`, they are read but have no effect yet.
- An `include` setting listing child projects, each a path or glob, or a table with a `name` and
  `path`. It is read but has no effect yet. If `pyproject.toml` has a `[tool.uv.workspace]`,
  that takes priority: `include` is ignored in both files, with a warning.
- Project detection: `settings.sedrix.toml` is used first, then `pyproject.toml`. A
  `pyproject.toml` takes its settings from `[tool.sedrix]`, and a missing `name`,
  `description`, `version`, `readme`, `license` or `[python]` key from `[project]`.
- Errors for a missing, unreadable, invalid or unsupported settings file, naming the path.
- Warnings for a setting that is in both `settings.sedrix.toml` and `pyproject.toml`, and for a
  project with no `name` or no `version`. A `version` listed in `python.dynamic` is not missing.
- Python bindings in the `sedrix` package: `SedrixProject`, with `from_toml` to parse the text
  of a settings file, its `SedrixChild` entries, and its `PythonSettings`, `Plugins`, `Cache` and
  `Daemon` tables, with type stubs.

### Changed

- Sedrix is built from source with Cargo. The `sedrix` Python package now holds only the
  bindings above, is built with maturin and no longer provides the `sedrix` command.
- Projects are described by a TOML settings file instead of a `build.py`; a 0.2.0 `build.py` is
  not read.
- The `--project-dir` option is now `--project`.
- The Python package supports Python 3.11 or newer (previously 3.13 or newer).

### Removed

- Running tasks, including task dependencies, per-task flags and help, and `--list`.
- The `build.py` API: `Project`, typed configuration, plugins, `Version` and `lazy(...)`.
- Environment keys and secrets, including `.env.local`, the macOS Keychain, CI masking and the
  `env` task.
- The Blender extension plugin and toolchain: the `manifest`, `validate` and `build` tasks.
- The changelog, git and release plugins: the `changelog`, `git-check` and `release-plan` tasks.
- Forgejo and GitHub publishing: the `publish-forgejo` and `publish-github` tasks.

## [0.2.0] - 2026-12-14

### Added

- `sedrix <task> --help` (or `-h`) shows a task's description, dependencies, environment keys
  and flags without running anything.
- `release.Release.artifacts` accepts lazy paths, resolved when the release plan is made.

### Changed

- The tool is renamed Sedrix. Install it as `sedrix`, run the `sedrix` command and import from
  the `sedrix` package; a `build.py` written for 0.1.0 must change its `sedaia_build` imports.
- `SedaiaBuildError` is now `SedrixError`.
- The Blender tools cache folder is set with `SEDRIX_CACHE` instead of `SEDAIA_BUILD_CACHE`, and
  the default cache folder is named `sedrix`, so tools cached by 0.1.0 are downloaded again.
- Secrets in the macOS Keychain are read from the service `sedrix` instead of `sedaia-build`;
  move stored secrets to the new service.
- Generated `blender_manifest.toml` headers and the HTTP `User-Agent` name `sedrix`; rerun
  `sedrix manifest` to refresh a checked-in manifest.
- `validate` and `build` now fail, before any download or Blender command, when
  `blender.Toolchain.blender` is outside the extension's `blender_version_min` to
  `blender_version_max` range (the maximum is exclusive), as `release-plan` already did; the
  range error from `release-plan` is now a `BuildError`.
- The repository moved to `Sedaia-Designs/sedrix`.
- `help` can no longer be used as a task option name.

### Fixed

- `build.py` is compiled from source on every run, so an edit is never hidden by a stale
  bytecode cache.

## [0.1.0] - 2026-12-14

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
- Per-task flags: a task declares boolean `Option`s, the command line passes them after the
  task name (`sedaia-build manifest --check`), `project.option(name)` reads them while the task
  runs, and `--list` shows them under each task; undeclared flags are reported before anything
  runs.
- A Blender extension plugin: `project.apply(blender.Extension)` and
  `project.configure(blender.Extension)` describe the manifest with values checked as they are
  set, and a `manifest` task writes `blender_manifest.toml` deterministically into the source
  folder; `manifest --check` fails when the file on disk is out of date.
  A tagline or permission reason is checked with Blender's own rule: no leading or trailing
  whitespace, no control characters, and a last character that is a letter, a digit, `)`, `]`
  or `}`.
- A `blender.Toolchain` configuration that pins the Blender version and adds `validate` and
  `build` tasks. `build` writes `<id>-<version>.zip` (or `package_name`) into `output_dir`
  (default `dist`). The default runner downloads Blender's `blender_ext.py` and `tags.py` for the
  pinned version, checks their SHA-256 (a built-in table for Blender 5.1.0 to 5.3.1, or
  `blender_ext_sha256` and `tags_sha256`), caches them (`SEDAIA_BUILD_CACHE` sets the folder) and
  re-checks them before every run; `runner = Runner.BLENDER` uses the Blender at `BLENDER_PATH`
  instead, after checking its version. Failures are reported as build errors.
- A changelog plugin: `project.apply(changelog.Changelog)` describes where the changelog is
  (`path`, default `CHANGELOG.md`) and which `Section`s make the release notes. A section names
  a heading such as `## [{version}]`, filled from its version (a pre-release falls back to the
  final version's section), and runs to the next heading of the same or a higher level. A
  `changelog` task prints the joined notes, and `changelog.notes(project)` gives them as a lazy
  value for a release; a missing or empty section is reported by heading.
- A git plugin: `project.apply(git.Git)` sets the `release_branch` (default `main`) and the
  `remote` (default `origin`), both checked as git names, and registers a `git-check` task that
  fails unless the current branch is the release branch and the working tree is clean
  (untracked files count). In CI the branch comes from `GITHUB_REF`, which must be
  `refs/heads/<name>`; elsewhere it comes from git, and a detached HEAD is an error.
  `git.current_branch`, `git.describe`, `git.check_tag_free` and the other checks are functions
  for a release to call; a tag must be absent locally and on the remote. Git failures are
  reported as git errors.
- A release plugin: `project.apply(release.Release)` applies the Blender toolchain and git
  plugins and sets the release's `tag` (default `v<version>`), `title` (default
  `<name> <version>`), `notes` (such as `changelog.notes(project)`), `artifacts` (paths inside
  the project), `versions` (extra versions for the pre-release rule) and `outputs` (extra CI
  outputs). A `release-plan` task checks the release branch, a clean tree, a free tag, the
  notes, that every artifact is a file inside the project with a unique name, and that the
  pinned Blender fits the extension's range, then writes `release-plan.json` into `output_dir`.
  `--github-output` appends the CI step outputs (`id`, `name`, `version`, `tag`, `title`,
  `package`, `prerelease`, `blender_version` and the extras) to the file named by
  `GITHUB_OUTPUT`; `--dry-run` prints the plan, writes nothing and reports git failures as
  warnings.
- Forge publishing: `project.apply(forgejo.Forgejo)` and `project.apply(github.GitHub)` register
  `publish-forgejo` and `publish-github`, which publish the plan from `release-plan` through the
  forge's API: an annotated tag on the commit (`GITHUB_SHA` in CI, otherwise local `HEAD`), a
  release with the package and the artifacts, then the release goes live. `--draft` leaves it a
  draft and `--prerelease` marks it a pre-release. The tag and the release must not exist yet;
  if any step fails, the release and the tag this run created are deleted again, and a failed
  clean-up is added to the error. The token (`FORGEJO_TOKEN`, `GITHUB_TOKEN`) is required
  before anything runs and only travels in the `Authorization` header; `server_url`,
  `api_url` and `repository` come from the configuration or from `GITHUB_SERVER_URL`,
  `GITHUB_API_URL` and `GITHUB_REPOSITORY`, and URLs must be `https`.

[0.3.0]: https://git.sedaia-designs.org/Sedaia-Designs/sedrix/compare/v0.2.0...rust-testing
[0.2.0]: https://git.sedaia-designs.org/Sedaia-Designs/sedrix/releases/tag/v0.2.0
[0.1.0]: https://git.sedaia-designs.org/Sedaia-Designs/sedrix/releases/tag/v0.1.0
