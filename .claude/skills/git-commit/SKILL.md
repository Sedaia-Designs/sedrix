---
name: git-commit
description: Create safe, logically grouped Git commits using this repository's bracketed type-and-module subject format. Use when the user asks to commit changes, create a Git commit, prepare a commit message, stage a logical change for commit, or invokes `/commit`. Analyze staged and unstaged diffs, select only the intended files, generate a project-compliant message, and execute the commit without altering unrelated work.
---

# Git Commit

Create focused commits from the actual repository diff. Follow the repository's `CLAUDE.md` when it is more specific than this skill.

## Format the Subject

Use one of these forms:

```text
[Type -> module] Description
[Type] Description
```

- Choose a project-approved type such as `Feature`, `Refactor`, `Chore`, `Cleanup`, `Asset`, `Fix`, `Docs`, `Style`, `Test`, or `CI`.
- Add `-> module` when one or two feature areas are affected. Derive a short lowercase module from the area changed, such as `core`, `env`, `blender`, `manifest`, `git`, `changelog`, `release`, `publish`, `cli`, or `ci`.
- Omit the module when more than two feature areas are affected.
- Write an imperative, sentence-case description without a trailing period.
- Keep the complete subject at or below 150 characters.

Do not use Conventional Commits syntax such as `feat(scope): description`.

## Inspect the Repository

1. Read the repository's `CLAUDE.md`.
2. Inspect recent subjects with `git log -20 --pretty=format:'%s'`.
3. Inspect `git status --short --branch`, `git diff --staged`, and `git diff`.
4. Treat all existing changes as user work. Identify the exact files forming the requested logical change.
5. Do not restore, reset, overwrite, or silently absorb unrelated work.
6. Check the branch. Never commit on `main` or `develop`: if the current branch is either one,
   create a `feature/<short-name>` branch first (`git switch -c feature/<short-name>` keeps the
   pending changes), following the Branching section of `CLAUDE.md`. Commit on a
   `release/<version>` branch only when asked to finalize that release.

Do not assume every pending change belongs in one commit. Group changes by coherent behavior unless the user explicitly asks for one commit.

## Stage and Verify

Stage explicit paths only:

```bash
git add path/to/file1 path/to/file2
```

- Keep one logical change per commit.
- Avoid `git add .` when unrelated changes exist.
- Never commit secrets, credentials, `.claude/settings.local.json`, `.env.local`, virtual environments, build output (`dist/`), caches, downloaded Blender files, or `.scratchbook/`.
- If unrelated files are already staged, preserve their staged state. Commit only the intended paths with `git commit -- <paths>`, which leaves other staged entries staged. Ask for direction when even that cannot isolate the change.

Review the exact candidate:

```bash
git diff --staged --stat
git diff --staged
git diff --staged --check
```

Run validation proportional to the staged change. For Python, run `uv run python -m compileall -q src tests`, `uv run pyright`, and `uv run python -m unittest discover -s tests`. After changes to the manifest writer, compare a generated manifest from the test fixtures with the previous one.

## Commit and Confirm

Commit using the required author unless the user specifies another:

```bash
git commit --author="SakuraSedaia <email@sakura-sedaia.com>" -m "[Type -> module] Description"
```

Add a co-author trailer only when the commit includes changes an AI wrote, naming the model that wrote them:

```text
Co-Authored-By: <model name> <model noreply address>
```

For example `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`. Use a second `-m` for the trailer so it follows a blank line. Commit the user's own work, such as edits they made by hand, without a trailer even when an agent stages and commits it. When one commit mixes both, add the trailer. Never add other co-authors unless the user asks.

Confirm with:

```bash
git show --stat --oneline HEAD
git status --short --branch
```

Report the hash, subject, included change, validation, and remaining uncommitted work.

## Preserve Git Safety

- Never change Git configuration.
- Never discard changes unless the user explicitly requests the exact action.
- Never bypass hooks with `--no-verify` unless explicitly requested.
- If a hook fails, fix an in-scope problem and retry; do not amend unless explicitly requested.
- Never push, force-push, tag, publish, or otherwise affect a remote without explicit permission.
