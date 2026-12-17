"""Command-line interface for Sedrix."""
import argparse

def main(argv: Sequence[str] | None = None) -> int:
    """Run the command line and return the process exit code"""

    parser = argparse.ArgumentParser(
        prog="sedrix",
        usage=(
            "%(prog)s [--project-dir DIR] [--list] [--version] [--help] "
            "[TASK [--FLAG ...] [--help]] ..."
        ),
        description="A typed, plugin-extensible build tool for uv based Python projects",
        epilog=(),
        allow_abbrev=False,
    )

    parser.add_argument(
        "--version",
        action="version",
        version=f"%(prog)s {version('sedrix')}",
    )

    return 0