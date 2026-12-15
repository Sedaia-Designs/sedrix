"""Command-line entry point for ``sedrix``.

Pattern: Observer (subscriber). `TaskPrinter` is a plain callback the CLI subscribes to the
project's task events; the runner never imports it.
"""

import argparse
import sys
from collections.abc import Sequence
from importlib.metadata import version

from sedrix.errors import (
    ConfigurationError,
    SedrixError,
    TaskCycleError,
    TaskFailedError,
)
from sedrix.loader import load_project
from sedrix.project import Project
from sedrix.tasks import (
    Option,
    RunFinished,
    TaskEvent,
    TaskFailed,
    TaskFinished,
    Task,
    TaskStarted,
    unknown_tasks_message,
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


def _flag_lines(options: Sequence[Option], indent: str) -> list[str]:
    flag_width = max((len(option.name) for option in options), default=0)
    return [
        f"{indent}{'--' + option.name:<{flag_width + 2}}  {option.description}".rstrip()
        for option in options
    ]


def _listing(project: Project) -> str:
    tasks = project.tasks.all()
    if not tasks:
        return "no tasks registered"
    width = max(len(task.name) for task in tasks)
    lines: list[str] = []
    for task in tasks:
        lines.append(f"{task.name:<{width}}  {task.description}".rstrip())
        lines.extend(_flag_lines(task.options, "    "))
    return "\n".join(lines)


def _task_help(task: Task) -> str:
    """One task's help: its name and description, then dependencies, environment and flags."""
    lines = [f"{task.name}  {task.description}".rstrip()]
    if task.depends_on:
        lines.append(f"  depends on: {', '.join(task.depends_on)}")
    if task.requires:
        lines.append(f"  environment: {', '.join(task.requires)}")
    if task.options:
        lines.append("  flags:")
        lines.extend(_flag_lines(task.options, "    "))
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


def _task_flags(
    tokens: Sequence[str],
) -> tuple[list[str], dict[str, list[str]], list[str]]:
    """Group task tokens: a `--flag` belongs to the task named before it.

    `--help` and `-h` are not flags: the third value lists the tasks that asked for help, in
    command-line order. A help token before any task name is ignored (`_split_argv` sends it
    to argparse first).
    """
    names: list[str] = []
    flags: dict[str, list[str]] = {}
    helped: list[str] = []
    current = ""
    for token in tokens:
        if token in ("--help", "-h"):
            if current and current not in helped:
                helped.append(current)
        elif token.startswith("--"):
            flags[current].append(token[2:])
        else:
            current = token
            if current not in flags:
                names.append(current)
                flags[current] = []
    return names, flags, helped


def _error(message: object) -> int:
    print(f"sedrix: error: {message}", file=sys.stderr)
    return 2


def main(argv: Sequence[str] | None = None) -> int:
    """Run the command line and return the process exit code."""
    parser = argparse.ArgumentParser(
        prog="sedrix",
        usage=(
            "%(prog)s [--project-dir DIR] [--list] [--version] [--help] "
            "[TASK [--FLAG ...] [--help]] ..."
        ),
        description="A typed, plugin-extensible build tool for Blender extensions.",
        epilog=(
            "Every --flag after a task name belongs to that task, up to the next task name: "
            "'sedrix manifest --check build' gives manifest the flag check. "
            "Global options such as --project-dir must come before the first task name; "
            "after one they are read as flags of that task. "
            "'sedrix TASK --help' (or -h) describes that task and runs nothing."
        ),
        allow_abbrev=False,
    )
    parser.add_argument(
        "--version",
        action="version",
        version=f"%(prog)s {version('sedrix')}",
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
    task_names, task_flags, helped = _task_flags(tail)

    try:
        project = load_project(args.project_dir)
    except SedrixError as error:
        return _error(error)

    if args.list or not task_names:
        print(_listing(project))
        return 0

    if helped:
        unknown = [name for name in helped if name not in project.tasks]
        if unknown:
            return _error(unknown_tasks_message(unknown))
        print("\n\n".join(_task_help(project.tasks.get(name)) for name in helped))
        return 0

    project.subscribe(TaskPrinter())
    try:
        project.run(*task_names, options=task_flags)
    except TaskFailedError:
        return 1
    except (ConfigurationError, TaskCycleError) as error:
        return _error(project.redact(str(error)))
    except SedrixError as error:
        print(f"sedrix: error: {project.redact(str(error))}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
