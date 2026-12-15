---
title: Sedrix
description: Sedrix, a typed Python build tool for Blender extensions, and its release history.
sidebar:
    label: Overview
---

Sedrix is a small, typed build tool for Python projects, built first for Blender extensions. A project describes itself in a `build.py` file that reads like settings, and plugins turn those settings into tasks: generating `blender_manifest.toml`, validating and building the extension with Blender's own tools, cutting release notes from a changelog, checking that a release is ready, and publishing it to Forgejo or GitHub.

Sedrix needs Python 3.13 or newer and has no runtime dependencies beyond the standard library. Validation and builds run Blender's `blender_ext.py` without installing Blender, at the version pinned in `build.py`.

:::caution[Initial development]
Sedrix is in initial development (`0.y.z`). Its `build.py` API, plugin protocol and command line may change in any minor release. Publishing to Forgejo has been proven in a real release run; publishing to GitHub has not yet.
:::

## Current release

[Sedrix 0.2.0](versions/0.2.0/index.md) is the current release. Its [getting started guide](versions/0.2.0/getting-started.md) adds Sedrix to a project and builds a first extension.

## Project links

- [Forgejo repository](https://git.sedaia-designs.org/Sedaia-Designs/sedrix) — source code, issues and development history.
- [Releases](https://git.sedaia-designs.org/Sedaia-Designs/sedrix/releases) — published versions and release notes.

## Historical documentation

The [historical archive](historical/index.md) holds the changelog of releases made before Sedrix had its own documentation, including 0.1.0, published under the name `sedaia-build`.
