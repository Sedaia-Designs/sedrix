---
title: Build a Blender extension
description: Generate blender_manifest.toml from build.py, then validate and build the extension zip with Blender's own tools.
sidebar:
    order: 2
---

The `blender` plugin describes the extension in `build.py` and builds it in three tasks: `manifest` writes `blender_manifest.toml`, `validate` checks the extension with Blender's own rules, and `build` writes the extension zip.

```python
from sedrix import Project, Version
from sedrix.plugins import blender

project = Project(__file__)
project.apply(blender.Extension, blender.Toolchain)
```

Applying `blender.Toolchain` also applies `blender.Extension`, so `project.apply(blender.Toolchain)` alone is enough.

## Describe the extension

`blender.Extension` holds everything `blender_manifest.toml` says. Set it in a `configure` block:

```python
with project.configure(blender.Extension) as ext:
    ext.id = "sample_extension"
    ext.version = Version("1.2.3")
    ext.name = "Sample Extension"
    ext.tagline = "A tiny add-on used to test the build tool"
    ext.maintainer = "Example Maintainer"
    ext.blender_version_min = "4.2.0"
    ext.license = ["SPDX:GPL-3.0-or-later"]
    ext.source_dir = "src"
```

Those eight settings are the usual minimum; `source_dir` defaults to the project root. Others add to the manifest when set:

```python
    ext.website = "https://example.org/sample-extension"
    ext.tags = ["Development", "User Interface"]
    ext.copyright = ["2026 Example Maintainer"]
    ext.blender_version_max = "5.4.0"
    ext.platforms = [blender.Platform.WINDOWS_X64, blender.Platform.MACOS_ARM64]
    ext.permissions.files = "Read sample data from the extension folder"
    ext.permissions.network = "Check for updates"
    ext.build.paths_exclude_pattern = ["__pycache__/", ".DS_Store", "/*.zip"]
```

Each value is checked as it is set, so an invalid one fails at its own line of `build.py`:

```text
sedrix: error: blender.Extension.tagline: must be at most 64 characters (got '...')
```

The [configuration reference](../reference/configuration.md#blenderextension) lists every setting and its rules. A few that catch people out:

- `version` is a `Version`, not a string: `Version("1.2.3")`.
- `tagline` and each permission reason follow Blender's rule: no leading or trailing whitespace, no control characters, and the last character a letter, a digit, `)`, `]` or `}`. A trailing full stop is not allowed.
- `blender_version_max` is exclusive, as in Blender's manifest, and must be greater than `blender_version_min`.
- Set `build.paths` (files to include) or `build.paths_exclude_pattern` (patterns to leave out), not both.

## Generate the manifest

```sh
uv run sedrix manifest
```

`manifest` writes `blender_manifest.toml` into `source_dir`. The file starts with a header saying it is generated, and the same settings always give byte-for-byte the same file. The file is only rewritten when its text changes.

Do not edit the manifest by hand; change `build.py` and run `manifest` again. To check that a committed manifest is up to date without writing anything, typically in CI:

```sh
uv run sedrix manifest --check
```

It fails if the file is missing or differs from what `build.py` would write.

## Pin the Blender version

`blender.Toolchain` chooses the Blender version whose tools validate and build the extension:

```python
with project.configure(blender.Toolchain) as toolchain:
    toolchain.blender = "5.2.2"
```

The pin must fall inside the extension's range: at least `blender_version_min` and below `blender_version_max`. `validate`, `build` and `release-plan` fail before downloading or running anything when it does not.

## Validate and build

```sh
uv run sedrix validate
uv run sedrix build
```

`validate` runs after `manifest`, and `build` after `validate`, so `build` alone regenerates the manifest, validates and builds. `build` writes `<output_dir>/<id>-<version>.zip`, by default `dist/sample_extension-1.2.3.zip`.

To change where the package goes or what it is called:

```python
with project.configure(blender.Toolchain) as toolchain:
    toolchain.blender = "5.2.2"
    toolchain.output_dir = "build/out"
    toolchain.package_name = "sample-extension.zip"
```

`output_dir` must stay inside the project. `package_name` must be a bare file name ending in `.zip`; it may be a [lazy value](../reference/python-api.md#lazy-values) worked out when `build` runs.

## How validation and builds run

By default (`runner = blender.Runner.STANDALONE`) Sedrix does not need Blender installed. For the pinned version it downloads two files from Blender's source at the `v<version>` tag on GitHub: `blender_ext.py`, Blender's extension command line, and `tags.py`, the list of valid tags. It runs `blender_ext.py` with the same Python that runs Sedrix.

Both files are checked against SHA-256 hashes before they are used:

- Sedrix knows the hashes for Blender 5.1.0 to 5.1.2, 5.2.0 to 5.2.5, and 5.3.0 to 5.3.1.
- For another version, set both hashes yourself; otherwise `validate` and `build` fail and list the known versions:

    ```python
    toolchain.blender = "5.4.0"
    toolchain.blender_ext_sha256 = "<64 lowercase hex digits>"
    toolchain.tags_sha256 = "<64 lowercase hex digits>"
    ```

Downloaded files are cached under their hash and checked again before every use. A cached file that no longer matches is reported as an error, never silently replaced. The cache folder is:

| System  | Cache folder                                                   |
| ------- | -------------------------------------------------------------- |
| macOS   | `~/Library/Caches/sedrix`                                      |
| Windows | `%LOCALAPPDATA%\sedrix`                                        |
| Linux   | `$XDG_CACHE_HOME/sedrix`, or `~/.cache/sedrix` when it is unset |

Set `SEDRIX_CACHE` to use another folder, for example one your CI caches between runs.

### Use an installed Blender

To validate and build with a Blender you have installed instead, choose the Blender runner and point `BLENDER_PATH` at its executable:

```python
toolchain.runner = blender.Runner.BLENDER
```

```sh
BLENDER_PATH=/Applications/Blender.app/Contents/MacOS/Blender uv run sedrix build
```

`BLENDER_PATH` can also go in `.env.local`. Before each command Sedrix runs `blender --version` and fails unless it reports exactly the pinned version. Nothing is downloaded with this runner.
