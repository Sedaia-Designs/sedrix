# Agent Guidelines

This repository is Sedrix (`sedrix`): a small, typed Python build tool,
designed first for Blender extensions with other Python project types to follow, configured
from a project's `build.py` and extended by plugins. It is in early
development; `.scratchbook/build-system.md` holds the plan, and its build order says what exists
next. Advanced-Character-Rig is its first consumer and testing ground; steps done in that
repository follow that repository's own agent guidelines, not this file.

## Layout

- `src/sedrix` is the tool's package, built with the `uv_build` backend and marked typed
  by `py.typed`. The `sedrix` CLI entry point (`cli.py`) is a skeleton with `--help` and
  `--version`; its full form comes in plan step 2. Follow the plan's names until they change
  there.
- `pyproject.toml` holds the package metadata and `requires-python` (the supported floor);
  `uv.lock` pins the environment; `.python-version` picks the interpreter for local work,
  which may be newer than the floor.
- `tests/` holds the `unittest` suite. A small sample extension under `tests/fixtures/` will be
  the build target (plan step 2); tests never depend on Advanced-Character-Rig.
- `CHANGELOG.md` records the tool's release notes, with an `Unreleased` section.
- `LICENSE` is the GPL-3.0 text, matching `license` in `pyproject.toml`.
- `.forgejo/workflows/ci.yml` runs the checks below on pull requests into `develop`, `release/**`
  and `main`.
- `.claude/` holds the agent tooling: project skills in `.claude/skills/` (`python-blender-mentoring`,
  `edit-changelog`, `git-commit`, `run-plan`) and the `plan-step-executor` subagent in
  `.claude/agents/`. `.claude/settings.local.json` is personal and never committed.
- `.scratchbook/` is gitignored and local: working plans for the `run-plan` skill
  (`<plan>.md`) and their run logs (`<plan>-runs.md`), with finished plans in
  `.scratchbook/archive/`. Never stage or force-add it.
- `.idea/` holds PyCharm project settings. It is gitignored as a whole; never stage it.

## Code rules

- Python 3.13 or newer. Use its features where they help: PEP 695 generics and `type` aliases,
  `typing.override`, `warnings.deprecated`.
- Standard library only at runtime. Do not add a runtime dependency; development tools go in
  the `dev` dependency group.
- Pyright strict mode on the package. Keep public APIs fully typed.
- A project's `build.py` reads like settings only. Behaviour belongs in plugins and in the
  project's `build_logic/` package.
- Anything that touches the outside world (git, HTTP, environment sources, the `blender_ext.py`
  runner, the file system where practical) sits behind a `typing.Protocol`, so tests can swap
  in a fake.
- Use `StrEnum` (or `IntEnum`) with explicit values for fixed configuration. Use dictionaries
  only for genuinely dynamic data, such as parsed JSON.
- Avoid broad exception handling that hides programming errors. Turn outside errors into the
  tool's own error types at the boundary.

### Structure code with design patterns

Build the package from these seven patterns. Name the pattern in the class or module docstring
so reviewers can check the code against it.

- **Builder**: objects with many options, configured step by step from working defaults and
  validated as they are set. Example: the typed configuration `project.configure(T)` returns.
- **Factory**: one place creates configured objects, so callers never repeat construction
  details.
- **Facade**: one class gives a subsystem a small, task-shaped API and hides its details.
- **Adapter**: converts outside data shapes and errors into project types at the boundary, such
  as `blender_ext.py` output, git output or forge API responses. Code past the adapter never
  sees the raw shape.
- **Strategy**: inject interchangeable behaviour as a callable or `typing.Protocol` instead of
  branching on a type flag. Examples: plugins, forge publishers, environment sources.
- **Observer**: producers notify subscribers through plain callbacks, such as task events the
  CLI prints. Producers never import their subscribers.
- **Singleton**: only for state that must exist once per process. Use a module-level instance
  or function, not a metaclass or `__new__` override, and give tests a way to reset it.

Pick the pattern that matches the problem; do not add classes or layers just to satisfy this
rule. Pure functions, constants, enums and dataclasses need no justification. For anything else
that fits no pattern, say why in its docstring.

### Secrets

