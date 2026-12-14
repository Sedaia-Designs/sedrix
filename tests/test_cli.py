"""Tests for the ``sedaia-build`` command-line skeleton."""

import io
import unittest
from contextlib import redirect_stdout
from importlib.metadata import version

from sedaia_build.cli import main


class CliTests(unittest.TestCase):
    def run_main(self, argv: list[str]) -> tuple[int, str]:
        out = io.StringIO()
        with redirect_stdout(out):
            try:
                code = main(argv)
            except SystemExit as exit_:
                code = exit_.code if isinstance(exit_.code, int) else 1
        return code, out.getvalue()

    def test_help_exits_zero_and_describes_the_command(self) -> None:
        code, out = self.run_main(["--help"])
        self.assertEqual(code, 0)
        self.assertIn("usage: sedaia-build", out)
        self.assertIn("--version", out)

    def test_version_prints_the_installed_version(self) -> None:
        code, out = self.run_main(["--version"])
        self.assertEqual(code, 0)
        self.assertEqual(out.strip(), f"sedaia-build {version('sedaia-build')}")

    def test_no_arguments_reports_no_tasks(self) -> None:
        code, out = self.run_main([])
        self.assertEqual(code, 0)
        self.assertEqual(out.strip(), "no tasks registered")


if __name__ == "__main__":
    unittest.main()
