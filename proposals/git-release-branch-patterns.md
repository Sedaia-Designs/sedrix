# Proposal: release from more than one branch

Status: proposed, not started. Target: the next minor release (`0.3.0`).

## Why

The repository now uses trunk-based branching (see the Branching section of `CLAUDE.md`):
releases are tagged on `main`, and a `release/<major>.<minor>` maintenance branch is cut from a
tag only when an older line needs a patch, for example `release/0.2` for `v0.2.1` after `main`
has moved on to `0.3`.

Sedrix cannot release from such a branch today. `git.Git.release_branch` is one exact branch
name (default `"main"`), and `check_release_branch` in `src/sedrix/plugins/git.py` compares the
current branch to it with `!=`. A patch release from `release/0.2` therefore fails `git-check`
and `release-plan` unless `build.py` switches the setting per branch, which would put behaviour
in a file that should read like settings only. Projects built with Sedrix, Advanced-Character-Rig
first, will meet the same limit as soon as they keep a maintenance line.

## Change

1. **`Git.release_branches: tuple[str, ...]`, default `("main",)`.** Each entry is a branch name
   or a glob pattern, matched with `fnmatch.fnmatchcase` (standard library, case-sensitive on
   every platform). Example: `("main", "release/*")`.
2. **Validation as the setting is assigned** (Builder, through `sedrix.config.setting`):
   - the tuple must not be empty;
   - each entry passes `git_name` once its glob characters are allowed: add a `git_pattern`
     validator that permits `*`, `?` and `[...]` but applies every other rule of `git_name`
     (no whitespace, no leading `-`, no `..`, no `@{`, no trailing `/` or `.lock`).
3. **`check_release_branch`** passes when the current branch matches any entry. Its error names
   the branch and lists the configured entries:
   `on branch 'feature/x', but releases are made from 'main' or 'release/*'`.
4. **`git-check` output** names the entry that matched:
   `on release branch release/0.2 (matches release/*), working tree clean`.
5. **Keep `release_branch` for one minor release.** Make it a property marked with
   `warnings.deprecated`: reading it returns the first entry, setting it replaces
   `release_branches` with a one-element tuple. Remove it in the minor release after. This is
   allowed under `0.y.z`, but a deprecation period costs little and spares existing `build.py`
   files a hard break.

The CI branch check (`GITHUB_REF` must be `refs/heads/<name>`) is unchanged: the branch name it
yields goes through the same matching.

## Related: "latest release" on the forge

A patch to an older line is published after a newer release, so a forge may mark it as the
latest release. GitHub's create-release API defaults `make_latest` to `"true"`, which would make
`v0.2.1` the latest over `v0.3.0`. Forgejo decides the latest release itself. Check what it
picks in a real run before deciding whether Forgejo needs anything.

Proposed: compare the release tag with the highest existing non-pre-release tag, and send
`make_latest: "false"` to GitHub when it is lower. Keep the comparison in the `release` plugin
(it already knows the version) and put the result in the release plan, so publishers only read a
flag. This can ship in the same minor release or later; maintenance releases work without it,
they are only listed wrongly on GitHub.

## Tests

- `tests/test_git.py`:
  - the default is `("main",)`;
  - exact names and patterns match, and non-matching branches raise `GitError` naming the
    branch and every entry;
  - an empty tuple and invalid patterns (`-x`, `a..b`, `release/*.lock`, whitespace) are
    rejected on assignment;
  - in CI, the branch from `GITHUB_REF` is matched against the patterns;
  - `release_branch` still reads and writes the first entry and emits `DeprecationWarning`.
- `tests/test_release.py`: `release-plan` accepts a maintenance branch matching a pattern.
- If the latest-release flag is added: the plan carries it and the GitHub publisher sends it.

## Documentation

- `CHANGELOG.md` `Unreleased`: **Added** `git.Git.release_branches`, **Deprecated**
  `git.Git.release_branch`.
- The releases guide's `git.Git` example shows `release_branches = ("main", "release/*")` and
  explains maintenance lines.

## What only a real run can prove

- A patch release from a `release/<major>.<minor>` branch through Forgejo CI, with `GITHUB_REF`
  set by the runner.
- Which release Forgejo marks as latest after publishing an older line's patch.