- A secret's value must never reach the generated manifest, the release plan, CI outputs, logs,
  task events or error messages. Errors name the key only.
- Code gets a secret's value only through `Secret.reveal()`, at the point of use.
- Send secrets to HTTP as an `Authorization` header, never in a URL; to subprocesses through
  the child's environment, never `argv`.
- Every feature that handles secrets has a test that uses a sentinel value and checks it never
  appears in `str`, `repr`, errors, events or written output.
- Never commit `.env.local` or real tokens, and never put personal data in test fixtures.

## Development

Use the `python-blender-mentoring` skill for Python, implementation, testing and review work,
`edit-changelog` for release notes, `git-commit` only when asked to commit, and `run-plan` to
carry out the next step of a plan in `.scratchbook/`. Teach meaningful design choices briefly
while completing routine edits and checks.

Run:

```sh
uv sync --group dev
uv run python -m compileall -q src tests
uv run pyright
uv run python -m unittest discover -s tests
```

Tests never need Blender or the network. State which checks passed, and list what only a real
run can prove (a `blender_ext.py` build, a forge release, a CI run).

## Versioning

The tool's own releases follow [Semantic Versioning 2.0.0](https://semver.org/spec/v2.0.0.html)
strictly.

- Initial development uses `0.y.z`, starting at `0.1.0`; the public API may change at any time.
  Bump the minor part (`0.1.0` → `0.2.0`) for breaking changes and new features, the patch part
  (`0.1.0` → `0.1.1`) for compatible fixes only.
- Pre-releases (`-alpha.N`, `-beta.N`, `-rc.N`) mark the run-up to a specific release, mainly
  `1.0.0`: `0.9.0` → `1.0.0-alpha.1` → `1.0.0-beta.1` → `1.0.0-rc.1` → `1.0.0`. They are not
  used for early development builds.
- `1.0.0` declares the `build.py` API, plugin protocol and CLI stable; after it, breaking
  changes need a major bump.
- Python packaging uses PEP 440, not semver. `pyproject.toml` holds the PEP 440 form; git tags
  (`v<version>`) and `CHANGELOG.md` headings hold the semver form. Plain `X.Y.Z` is the same in
  both; pre-releases convert as `1.0.0-alpha.1` ↔ `1.0.0a1`, `-beta.2` ↔ `b2`, `-rc.1` ↔
  `rc1`. Semver build metadata (`+...`) is not used, since PyPI rejects local versions.

## Branching

`main` is locked: it only ever receives finished releases. All work goes through the `develop`
branch, and each release is prepared and archived on its own `release/<version>` branch. History
stays linear: the forge allows only rebase and fast-forward merges, never merge commits.

- Start every change on a feature branch cut from an up-to-date `develop`, named
  `feature/<short-name>` (for example `feature/forgejo-publisher`). Keep one logical change per
  branch.
- Never commit directly to `main` or `develop`. If the current branch is either one, create a
  feature branch before committing. Commit on a `release/` branch only to finalize that release.
- Merge a feature branch into `develop` through a pull request. CI runs on that pull request,
  and the change merges only once the checks pass.
- To release, cut `release/<version>` from `develop` using the semver form (for example
  `release/0.2.0` or `release/1.0.0-rc.1`). Finalize it there: bump the version in
  `pyproject.toml`, move `Unreleased` into the new version's `CHANGELOG.md` section, and let CI
  pass. A fix found while finalizing goes into the release branch through a pull request from a
  `feature/` branch cut from it.
- While a release branch is open, `develop` is frozen: merge no feature branches into it until
  the release is back in `develop`. This keeps both release merges fast-forwards.
- Merge the release branch into `main` through a pull request with a fast-forward merge; the
  `v<version>` tag goes on the release's last commit, now the tip of `main`. Then fast-forward
  `develop` to the release branch the same way, so the version bump, changelog and any release
  fixes are not lost.
- Keep release branches after merging: they archive exactly what each release was. Never delete
  or rewrite one.

## Git and documentation

Inspect `git status --short --branch` before broad edits. Preserve staged, unstaged and
untracked user work. Do not create a commit, push, tag, publish or release without an explicit
request.

Keep changes scoped. `README.md` states the project's intentions only until the tool is usable;
do not add implementation details to it before then. Do not write session logs unless
requested.
