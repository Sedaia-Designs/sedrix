"""Tests for the ``sedaia-build`` command line."""

import io
import re
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from importlib.metadata import version
from pathlib import Path

from sedaia_build.cli import main

FIXTURE = str(Path(__file__).parent / "fixtures" / "sample_extension")

LISTING = (
    "broken          Always fails\n"
    "build           Build the sample extension\n"
    "hello           Say hello\n"
    "no-description\n"
)


class CliTests(unittest.TestCase):
    def run_main(self, argv: list[str]) -> tuple[int, str, str]:
        out = io.StringIO()
        err = io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            try:
                code = main(argv)
            except SystemExit as exit_:
                code = exit_.code if isinstance(exit_.code, int) else 1
        return code, out.getvalue(), err.getvalue()

    def test_help_exits_zero_and_describes_the_command(self) -> None:
        code, out, _ = self.run_main(["--help"])
        self.assertEqual(code, 0)
        self.assertIn("usage: sedaia-build", out)
        self.assertIn("--version", out)
        self.assertIn("--project-dir", out)

    def test_version_prints_the_installed_version(self) -> None:
        code, out, _ = self.run_main(["--version"])
        self.assertEqual(code, 0)
        self.assertEqual(out.strip(), f"sedaia-build {version('sedaia-build')}")

    def test_list_prints_the_fixture_tasks(self) -> None:
        code, out, err = self.run_main(["--project-dir", FIXTURE, "--list"])
        self.assertEqual(code, 0)
        self.assertEqual(out, LISTING)
        self.assertEqual(err, "")

    def test_no_tasks_lists_them_too(self) -> None:
        code, out, _ = self.run_main(["--project-dir", FIXTURE])
        self.assertEqual(code, 0)
        self.assertEqual(out, LISTING)

    def test_project_without_tasks_says_so(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            (Path(folder) / "build.py").write_text(
                "from sedaia_build import Project\nproject = Project(__file__)\n",
                encoding="utf-8",
            )
            code, out, _ = self.run_main(["--project-dir", folder])
        self.assertEqual(code, 0)
        self.assertEqual(out, "no tasks registered\n")

    def test_running_a_task_prints_progress_in_order(self) -> None:
        code, out, err = self.run_main(["--project-dir", FIXTURE, "build"])
        self.assertEqual(code, 0)
        self.assertEqual(out, "hello, sample extension\nbuilt\n")
        self.assertRegex(
            err, r"\A> hello\n  done in \d+\.\d\d s\n> build\n  done in \d+\.\d\d s\n\Z"
        )

    def test_failing_task_exits_one_with_its_line(self) -> None:
        code, _, err = self.run_main(["--project-dir", FIXTURE, "broken"])
        self.assertEqual(code, 1)
        self.assertEqual(err, "> broken\nx broken: the sample task failed on purpose\n")

    def test_unknown_task_exits_two_with_one_line(self) -> None:
        code, out, err = self.run_main(["--project-dir", FIXTURE, "nope"])
        self.assertEqual(code, 2)
        self.assertEqual(out, "")
        self.assertEqual(err, "sedaia-build: error: unknown tasks: 'nope'\n")

    def test_missing_project_dir_exits_two(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            code, _, err = self.run_main(["--project-dir", folder, "--list"])
        self.assertEqual(code, 2)
        self.assertRegex(err, r"\Asedaia-build: error: no build\.py in .+\n\Z")
        self.assertEqual(len(err.splitlines()), 1)

    def test_argparse_misuse_exits_two(self) -> None:
        code, _, err = self.run_main(["--no-such-flag"])
        self.assertEqual(code, 2)
        self.assertIn("usage: sedaia-build", err)


if __name__ == "__main__":
    unittest.main()
