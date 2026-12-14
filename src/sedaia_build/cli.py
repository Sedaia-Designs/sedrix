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
    return "\n".join(f"{task.name:<{width}}  {task.description}".rstrip() for task in tasks)


def _error(message: object) -> int:
    print(f"sedaia-build: error: {message}", file=sys.stderr)
    return 2


def main(argv: Sequence[str] | None = None) -> int:
    """Run the command line and return the process exit code."""
    parser = argparse.ArgumentParser(
        prog="sedaia-build",
        description="A typed, plugin-extensible build tool for Blender extensions.",
    )
    parser.add_argument(
        "--version",
        action="version",
        version=f"%(prog)s {version('sedaia-build')}",
    )
    parser.add_argument("tasks", nargs="*", metavar="TASK", help="tasks to run")
    parser.add_argument(
        "--project-dir",
        default=".",
        metavar="DIR",
        help="folder holding build.py (default: current directory)",
    )
    parser.add_argument("--list", action="store_true", help="list the project's tasks")
    args = parser.parse_args(argv)

    try:
        project = load_project(args.project_dir)
    except SedaiaBuildError as error:
        return _error(error)

    if args.list or not args.tasks:
        print(_listing(project))
        return 0

    project.subscribe(TaskPrinter())
    try:
        project.run(*args.tasks)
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
