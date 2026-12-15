---
title: Command line
description: Run Sedrix tasks, pass flags to them, and read their progress and exit codes.
sidebar:
    order: 1
---

Sedrix is run as `sedrix`, usually through uv as `uv run sedrix`. It loads the project's `build.py`, then lists or runs the tasks its plugins registered.

```text
sedrix [--project-dir DIR] [--list] [--version] [--help] [TASK [--FLAG ...] [--help]] ...
```

## Global options

Global options come before the first task name.

| Option              | Effect                                                                  |
| ------------------- | ----------------------------------------------------------------------- |
| `--project-dir DIR` | Load `DIR/build.py` instead of `./build.py`. `DIR` may also be the file. |
| `--list`            | List the project's tasks and their flags, and run nothing.              |
| `--version`         | Print the Sedrix version.                                               |
| `--help`, `-h`      | Print the command's usage.                                              |

Running `sedrix` with no task name lists the tasks, like `--list`.

## Run tasks

Name one or more tasks. Sedrix runs each one after the tasks it depends on, and runs every task at most once:

```sh
uv run sedrix build
uv run sedrix manifest validate
```

Tasks run one at a time. When several are ready at once, they run in alphabetical order, so the order is the same on every run. The first task to fail stops the run.

## Pass flags to a task

A task can accept boolean flags. Every `--flag` after a task name belongs to that task, up to the next task name:

```sh
uv run sedrix manifest --check build
```

This gives `manifest` the flag `--check`, then runs `build`, which depends on `manifest`; `manifest` runs once, with its flag. A flag applies only to the task it was given to, never to the tasks that task depends on.

A flag the task does not declare, or a flag for a task that is not named on the command line, is reported before anything runs. After the first task name, global options such as `--project-dir` are read as flags of that task, so put them first.

## Describe a task

`--help` or `-h` after a task name describes the task and runs nothing:

```sh
uv run sedrix release-plan --help
```

```text
release-plan  Check the release and write the release plan
  flags:
    --github-output  append the CI step outputs to the file in GITHUB_OUTPUT
    --dry-run        check and print the plan, write nothing, and warn about git
```

The description lists the task's dependencies (`depends on:`), the environment keys it needs (`environment:`) and its flags, when it has any.

## Progress and output

Sedrix writes one progress line to standard error as each task starts, finishes or fails:

```text
> validate
  done in 0.36 s
> build
x build: blender_ext.py build failed with exit code 1:
...
```

What a task prints itself goes to standard output. Error messages never contain the value of a secret; see [Environment and secrets](environment-and-secrets.md).

## Exit codes

| Code | Meaning                                                                                                                                           |
| ---- | ------------------------------------------------------------------------------------------------------------------------------------------------- |
| `0`  | Every task finished, or a listing or help was printed.                                                                                            |
| `1`  | A task failed. Its error is on the `x` progress line.                                                                                             |
| `2`  | A usage or configuration error, found before any task ran: no or invalid `build.py`, an unknown task, a bad flag, a dependency cycle or a missing environment key. |

Configuration errors start with `sedrix: error:`. An unexpected error inside a task, one that is not a Sedrix error, ends the run with Python's own traceback.
