---
title: Sedrix 0.2.0 changelog
description: Release notes for Sedrix 0.2.0.
sidebar:
    label: Changelog
    order: 9
---

Released 2026-12-14. For the first release, see the [0.1.0 changelog](../../historical/changelogs/0.1.0.md).

## Added

- `sedrix <task> --help` (or `-h`) shows a task's description, dependencies, environment keys and flags without running anything.
- `release.Release.artifacts` accepts lazy paths, resolved when the release plan is made.

## Changed

- The tool is renamed Sedrix. Install it as `sedrix`, run the `sedrix` command and import from the `sedrix` package; a `build.py` written for 0.1.0 must change its `sedaia_build` imports.
- `SedaiaBuildError` is now `SedrixError`.
- The Blender tools cache folder is set with `SEDRIX_CACHE` instead of `SEDAIA_BUILD_CACHE`, and the default cache folder is named `sedrix`, so tools cached by 0.1.0 are downloaded again.
- Secrets in the macOS Keychain are read from the service `sedrix` instead of `sedaia-build`; move stored secrets to the new service.
- Generated `blender_manifest.toml` headers and the HTTP `User-Agent` name `sedrix`; rerun `sedrix manifest` to refresh a checked-in manifest.
- `validate` and `build` now fail, before any download or Blender command, when `blender.Toolchain.blender` is outside the extension's `blender_version_min` to `blender_version_max` range (the maximum is exclusive), as `release-plan` already did; the range error from `release-plan` is now a `BuildError`.
- The repository moved to `Sedaia-Designs/sedrix`.
- `help` can no longer be used as a task option name.

## Fixed

- `build.py` is compiled from source on every run, so an edit is never hidden by a stale bytecode cache.

## Upgrading from 0.1.0

1. Change the dependency in `pyproject.toml` from `sedaia-build` to `sedrix`, pinned to `v0.2.0`, and run `uv sync --group dev`.
2. In `build.py` and `build_logic/`, replace `sedaia_build` imports with `sedrix`, and `SedaiaBuildError` with `SedrixError`.
3. Run `uv run sedrix ...` instead of `uv run sedaia-build ...`, in scripts and CI workflows too.
4. Rename `SEDAIA_BUILD_CACHE` to `SEDRIX_CACHE` wherever it is set.
5. Move Keychain secrets from the service `sedaia-build` to `sedrix`; see [Environment and secrets](guides/environment-and-secrets.md#macos-keychain).
6. Run `uv run sedrix manifest` and commit the refreshed manifest header.
