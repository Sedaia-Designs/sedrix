---
title: Getting started
description: Add Sedrix to a Blender extension project, write a build.py, and build the extension.
sidebar:
    order: 1
---

This guide adds Sedrix to an existing Blender extension, writes a minimal `build.py`, and builds the extension zip.

## Prerequisites

- Python 3.13 or newer.
- [uv](https://docs.astral.sh/uv/) to manage the project's environment.
- A Blender extension whose source (its `__init__.py` and modules) lives in one folder of the project, such as `src/`.

Blender itself is not needed: by default Sedrix downloads Blender's own build script for the pinned Blender version and runs it with Python.

## Install

Add Sedrix to the project's `pyproject.toml` as a development dependency, pinned to a release tag:

```toml
[tool.uv.sources]
sedrix = { git = "https://github.com/Sedaia-Designs/sedrix", tag = "v0.2.0" }

[dependency-groups]
dev = ["sedrix"]
```

Then install it:

```sh
uv sync --group dev
uv run sedrix --version
```

`uv.lock` records the exact commit, so every machine and every CI run uses the same Sedrix.

## Write build.py

Create `build.py` at the project root. It must define a module-level `project`:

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

- `project.apply(...)` turns on plugins. `blender.Extension` adds the `manifest` task; `blender.Toolchain` adds `validate` and `build`.
- `project.configure(T)` gives the project's one instance of a configuration type. Each value is checked the moment it is set, so a mistake points at its own line of `build.py`.
- `toolchain.blender` pins the Blender version whose build script validates and builds the extension. It must lie inside the extension's `blender_version_min` to `blender_version_max` range.

`build.py` should only hold settings. Put anything that computes or decides into plugins or into a `build_logic/` package next to it; see [Project tasks and plugins](guides/custom-tasks.md).

## Run tasks

List the project's tasks and their flags:

```sh
uv run sedrix --list
```

```text
build     Build the extension zip into the output folder
env       List environment keys and secrets
manifest  Write blender_manifest.toml from blender.Extension
    --check  write nothing; fail if the file is stale
validate  Validate the extension with Blender's own checks
```

Build the extension:

```sh
uv run sedrix build
```

`build` depends on `validate`, which depends on `manifest`, so this one command writes `src/blender_manifest.toml`, validates the extension with Blender's checks, and writes `dist/sample_extension-1.2.3.zip`:

```text
> manifest
wrote src/blender_manifest.toml
  done in 0.00 s
> validate
Success parsing TOML in "/path/to/project/src"
  done in 0.36 s
> build
building: sample_extension-1.2.3.zip
complete
created: "/path/to/project/dist/sample_extension-1.2.3.zip", 694
built dist/sample_extension-1.2.3.zip
  done in 0.05 s
```

The `>` and `done in` lines are Sedrix's progress, on standard error. The rest is task output on standard output, including the lines from Blender's build script.

The first run downloads Blender's build scripts and caches them; later runs use the cache.

## Recommended project setup

- Commit the generated `blender_manifest.toml`, and run `uv run sedrix manifest --check` in CI to catch a manifest that no longer matches `build.py`.
- Add `dist/` (or your `output_dir`) to `.gitignore`. Release checks require a clean working tree, and untracked files count.
- Add `.env.local` to `.gitignore` if you keep local settings or tokens in it.

## Next steps

- [Build a Blender extension](guides/blender-extension.md) covers every manifest setting and the build options.
- [Releases and publishing](guides/releases.md) adds release notes, release checks and publishing.
