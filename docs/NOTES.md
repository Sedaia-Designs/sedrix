# Notes

A running list of TODOs and information that may be relevant later. Add new notes at the bottom, and remove or mark them done once they are resolved.

## Wrapper script (like `gradlew`)

**Status:** TODO

Provide a wrapper script that lives in the project root and is run from there, similar to Gradle's `gradlew`. It helps ensure the user never runs Sedrix from a folder that does not contain a project.

Sedrix will still have a failsafe and project detection of its own, but the wrapper is the easiest way to handle this case.

Related: the existing `sedrix.sh` in this repo is a development helper that `cd`s to the repo and runs `cargo run`. It is not the same thing as the project wrapper described here.


## Settings conflict warnings (`pyproject.toml` vs `settings.sedrix.toml`)

**Status:** TODO

Precedence is decided: `settings.sedrix.toml` overrides `[tool.sedrix]` key by key, and `pyproject.toml` supplies the rest, however Sedrix is launched. See Settings Mapping in [ARCHITECTURE.md](ARCHITECTURE.md).

Still to do:

- Warn when both files set the same key.
- Warn when an expected setting is in neither file. Which settings count as expected is still open.
