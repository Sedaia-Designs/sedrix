"""Tests for the ``sedrix`` command line."""

import io
import os
import re
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from importlib.metadata import version
from pathlib import Path
from unittest import mock

from sedrix.cli import main
from sedrix.env import CI_FLAGS

SENTINEL = "s3ntinel-VALUE-9f2c"
FIXTURE = str(Path(__file__).parent / "fixtures" / "sample_extension")

LISTING = (
    "broken          Always fails\n"
    "build           Build the extension zip into the output folder\n"
    "bundle          Bundle the sample extension\n"
    "env             List environment keys and secrets\n"
    "hello           Say hello\n"
    "    --loud  print in upper case\n"
    "manifest        Write blender_manifest.toml from blender.Extension\n"
    "    --check  write nothing; fail if the file is stale\n"
    "no-description\n"
    "validate        Validate the extension with Blender's own checks\n"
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
        self.assertIn("usage: sedrix", out)
        self.assertIn("--version", out)
        self.assertIn("--project-dir", out)

    def test_version_prints_the_installed_version(self) -> None:
        code, out, _ = self.run_main(["--version"])
        self.assertEqual(code, 0)
        self.assertEqual(out.strip(), f"sedrix {version('sedrix')}")

    def test_list_prints_the_fixture_tasks(self) -> None:
        code, out, err = self.run_main(["--project-dir", FIXTURE, "--list"])
        self.assertEqual(code, 0)
        self.assertEqual(out, LISTING)
        self.assertEqual(err, "")

    def test_task_help_shows_description_dependencies_and_flags(self) -> None:
        manifest = Path(FIXTURE) / "src" / "blender_manifest.toml"
        before = manifest.read_bytes()
        code, out, err = self.run_main(["--project-dir", FIXTURE, "manifest", "--help"])
        self.assertEqual(code, 0)
        self.assertEqual(
            out,
            "manifest  Write blender_manifest.toml from blender.Extension\n"
            "  flags:\n"
            "    --check  write nothing; fail if the file is stale\n",
        )
        self.assertEqual(err, "")
        self.assertEqual(manifest.read_bytes(), before)

    def test_task_help_lists_dependencies(self) -> None:
        code, out, err = self.run_main(["--project-dir", FIXTURE, "build", "--help"])
        self.assertEqual(code, 0)
        self.assertEqual(
            out,
            "build  Build the extension zip into the output folder\n  depends on: validate\n",
        )
        self.assertEqual(err, "")

    def test_short_help_matches_long_help(self) -> None:
        long = self.run_main(["--project-dir", FIXTURE, "manifest", "--help"])
        short = self.run_main(["--project-dir", FIXTURE, "manifest", "-h"])
        self.assertEqual(short, long)

    def test_task_help_for_a_plain_task_is_one_line(self) -> None:
        code, out, _ = self.run_main(["--project-dir", FIXTURE, "no-description", "--help"])
        self.assertEqual(code, 0)
        self.assertEqual(out, "no-description\n")
        code, out, _ = self.run_main(["--project-dir", FIXTURE, "env", "--help"])
        self.assertEqual(out, "env  List environment keys and secrets\n")

    def test_task_help_for_an_unknown_task_exits_two(self) -> None:
        code, out, err = self.run_main(["--project-dir", FIXTURE, "nope", "--help"])
        self.assertEqual(code, 2)
        self.assertEqual(out, "")
        self.assertEqual(err, "sedrix: error: unknown tasks: 'nope'\n")

    def test_help_applies_only_to_the_task_before_it_and_runs_nothing(self) -> None:
        code, out, err = self.run_main(["--project-dir", FIXTURE, "hello", "build", "--help"])
        self.assertEqual(code, 0)
        self.assertEqual(
            out, "build  Build the extension zip into the output folder\n  depends on: validate\n"
        )
        self.assertEqual(err, "")

    def test_help_for_several_tasks_is_separated_by_a_blank_line(self) -> None:
        code, out, _ = self.run_main(
            ["--project-dir", FIXTURE, "hello", "-h", "bundle", "--help"]
        )
        self.assertEqual(code, 0)
        self.assertEqual(
            out,
            "hello  Say hello\n  flags:\n    --loud  print in upper case\n"
            "\n"
            "bundle  Bundle the sample extension\n  depends on: hello\n",
        )

    def test_other_flags_next_to_help_are_not_validated(self) -> None:
        code, out, err = self.run_main(
            ["--project-dir", FIXTURE, "manifest", "--nope", "--help"]
        )
        self.assertEqual(code, 0)
        self.assertTrue(out.startswith("manifest  Write"))
        self.assertEqual(err, "")

    def test_manifest_check_passes_on_the_committed_fixture_manifest(self) -> None:
        code, _, err = self.run_main(["--project-dir", FIXTURE, "manifest", "--check"])
        self.assertEqual(code, 0)
        self.assertIn("> manifest\n", err)
        self.assertNotIn("out of date", err)

    def test_no_tasks_lists_them_too(self) -> None:
        code, out, _ = self.run_main(["--project-dir", FIXTURE])
        self.assertEqual(code, 0)
        self.assertEqual(out, LISTING)

    def test_project_without_tasks_lists_only_env(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            (Path(folder) / "build.py").write_text(
                "from sedrix import Project\nproject = Project(__file__)\n",
                encoding="utf-8",
            )
            code, out, _ = self.run_main(["--project-dir", folder])
        self.assertEqual(code, 0)
        self.assertEqual(out, "env  List environment keys and secrets\n")

    def test_running_a_task_prints_progress_in_order(self) -> None:
        code, out, err = self.run_main(["--project-dir", FIXTURE, "bundle"])
        self.assertEqual(code, 0)
        self.assertEqual(out, "hello, sample extension\nbuilt\n")
        self.assertRegex(
            err, r"\A> hello\n  done in \d+\.\d\d s\n> bundle\n  done in \d+\.\d\d s\n\Z"
        )

    def test_failing_task_exits_one_with_its_line(self) -> None:
        code, _, err = self.run_main(["--project-dir", FIXTURE, "broken"])
        self.assertEqual(code, 1)
        self.assertEqual(err, "> broken\nx broken: the sample task failed on purpose\n")

    def test_unknown_task_exits_two_with_one_line(self) -> None:
        code, out, err = self.run_main(["--project-dir", FIXTURE, "nope"])
        self.assertEqual(code, 2)
        self.assertEqual(out, "")
        self.assertEqual(err, "sedrix: error: unknown tasks: 'nope'\n")

    def test_missing_project_dir_exits_two(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            code, _, err = self.run_main(["--project-dir", folder, "--list"])
        self.assertEqual(code, 2)
        self.assertRegex(err, r"\Asedrix: error: no build\.py in .+\n\Z")
        self.assertEqual(len(err.splitlines()), 1)

    def test_argparse_misuse_exits_two(self) -> None:
        code, _, err = self.run_main(["--no-such-flag"])
        self.assertEqual(code, 2)
        self.assertIn("usage: sedrix", err)

    def test_task_flag_reaches_its_task(self) -> None:
        code, out, _ = self.run_main(["--project-dir", FIXTURE, "hello", "--loud"])
        self.assertEqual(code, 0)
        self.assertEqual(out, "HELLO, SAMPLE EXTENSION\n")

    def test_task_without_flag_gets_false(self) -> None:
        _, out, _ = self.run_main(["--project-dir", FIXTURE, "hello"])
        self.assertEqual(out, "hello, sample extension\n")

    def test_flag_goes_to_the_task_before_it_not_a_dependency(self) -> None:
        code, out, _ = self.run_main(["--project-dir", FIXTURE, "bundle", "--loud"])
        self.assertEqual(code, 2)
        self.assertEqual(out, "")

    def test_two_tasks_with_their_own_flags(self) -> None:
        code, out, _ = self.run_main(["--project-dir", FIXTURE, "hello", "--loud", "bundle"])
        self.assertEqual(code, 0)
        self.assertEqual(out, "HELLO, SAMPLE EXTENSION\nbuilt\n")

    def test_repeated_task_merges_flags(self) -> None:
        argv = ["--project-dir", FIXTURE, "bundle", "hello", "bundle", "hello", "--loud"]
        code, out, _ = self.run_main(argv)
        self.assertEqual(code, 0)
        self.assertEqual(out, "HELLO, SAMPLE EXTENSION\nbuilt\n")

    def test_unknown_flag_exits_two_before_anything_runs(self) -> None:
        argv = ["--project-dir", FIXTURE, "hello", "--nope", "bundle", "--x"]
        code, out, err = self.run_main(argv)
        self.assertEqual(code, 2)
        self.assertEqual(out, "")
        self.assertEqual(
            err,
            "sedrix: error: invalid task flags: bundle --x (not declared), "
            "hello --nope (not declared)\n",
        )

    def test_project_dir_after_a_task_is_a_task_flag(self) -> None:
        code, out, err = self.run_main(["--project-dir", FIXTURE, "hello", f"--project-dir={FIXTURE}"])
        self.assertEqual(code, 2)
        self.assertEqual(out, "")
        self.assertIn("invalid task flags", err)

    def test_help_documents_flag_placement(self) -> None:
        _, out, _ = self.run_main(["--help"])
        self.assertIn("before the first task name", out)

    def test_unknown_flag_before_a_task_is_a_usage_error(self) -> None:
        code, _, err = self.run_main(["--loud", "hello"])
        self.assertEqual(code, 2)
        self.assertIn("usage: sedrix", err)


class CliEnvironmentTests(unittest.TestCase):
    BUILD = (
        "from sedrix import Project\n"
        "project = Project(__file__)\n"
        "token = project.secret('SEDRIX_TEST_TOKEN', description='test token')\n"
        "@project.task(secrets=['SEDRIX_TEST_TOKEN'])\n"
        "def push():\n"
        "    raise __import__('sedrix').SedrixError('rejected ' + token.reveal())\n"
    )

    def run_in(self, environ: dict[str, str], argv: list[str]) -> tuple[int, str, str]:
        with tempfile.TemporaryDirectory() as folder:
            (Path(folder) / "build.py").write_text(self.BUILD, encoding="utf-8")
            out, err = io.StringIO(), io.StringIO()
            with (
                mock.patch.dict(os.environ, environ),
                mock.patch("sedrix.env.sys.platform", "linux"),
                redirect_stdout(out),
                redirect_stderr(err),
            ):
                # Outside CI, so a CI runner's own flags do not add `::add-mask::` lines.
                for key in ("SEDRIX_TEST_TOKEN", *CI_FLAGS):
                    os.environ.pop(key, None)
                os.environ.update(environ)
                code = main(["--project-dir", folder, *argv])
        return code, out.getvalue(), err.getvalue()

    def test_missing_key_exits_two_naming_it(self) -> None:
        code, out, err = self.run_in({}, ["push"])
        self.assertEqual(code, 2)
        self.assertEqual(out, "")
        self.assertEqual(
            err, "sedrix: error: missing environment keys: SEDRIX_TEST_TOKEN (test token)\n"
        )

    def test_help_shows_environment_keys_without_checking_them(self) -> None:
        code, out, err = self.run_in({}, ["push", "--help"])
        self.assertEqual(code, 0)
        self.assertEqual(out, "push\n  environment: SEDRIX_TEST_TOKEN\n")
        self.assertEqual(err, "")

    def test_env_task_lists_without_value(self) -> None:
        code, out, err = self.run_in({"SEDRIX_TEST_TOKEN": SENTINEL}, ["env"])
        self.assertEqual(code, 0)
        self.assertEqual(out, "SEDRIX_TEST_TOKEN  secret  environment  test token\n")
        self.assertNotIn(SENTINEL, err)

    def test_failing_task_output_is_redacted(self) -> None:
        code, out, err = self.run_in({"SEDRIX_TEST_TOKEN": SENTINEL}, ["push"])
        self.assertEqual(code, 1)
        self.assertNotIn(SENTINEL, out + err)
        self.assertIn("x push: rejected ***", err)

    def test_fixture_env_task_lists_only_the_toolchain_keys(self) -> None:
        code, out, _ = self.run_main(["--project-dir", FIXTURE, "env"])
        self.assertEqual(code, 0)
        keys = [line.split()[0] for line in out.splitlines()]
        self.assertEqual(
            keys, ["BLENDER_PATH", "LOCALAPPDATA", "SEDRIX_CACHE", "XDG_CACHE_HOME"]
        )

    run_main = CliTests.run_main


if __name__ == "__main__":
    unittest.main()
