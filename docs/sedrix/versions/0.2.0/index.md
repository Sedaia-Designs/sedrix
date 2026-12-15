---
title: Sedrix 0.2.0
description: Documentation for Sedrix 0.2.0, the current release.
sidebar:
    label: Overview
    order: 0
---

Sedrix 0.2.0 is the current release. Follow the [getting started guide](getting-started.md) to add Sedrix to a project and build a first extension.

:::caution[Initial development]
Sedrix is in initial development (`0.y.z`): the `build.py` API, plugin protocol and command line may change in any minor release. Publishing to GitHub has not yet been proven in a real release run.
:::

## Guides

- [Command line](guides/command-line.md) — run tasks, pass flags, read progress and exit codes.
- [Build a Blender extension](guides/blender-extension.md) — generate the manifest, validate, and build the extension zip.
- [Environment and secrets](guides/environment-and-secrets.md) — declare settings and tokens, and where Sedrix reads them from.
- [Releases and publishing](guides/releases.md) — release notes, release checks, the release plan, and publishing to Forgejo or GitHub.
- [Project tasks and plugins](guides/custom-tasks.md) — add a project's own settings, tasks and plugins.

## Reference

- [Built-in tasks](reference/tasks.md) — every task the plugins register, with its flags, dependencies and keys.
- [Configuration](reference/configuration.md) — every setting of every plugin, with its default and rules.
- [Python API](reference/python-api.md) — `Project`, `Version`, lazy values, environment keys, secrets and errors.

## Changes

The [0.2.0 changelog](changelog.md) lists what changed since 0.1.0, including the rename from `sedaia-build` to Sedrix.
