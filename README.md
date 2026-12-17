# Sedrix

Sedrix is a build system for Python projects that extends [uv](https://docs.astral.sh/uv/), in the
style of [Gradle](https://gradle.org/). A project is configured from its `pyproject.toml` and a
`build.sedrix.py` build script, and plugins do the rest. Building Blender extensions will be
supported by a built-in plugin.

> **Status: 0.3.0, in development and not usable yet.** 0.2.0 proved the concept as a build tool
> for Blender extensions. 0.3.0 is a significant architectural refresh, and the start of writing
> Sedrix for real. If you need a working version today, use 0.2.0.

## Current state

- [x] Core rules for the rewrite set ([`docs/rewrite-core-rules.md`](docs/rewrite-core-rules.md))
- [x] Repository restructured as a uv workspace, with packages for the core, the CLI and the
  built-in Blender plugin
- [x] 0.2.0 source and tests archived in [`archive/0.2.0/`](archive/0.2.0/), for reference
- [ ] Core project lifecycle
- [ ] Plugin system
- [ ] `build.sedrix.py` build scripts
- [ ] The `sedrix` command
- [ ] Built-in Blender extension plugin

## Documentation

There is no documentation for 0.3.0 yet. The 0.2.0 documentation is in this repository; start at
[`docs/sedrix/versions/0.2.0/index.md`](docs/sedrix/versions/0.2.0/index.md). It describes the
previous design and does not apply to 0.3.0.

## License

Licensed under the [GNU General Public License v3.0 or later](https://www.gnu.org/licenses/gpl-3.0.html)
(`GPL-3.0-or-later`)
