---
title: Configuration
description: Every setting of Sedrix's built-in plugins, with its default and the rules it is checked against.
sidebar:
    order: 2
---

Each plugin's settings live in one configuration type, edited with `project.configure(T)`. A value is checked the moment it is set, and again before a task uses it, so lists edited in place are checked too. An invalid value is reported as `<type>.<setting>: <reason> (got <value>)`.

A setting marked **required** starts unset and must be set before a task that needs it runs.

## blender.Extension

The extension's manifest. Import with `from sedrix.plugins import blender`.

| Setting               | Type                  | Default                | Rules                                                                                                      |
| --------------------- | --------------------- | ---------------------- | ---------------------------------------------------------------------------------------------------------- |
| `id`                  | `str`                 | **required**           | Letters, digits and `_`; starts with a letter; does not end with `_`.                                      |
| `version`             | `Version`             | **required**           | A `Version`, such as `Version("1.2.3")`.                                                                   |
| `name`                | `str`                 | **required**           | Not empty.                                                                                                 |
| `tagline`             | `str`                 | **required**           | At most 64 characters; follows the [reason rule](#reason-rule).                                            |
| `maintainer`          | `str`                 | **required**           | Not empty.                                                                                                 |
| `blender_version_min` | `str`                 | **required**           | `X.Y.Z`, such as `"4.2.0"`.                                                                                |
| `license`             | `list[str]`           | **required**           | Not empty; each entry `SPDX:<identifier>`, such as `"SPDX:GPL-3.0-or-later"`.                              |
| `type`                | `blender.ExtensionType` | `ExtensionType.ADD_ON` | `ADD_ON` or `THEME`.                                                                                     |
| `website`             | `str` or `None`       | `None`                 | An `http://` or `https://` URL.                                                                            |
| `tags`                | `list[str]`           | `[]`                   | Strings. Blender's validation checks them against its list of tags.                                        |
| `blender_version_max` | `str` or `None`       | `None`                 | `X.Y.Z`, greater than `blender_version_min`. Exclusive: the extension supports versions below it.          |
| `copyright`           | `list[str]`           | `[]`                   | Strings, such as `"2026 Example Maintainer"`.                                                              |
| `platforms`           | `list[blender.Platform]` | `[]` (all platforms) | `WINDOWS_X64`, `WINDOWS_ARM64`, `MACOS_X64`, `MACOS_ARM64`, `LINUX_X64`.                                 |
| `permissions`         | `blender.Permissions` | no permissions         | See [below](#blenderpermissions).                                                                          |
| `build`               | `blender.Build`       | no `[build]` table     | See [below](#blenderbuild).                                                                                |
| `source_dir`          | `str`                 | `"."`                  | A relative path inside the project: the folder holding the extension's code and its manifest.              |

### blender.Permissions

Reached as `ext.permissions`. Each permission is the reason the extension needs it, or `None` when it does not ask for it. Each reason follows the [reason rule](#reason-rule).

| Setting      | Default |
| ------------ | ------- |
| `files`      | `None`  |
| `network`    | `None`  |
| `clipboard`  | `None`  |
| `camera`     | `None`  |
| `microphone` | `None`  |

### blender.Build

Reached as `ext.build`: the manifest's `[build]` table. Set one of the two lists, not both.

| Setting                 | Default | Meaning                                                    |
| ----------------------- | ------- | ---------------------------------------------------------- |
| `paths`                 | `[]`    | The files and folders to include in the package.           |
| `paths_exclude_pattern` | `[]`    | Patterns of files and folders to leave out of the package. |

### Reason rule

The tagline and the permission reasons follow Blender's own rule for short descriptions: not empty, no whitespace at the start or end, no control characters, and the last character a letter, a digit, `)`, `]` or `}`. A sentence ending in `.` is rejected.

## blender.Toolchain

The Blender version and tools that validate and build.

| Setting              | Type                          | Default             | Rules                                                                                               |
| -------------------- | ----------------------------- | ------------------- | --------------------------------------------------------------------------------------------------- |
| `blender`            | `str`                         | **required**        | `X.Y.Z`, inside the extension's version range.                                                      |
| `blender_ext_sha256` | `str` or `None`               | `None` (built in)   | 64 lowercase hex digits. Needed, with `tags_sha256`, for a Blender version without built-in hashes. |
| `tags_sha256`        | `str` or `None`               | `None` (built in)   | As `blender_ext_sha256`, for `tags.py`.                                                             |
| `runner`             | `blender.Runner`              | `Runner.STANDALONE` | `STANDALONE` downloads Blender's build script; `BLENDER` runs the Blender at `BLENDER_PATH`.        |
| `output_dir`         | `str`                         | `"dist"`            | A relative path inside the project.                                                                 |
| `package_name`       | `str`, lazy `str` or `None`   | `None`              | A bare file name ending in `.zip`. `None` means `<id>-<version>.zip`.                               |

Built-in script hashes cover Blender 5.1.0 to 5.1.2, 5.2.0 to 5.2.5, and 5.3.0 to 5.3.1.

## changelog.Changelog

Where the changelog is and which sections make the release notes. Import with `from sedrix.plugins import changelog`.

| Setting    | Type                      | Default          | Rules                                                    |
| ---------- | ------------------------- | ---------------- | -------------------------------------------------------- |
| `path`     | `str`                     | `"CHANGELOG.md"` | A relative path inside the project. Read as UTF-8.       |
| `sections` | `list[changelog.Section]` | `[]`             | At least one is needed to make notes.                    |

### changelog.Section

`changelog.Section(heading, version=None, title=None)`:

| Field     | Type                                | Meaning                                                                                                   |
| --------- | ----------------------------------- | --------------------------------------------------------------------------------------------------------- |
| `heading` | `str`                               | A whole heading line, such as `"## [{version}]"` or `"## Unreleased"`: one or more `#`, a space, text.    |
| `version` | `Version`, lazy `Version` or `None` | Fills `{version}`. Required when the heading has `{version}`, and not allowed when it has none.           |
| `title`   | `str`, lazy `str` or `None`         | When set, written as a `## <title>` line above the section's body in the notes.                           |

## git.Git

Where releases come from. Import with `from sedrix.plugins import git`.

| Setting          | Type  | Default    | Rules                                                                                           |
| ---------------- | ----- | ---------- | ----------------------------------------------------------------------------------------------- |
| `release_branch` | `str` | `"main"`   | A valid git name: no whitespace, no leading `-`, no `..`, `@{`, `~ ^ : ? * [ \`, no trailing `/` or `.lock`. |
| `remote`         | `str` | `"origin"` | As `release_branch`.                                                                            |

## release.Release

What a release is called and ships. Import with `from sedrix.plugins import release`. Every value may be lazy; it is resolved and checked when `release-plan` runs. A release may not hold a `Secret` anywhere.

| Setting     | Type                                 | Default                        | Rules                                                                    |
| ----------- | ------------------------------------ | ------------------------------ | ------------------------------------------------------------------------ |
| `notes`     | `str` or lazy `str`                  | `None`; required by `release-plan` | Not empty. Usually `changelog.notes(project)`.                       |
| `tag`       | `str`, lazy `str` or `None`          | `None`: `v<version>`           | A valid git name.                                                        |
| `title`     | `str`, lazy `str` or `None`          | `None`: `<name> <display version>` | One line, not empty.                                                 |
| `artifacts` | `list` of `str` or lazy `str`        | `[]`                           | Relative paths to files inside the project; file names unique, package included. |
| `versions`  | `list` of `Version` or lazy `Version` | `[]`                          | If any is a pre-release, the release is a pre-release.                   |
| `outputs`   | `dict[str, str or lazy str]`         | `{}`                           | Names match `[A-Za-z_][A-Za-z0-9_]*` and are not built-in output names; values are one line. |

The display version writes pre-releases for people: `1.3.0-rc.1` becomes `1.3.0 RC1`, and `2.0.0-beta.2` becomes `2.0.0 Beta 2`.

## forgejo.Forgejo

Where releases are published on Forgejo. Import with `from sedrix.plugins import forgejo`.

| Setting      | Type               | Default                              | Rules                                                              |
| ------------ | ------------------ | ------------------------------------ | ------------------------------------------------------------------ |
| `token`      | `Secret`           | `project.secret("FORGEJO_TOKEN")`    | A `Secret`.                                                        |
| `server_url` | `str` or `None`    | `None`: `GITHUB_SERVER_URL`          | An `https` URL with a host; no credentials, query or fragment.     |
| `repository` | `str` or `None`    | `None`: `GITHUB_REPOSITORY`          | `owner/name`, using letters, digits, `.`, `_` and `-`.             |

## github.GitHub

Where releases are published on GitHub. Import with `from sedrix.plugins import github`.

| Setting      | Type               | Default                                             | Rules                                                          |
| ------------ | ------------------ | --------------------------------------------------- | -------------------------------------------------------------- |
| `token`      | `Secret`           | `project.secret("GITHUB_TOKEN")`                    | A `Secret`.                                                    |
| `repository` | `str` or `None`    | `None`: `GITHUB_REPOSITORY`                         | `owner/name`, using letters, digits, `.`, `_` and `-`.         |
| `api_url`    | `str` or `None`    | `None`: `GITHUB_API_URL`, then `https://api.github.com` | An `https` URL with a host; no credentials, query or fragment. |

To read a token from another key, set it to another secret: `forge.token = project.secret("RELEASE_TOKEN")`.

## Environment keys

The keys Sedrix's plugins read. Run `uv run sedrix env` to see where each comes from in a project.

| Key                                  | Kind   | Used by                         | Meaning                                                             |
| ------------------------------------ | ------ | ------------------------------- | ------------------------------------------------------------------- |
| `BLENDER_PATH`                       | env    | `validate`, `build`             | The Blender executable, with `runner = Runner.BLENDER`.             |
| `SEDRIX_CACHE`                       | env    | `validate`, `build`             | The cache folder for Blender's build scripts.                       |
| `XDG_CACHE_HOME`, `LOCALAPPDATA`     | env    | `validate`, `build`             | The usual cache location on Linux and Windows.                      |
| `GITHUB_ACTIONS`, `FORGEJO_ACTIONS`  | env    | git checks, publishing, masking | Mark a CI run.                                                      |
| `GITHUB_REF`                         | env    | git checks                      | The branch of a CI run, as `refs/heads/<name>`.                     |
| `GITHUB_SHA`                         | env    | publishing                      | The commit a CI run tags.                                           |
| `GITHUB_OUTPUT`                      | env    | `release-plan --github-output`  | The file CI step outputs are appended to.                           |
| `GITHUB_SERVER_URL`                  | env    | `publish-forgejo`               | The Forgejo server, when `server_url` is not set.                   |
| `GITHUB_API_URL`                     | env    | `publish-github`                | The GitHub API, when `api_url` is not set.                          |
| `GITHUB_REPOSITORY`                  | env    | publishing                      | `owner/name`, when `repository` is not set.                         |
| `FORGEJO_TOKEN`                      | secret | `publish-forgejo`               | A token with write access to the repository.                        |
| `GITHUB_TOKEN`                       | secret | `publish-github`                | A token with permission to write releases.                          |
