---
title: Built-in tasks
description: Every task Sedrix's plugins register, with its plugin, dependencies, flags and environment keys.
sidebar:
    order: 1
---

A task exists once the plugin that registers it is applied. `uv run sedrix --list` shows the tasks of a project, and `uv run sedrix TASK --help` describes one.

| Task              | Plugin                                         | Runs after | Flags                          |
| ----------------- | ---------------------------------------------- | ---------- | ------------------------------ |
| `env`             | always present                                 |            |                                |
| `manifest`        | `blender.Extension`                            |            | `--check`                      |
| `validate`        | `blender.Toolchain`                            | `manifest` |                                |
| `build`           | `blender.Toolchain`                            | `validate` |                                |
| `changelog`       | `changelog.Changelog`                          |            |                                |
| `git-check`       | `git.Git`                                      |            |                                |
| `release-plan`    | `release.Release`                              |            | `--dry-run`, `--github-output` |
| `publish-forgejo` | `forgejo.Forgejo`                              |            | `--draft`, `--prerelease`      |
| `publish-github`  | `github.GitHub`                                |            | `--draft`, `--prerelease`      |

Applying a plugin also applies the plugins it builds on: `blender.Toolchain` applies `blender.Extension`; `release.Release` applies `blender.Toolchain` and `git.Git`; `forgejo.Forgejo` and `github.GitHub` apply `release.Release`.

## env

Lists every environment key and secret the project declared: its name, whether it is a key (`env`) or a `secret`, where its value would come from (`environment`, `.env.local`, `keychain`, `default`, `missing` or `error`), and its description. It never prints a value.

## manifest

Writes `blender_manifest.toml` into `blender.Extension.source_dir`, from the `blender.Extension` configuration. The file is only rewritten when its text changes.

- `--check`: write nothing; fail if the file is missing or out of date.

## validate

Checks the extension in `source_dir` with Blender's own validation, using the Blender version pinned in `blender.Toolchain.blender`. Fails first if the pin is outside the extension's `blender_version_min` to `blender_version_max` range.

Environment: `BLENDER_PATH` (with the Blender runner), `SEDRIX_CACHE` (optional cache folder).

## build

Builds the extension zip into `blender.Toolchain.output_dir` (default `dist`), named `<id>-<version>.zip` or `blender.Toolchain.package_name`. Fails if the pin is outside the extension's range, or if the build finished without creating the package.

Environment: as for `validate`.

## changelog

Prints the release notes that `changelog.Changelog.sections` cut from the changelog file. Fails if no sections are configured, or if the file, a section or a section's body is missing.

## git-check

Fails unless the current branch is `git.Git.release_branch` and the working tree is clean; untracked files count. In CI the branch is read from `GITHUB_REF`.

Environment: `GITHUB_ACTIONS`, `FORGEJO_ACTIONS`, `GITHUB_REF` (all optional, set by CI).

## release-plan

Resolves and checks the release, runs the git checks (release branch, clean tree, tag absent locally and on the remote), and writes `release-plan.json` into the package's output folder. See [the release plan](../guides/releases.md#the-release-plan).

- `--dry-run`: check and print the plan, write nothing, and print git check failures as warnings.
- `--github-output`: also append the CI step outputs to the file named by `GITHUB_OUTPUT`. Ignored with `--dry-run`.

Environment: `GITHUB_OUTPUT` (with `--github-output`), and the git keys above.

## publish-forgejo

Publishes the release plan to a Forgejo repository: creates the tag and a draft release, uploads the package and artifacts, then publishes the release. Rolls back what it created if a step fails. See [Publish](../guides/releases.md#publish).

- `--draft`: leave the release a draft.
- `--prerelease`: mark the release a pre-release.

Environment: `FORGEJO_TOKEN` (secret, required), `GITHUB_SERVER_URL`, `GITHUB_REPOSITORY`, `GITHUB_SHA`, `GITHUB_ACTIONS`, `FORGEJO_ACTIONS`.

## publish-github

As `publish-forgejo`, for a GitHub repository.

Environment: `GITHUB_TOKEN` (secret, required), `GITHUB_API_URL`, `GITHUB_REPOSITORY`, `GITHUB_SHA`, `GITHUB_ACTIONS`, `FORGEJO_ACTIONS`.
