"""Command-line entry point for ``sedaia-build``.

This is a skeleton. The full CLI (task listing, ``--project-dir``, the event printer and
exit codes) arrives in plan step 2. No design pattern applies yet: the module only parses
two flags and has no collaborators to hide, swap or notify.
"""

import argparse
from collections.abc import Sequence
from importlib.metadata import version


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
    parser.parse_args(argv)
    print("no tasks registered")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
