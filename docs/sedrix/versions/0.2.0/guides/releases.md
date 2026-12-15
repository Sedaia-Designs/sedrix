---
title: Releases and publishing
description: Cut release notes from a changelog, check a release, write the release plan, and publish to Forgejo or GitHub.
sidebar:
    order: 4
---

A release takes four plugins: `changelog` cuts the release notes from `CHANGELOG.md`, `git` checks the branch and working tree, `release` collects everything into a checked release plan, and `forgejo` or `github` publishes that plan. They run without Blender, locally or in CI.

## Set up a release

```python
from sedrix import Project, Version
from sedrix.plugins import blender, changelog, forgejo, release

VERSION = Version("1.2.3")

project = Project(__file__)
project.apply(blender.Toolchain, changelog.Changelog, forgejo.Forgejo)

with project.configure(blender.Extension) as ext:
    ext.id = "sample_extension"
    ext.version = VERSION
    # ... the rest of the extension's settings

with project.configure(blender.Toolchain) as toolchain:
    toolchain.blender = "5.2.2"

with project.configure(changelog.Changelog) as log:
    log.sections = [changelog.Section("## [{version}]", version=VERSION)]

with project.configure(release.Release) as rel:
    rel.notes = changelog.notes(project)
```

Applying `forgejo.Forgejo` (or `github.GitHub`) also applies `release.Release`, which applies `blender.Toolchain` and `git.Git`. `changelog.Changelog` is applied separately, because a release can take its notes from anywhere.

Keeping the version in one `VERSION` constant lets the extension and the changelog section share it.

## Release notes from the changelog

`changelog.Changelog` says which file holds the changelog (`path`, default `CHANGELOG.md`) and which of its sections make the release notes. Each `Section` names a heading line:

```python
log.sections = [changelog.Section("## [{version}]", version=VERSION)]
```

