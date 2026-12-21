# Notes

A running list of TODOs and information that may be relevant later. Add new notes at the bottom, and remove or mark them done once they are resolved.

## Wrapper script (like `gradlew`)

**Status:** TODO

Provide a wrapper script that lives in the project root and is run from there, similar to Gradle's `gradlew`. It helps ensure the user never runs Sedrix from a folder that does not contain a project.

Sedrix will still have a failsafe and project detection of its own, but the wrapper is the easiest way to handle this case.

Related: the existing `sedrix.sh` in this repo is a development helper that `cd`s to the repo and runs `cargo run`. It is not the same thing as the project wrapper described here.


## Settings conflict resolution (`pyproject.toml` vs `settings.sedrix.toml`)

**Status:** TODO

A project directory can contain both a UV `pyproject.toml` and a `settings.sedrix.toml`. Sedrix needs conflict resolution that automatically picks which one defines the project, so the user is never asked to choose.

Currently `ProjectType::detect` (`crates/sedrix-core/src/models/project.rs`) checks `settings.sedrix.toml` first and falls back to `pyproject.toml`. That is a fixed precedence, not real resolution. Open questions:

- Should `[tool.sedrix]` in `pyproject.toml` be merged with, overridden by, or ignored in favour of `settings.sedrix.toml`?
    - Working Plan: settings.sedrix.toml takes precedent when invoking sedrix itself, and populates missing fields (Like name, version, and description) from uv, but running sedrix through UV (i.e. uv run sedrix) will always prioritize UV's settings, filling in from settings.sedrix.toml where applicable. If a field is missing from both, an error will be raised.
- Should Sedrix warn when both files exist and define overlapping settings?
    - It should warn when overlapping settings exist, and when settings don't exist in either.
- How does this interact with a backed-up `pyproject.toml.bak`, which should stay invisible to detection?
    - pyproject.toml.bak is a temporary thing for my sacr artifact for testing purposes, and not to be expected in a real production environment.
