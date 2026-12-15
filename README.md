# Sedrix

Sedrix is a build tool for my Python projects, built first for Blender extensions. It wraps
Blender's own extension build and adds what that build does not cover: release versions,
changelog notes, release checks, release artifacts and publishing to Forgejo or GitHub.

> **Status: 0.2.0, initial development (`0.y.z`).** Publishing to Forgejo is proven in a real
> release run; publishing to GitHub is not yet. The full documentation is in [`docs/`](docs/).

## Features

- A project is configured from a typed `build.py`, and plugins extend the configuration.
- Extension manifests are generated from `build.py`, with no release settings in the package.
- Validation and builds run through Blender's `blender_ext.py`, at the Blender version pinned
  in `build.py`.
- Release checks cover the git branch, a clean working tree, a free tag, the changelog and the
  release artifacts. They run locally and in CI, without Blender.
- Projects add their own settings and tasks.
- Secrets come from the environment, `.env.local` or the macOS Keychain, and are never printed.
- Python 3.13 or newer, managed with [uv](https://docs.astral.sh/uv/). No runtime dependencies
  beyond the standard library.

## Getting started

Add Sedrix to a project as a development dependency, pinned to a release tag:

```toml
[tool.uv.sources]
sedrix = { git = "https://github.com/Sedaia-Designs/sedrix", tag = "v0.2.0" }

[dependency-groups]
dev = ["sedrix"]
```

Then run `uv sync --group dev`. `uv.lock` records the exact commit.

A minimal `build.py` at the project root configures the extension and the Blender version:

```python
from sedrix import Project, Version
from sedrix.plugins import blender

project = Project(__file__)
project.apply(blender.Extension, blender.Toolchain)

with project.configure(blender.Extension) as ext:
    ext.id = "sample_extension"
    ext.version = Version("1.2.3")
    ext.name = "Sample Extension"
    ext.tagline = "A tiny add-on used to test the build tool"
    ext.maintainer = "Example Maintainer"
    ext.blender_version_min = "4.2.0"
    ext.license = ["SPDX:GPL-3.0-or-later"]
    ext.copyright = ["2026 Example Maintainer"]
    ext.tags = ["Development", "User Interface"]
    ext.source_dir = "src"
    ext.permissions.files = "Read sample data from the extension folder"
    ext.build.paths_exclude_pattern = ["__pycache__/", ".DS_Store", "/*.zip"]

with project.configure(blender.Toolchain) as toolchain:
    toolchain.blender = "5.2.2"
```

List the project's tasks, and see what one task does and which flags it takes:

```sh
uv run sedrix --list
uv run sedrix TASK --help
```

The built-in tasks are:

- `env`: lists the environment keys and secrets the project declares, and whether each is set.
- `manifest` (`--check`): writes `blender_manifest.toml` into the source folder. `--check`
  writes nothing and fails if the file is stale.
- `validate`: validates the extension with Blender's own checks.
- `build`: builds the extension zip into `dist/`.
- `changelog`: prints the release notes from `CHANGELOG.md`.
- `git-check`: checks the release branch and a clean working tree.
- `release-plan` (`--dry-run`, `--github-output`): checks the release and writes
  `dist/release-plan.json`. `--dry-run` writes nothing and prints git check failures as warnings.
- `publish-forgejo` and `publish-github` (`--draft`, `--prerelease`): publish the release plan.

A task exists once the plugin that registers it is applied. The `changelog`, `git-check`,
`release-plan` and publish tasks come from `changelog.Changelog`, `git.Git`, `release.Release`
and `forgejo.Forgejo` or `github.GitHub`. The minimal `build.py` above has only `env`,
`manifest`, `validate` and `build`.

Tokens such as `FORGEJO_TOKEN` and `GITHUB_TOKEN` are read from the environment, `.env.local` or
the macOS Keychain. Sedrix never prints their values.

## Documentation

The full documentation lives in this repository, in [`docs/sedrix/`](docs/sedrix/): a getting
started guide, guides to building, environment and secrets, releases and project tasks, and
references for the tasks, the configuration and the Python API. Start at
[`docs/sedrix/versions/0.2.0/index.md`](docs/sedrix/versions/0.2.0/index.md).

The pages are written for the Sedaia Docs site, but they are not published there yet: the
Sedaia web platform's backend is going through major changes, so publishing waits until those
settle. Until then, read the documentation here. [`docs/README.md`](docs/README.md) explains how
the pages will be published.

## License

Licensed under the [GNU General Public License v3.0 or later](https://www.gnu.org/licenses/gpl-3.0.html)
(`GPL-3.0-or-later`)
