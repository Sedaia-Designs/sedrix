# Sedaia Build System for Python

The Sedaia Build System for Python is a bespoke build system for my Python projects, designed
originally for Blender extensions, with support for other Python project types in the future.

> **Status: early development.** Nothing is released yet. This README states what the project
> sets out to do; it will be rewritten once the tool is usable.

## Intentions

- **Typed, script-based configuration.** Like Gradle's Kotlin DSL, a project is configured from
  a typed Python script that plugins extend.
- **Built around Blender's own extension build.** The tool wraps Blender's build rather than
  replacing it, and adds what it does not cover: release versions, changelog notes, release
  artifacts and publishing to Forgejo or GitHub.
- **Build-only metadata stays out of the package.** Release settings live in the build
  configuration, not in the extension's manifest.
- **Release rules run anywhere.** The same git checks for a release run locally and in CI, and
  can be tested without Blender.
- **Extensible without changes to the tool.** A project can add its own settings and tasks.
- **Secrets never leak.** Tokens and other secrets are never written into generated files, logs
  or error messages.
- **The usual dev workflow keeps working.** Building an extension with Blender directly still
  works.
- **Light footprint.** Python 3.13 or newer, managed with [uv](https://docs.astral.sh/uv/), and
  no runtime dependencies beyond the standard library.

## License

Licensed under the [GNU General Public License v3.0 or later](https://www.gnu.org/licenses/gpl-3.0.html)
(`GPL-3.0-or-later`)
