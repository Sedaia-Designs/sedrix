"""Command-line entry point for ``sedaia-build``.

Pattern: Observer (subscriber). `TaskPrinter` is a plain callback the CLI subscribes to the
project's task events; the runner never imports it.
"""

import argparse
import sys
from collections.abc import Sequence
from importlib.metadata import version

from sedaia_build.errors import (
    ConfigurationError,
    SedaiaBuildError,
    TaskCycleError,
    TaskFailedError,
)
from sedaia_build.loader import load_project
from sedaia_build.project import Project
from sedaia_build.tasks import (
    RunFinished,
    TaskEvent,
    TaskFailed,
    TaskFinished,
    TaskStarted,
)


class TaskPrinter:
    """Writes one progress line per task event to stderr."""

    def __call__(self, event: TaskEvent) -> None:
        match event:
            case TaskStarted(name):
                print(f"> {name}", file=sys.stderr)
            case TaskFinished(_, seconds):
                print(f"  done in {seconds:.2f} s", file=sys.stderr)
            case TaskFailed(name, message):
                print(f"x {name}: {message}", file=sys.stderr)
            case RunFinished():
                pass


def _listing(project: Project) -> str:
    tasks = project.tasks.all()
    if not tasks:
        return "no tasks registered"
    width = max(len(task.name) for task in tasks)
    lines: list[str] = []
    for task in tasks:
        lines.append(f"{task.name:<{width}}  {task.description}".rstrip())
        flag_width = max((len(option.name) for option in task.options), default=0)
        lines.extend(
            f"    {'--' + option.name:<{flag_width + 2}}  {option.description}".rstrip()
            for option in task.options
        )
    return "\n".join(lines)


_GLOBAL_FLAGS = frozenset({"--list", "--version", "--help", "-h"})


def _split_argv(argv: Sequence[str]) -> tuple[list[str], list[str]]:
    """Split `argv` at the first task name: global options before it, task part after."""
    index = 0
    while index < len(argv):
        token = argv[index]
        if token == "--project-dir":
            index += 2
        elif token.startswith("--project-dir=") or token in _GLOBAL_FLAGS:
            index += 1
        elif token.startswith("--"):
            index += 1
        else:
            break
    return list(argv[:index]), list(argv[index:])


def _task_flags(tokens: Sequence[str]) -> tuple[list[str], dict[str, list[str]]]:
    """Group task tokens: a `--flag` belongs to the task named before it."""
    names: list[str] = []
    flags: dict[str, list[str]] = {}
    current = ""
    for token in tokens:
        if token.startswith("--"):
            flags[current].append(token[2:])
        else:
            current = token
            if current not in flags:
                names.append(current)
                flags[current] = []
    return names, flags


def _error(message: object) -> int:
    print(f"sedaia-build: error: {message}", file=sys.stderr)
    return 2


def main(argv: Sequence[str] | None = None) -> int:
    """Run the command line and return the process exit code."""
    parser = argparse.ArgumentParser(
        prog="sedaia-build",
        usage="%(prog)s [--project-dir DIR] [--list] [--version] [--help] [TASK [--FLAG ...]] ...",
        description="A typed, plugin-extensible build tool for Blender extensions.",
        epilog=(
            "Every --flag after a task name belongs to that task, up to the next task name: "
            "'sedaia-build manifest --check build' gives manifest the flag check. "
            "Global options such as --project-dir must come before the first task name; "
            "after one they are read as flags of that task."
        ),
        allow_abbrev=False,
    )
    parser.add_argument(
        "--version",
        action="version",
        version=f"%(prog)s {version('sedaia-build')}",
    )
    parser.add_argument(
        "--project-dir",
        default=".",
        metavar="DIR",
        help="folder holding build.py (default: current directory)",
    )
    parser.add_argument("--list", action="store_true", help="list the project's tasks")
    head, tail = _split_argv(sys.argv[1:] if argv is None else argv)
    args = parser.parse_args(head)
    task_names, task_flags = _task_flags(tail)

    try:
        project = load_project(args.project_dir)
    except SedaiaBuildError as error:
        return _error(error)

    if args.list or not task_names:
        print(_listing(project))
        return 0

    project.subscribe(TaskPrinter())
    try:
        project.run(*task_names, options=task_flags)
    except TaskFailedError:
        return 1
    except (ConfigurationError, TaskCycleError) as error:
        return _error(project.redact(str(error)))
    except SedaiaBuildError as error:
        print(f"sedaia-build: error: {project.redact(str(error))}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