`{version}` is filled from `version`. A heading matches a changelog line that starts with it, so `## [{version}]` matches the [Keep a Changelog](https://keepachangelog.com/en/1.1.0/) heading `## [1.2.3] - 2026-12-14`. The section's body runs to the next heading of the same or a higher level; deeper headings such as `### Added` are part of it.

For a pre-release such as `1.3.0-rc.1`, Sedrix tries `## [1.3.0-rc.1]` first and then `## [1.3.0]`, so release candidates can share the final release's notes.

Several sections are joined in order, separated by a blank line. A `title` puts a `## <title>` line above that section's body:

```python
log.sections = [
    changelog.Section("## [{version}]", version=VERSION),
    changelog.Section("## Known issues", title="Known issues"),
]
```

Print the notes to check them:

```sh
uv run sedrix changelog
```

A missing section is reported with every heading that was tried, and an empty one by its heading. `changelog.notes(project)` gives the same text as a lazy value, read only when a task needs it.

## Git checks

`git.Git` sets the branch releases are made from and the remote that holds the tags:

```python
from sedrix.plugins import git

with project.configure(git.Git) as repo:
    repo.release_branch = "main"  # the default
    repo.remote = "origin"        # the default
```

```sh
uv run sedrix git-check
```

`git-check` fails unless the current branch is the release branch and the working tree is clean. Untracked files count, so ignore build output such as `dist/` in `.gitignore`. In CI (`GITHUB_ACTIONS` or `FORGEJO_ACTIONS` set to true) the branch comes from `GITHUB_REF`, which must be `refs/heads/<name>`; elsewhere it comes from git, and a detached HEAD is an error.

## The release plan

`release.Release` describes the release. Every setting but `notes` has a default:

| Setting     | Default                                   | Meaning                                                                                    |
| ----------- | ----------------------------------------- | ------------------------------------------------------------------------------------------ |
| `notes`     | none; required                            | The release notes, usually `changelog.notes(project)`.                                     |
| `tag`       | `v<version>`                              | The git tag to create.                                                                     |
| `title`     | `<name> <display version>`                | The release title, such as `Sample Extension 1.2.3` or `Sample Extension 1.3.0 RC1`.        |
| `artifacts` | `[]`                                      | Extra files to attach, as paths inside the project or lazy paths.                          |
| `versions`  | `[]`                                      | Extra versions; if any is a pre-release, so is the release.                                |
| `outputs`   | `{}`                                      | Extra CI outputs, by name.                                                                 |

Make the plan:

```sh
uv run sedrix release-plan
```

```text
wrote dist/release-plan.json
Sample Extension 1.2.3 -> tag v1.2.3, package sample_extension-1.2.3.zip
pre-release: no
```

`release-plan` resolves every lazy value, then checks that:

- the configuration is complete and valid, and holds no secret;
- the notes, tag and title are usable: a valid git tag name and a single-line title;
- the pinned Blender is inside the extension's version range;
- every artifact is a file inside the project, and no two attached files, the package included, share a file name;
- the current branch is the release branch and the working tree is clean;
- the tag does not exist, locally or on the remote.

Then it writes `release-plan.json` next to where `build` puts the package:

```json
{
  "schema": 1,
  "id": "sample_extension",
  "name": "Sample Extension",
  "version": "1.2.3",
  "tag": "v1.2.3",
  "title": "Sample Extension 1.2.3",
  "prerelease": false,
  "blender_version": "5.2.2",
  "package": "dist/sample_extension-1.2.3.zip",
  "artifacts": [],
  "notes": "### Added\n\n- A sample panel.\n",
  "outputs": {}
}
```

`release-plan` does not build the package; run `build` first, because publishing uploads it. A version with a pre-release part, such as `1.3.0-rc.1`, makes the release a pre-release.

### Try a release without writing anything

```sh
uv run sedrix release-plan --dry-run
```

`--dry-run` runs every check and prints the plan instead of writing it. Git problems, such as being on a feature branch, are printed as warnings instead of failing, so you can check a release from any branch.

### CI outputs

```sh
uv run sedrix release-plan --github-output
```

`--github-output` also appends the plan's values to the file named by `GITHUB_OUTPUT`, so later CI steps can read them as step outputs: `id`, `name`, `version`, `tag`, `title`, `package` (the file name only), `prerelease` (`true` or `false`), `blender_version`, and each extra in `outputs`. Extra output names use letters, digits and underscores, and cannot reuse a built-in name.

## Publish

Publishing reads the plan `release-plan` wrote and turns it into a release on the forge. Run it after `build` and `release-plan`, from the same commit:

```sh
uv run sedrix build
uv run sedrix release-plan
uv run sedrix publish-forgejo
```

The publish task:

1. Checks that the package and every artifact exist.
2. Checks that neither the tag nor a release for it exists on the forge yet.
3. Creates the annotated tag, with the release title as its message, on the commit: `GITHUB_SHA` in CI, the local `HEAD` otherwise.
4. Creates the release as a draft, with the plan's title and notes.
5. Uploads the package, then each artifact.
6. Publishes the release.

If any step fails, Sedrix deletes the release and then the tag that this run created, and reports the failure. If that clean-up fails too, the error says what is left over. Nothing that existed before the run is touched.

| Flag           | Effect                                                                           |
| -------------- | -------------------------------------------------------------------------------- |
| `--draft`      | Stop after the uploads and leave the release a draft.                            |
| `--prerelease` | Mark the release a pre-release, even when the plan's version is a final release. |

### Forgejo

```python
with project.configure(forgejo.Forgejo) as forge:
    forge.server_url = "https://git.example.org"
    forge.repository = "owner/sample-extension"
```

Both settings are optional when they come from the environment: `server_url` falls back to `GITHUB_SERVER_URL` and `repository` to `GITHUB_REPOSITORY`, which Forgejo Actions sets. The URL must be `https`.

The token is the secret `FORGEJO_TOKEN`; it needs write access to the repository. It is checked before anything runs, read from the environment, `.env.local` or the macOS Keychain, and sent only in the `Authorization` header.

### GitHub

```python
from sedrix.plugins import github

project.apply(github.GitHub)

with project.configure(github.GitHub) as hub:
    hub.repository = "owner/sample-extension"
```

`repository` falls back to `GITHUB_REPOSITORY`, and `api_url` to `GITHUB_API_URL` and then `https://api.github.com`. The token is the secret `GITHUB_TOKEN`, with permission to write releases. The task is `publish-github`, with the same flags.

:::caution
Publishing to GitHub is covered by tests but has not yet been proven in a real release run. Try it with `--draft` first.
:::

## In CI

A release job runs the same tasks as a local release. This sketch for Forgejo Actions builds, plans and publishes on every push to `main`; adapt the runner label, setup steps and secret name to your instance:

```yaml
on:
  push:
    branches: [main]

jobs:
  release:
    runs-on: docker
    steps:
      - uses: actions/checkout@v4
      - uses: astral-sh/setup-uv@v6
      - run: uv sync --group dev
      - run: uv run sedrix manifest --check build
      - id: plan
        run: uv run sedrix release-plan --github-output
      - run: uv run sedrix publish-forgejo
        env:
          FORGEJO_TOKEN: ${{ secrets.RELEASE_TOKEN }}
```

- `manifest --check build` fails if the committed manifest is stale, then validates and builds without rewriting it.
- The `plan` step's outputs, such as `${{ steps.plan.outputs.tag }}`, are available to later steps.
- The branch and commit come from `GITHUB_REF` and `GITHUB_SHA`, which the runner sets.
- The token's value is masked in the job log.
