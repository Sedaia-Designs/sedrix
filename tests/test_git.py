"""Tests for the git plugin: the `GitCli` adapter, the checks and the `git-check` task."""

import io
import unittest
from collections.abc import Mapping, Sequence
from contextlib import redirect_stdout
from pathlib import Path

from sedaia_build import Project
from sedaia_build.env import CommandResult
from sedaia_build.errors import ConfigurationError, GitError, TaskFailedError
from sedaia_build.plugins import git
from sedaia_build.plugins.git import (
    Git,
    GitCli,
    check_clean,
    check_release_branch,
    check_tag_free,
    current_branch,
    describe,
    register_git_tasks,
)

ROOT = Path("/work/project")
C = ["git", "-C", str(ROOT)]


class FakeRunner:
    def __init__(self, result: CommandResult | None = None, error: OSError | None = None) -> None:
        self.result = result or CommandResult(0, "")
        self.error = error
        self.calls: list[list[str]] = []

    def __call__(self, argv: Sequence[str]) -> CommandResult:
        self.calls.append(list(argv))
        if self.error is not None:
            raise self.error
        return self.result


class FakeVcs:
    def __init__(
        self,
        branch: str | None = "main",
        status: list[str] | None = None,
        local: set[str] | None = None,
        remote: set[str] | None = None,
    ) -> None:
        self.branch = branch
        self.lines = status or []
        self.local = local or set()
        self.remote = remote or set()
        self.calls: list[str] = []

    def current_branch(self) -> str | None:
        self.calls.append("branch")
        return self.branch

    def status(self) -> list[str]:
        self.calls.append("status")
        return self.lines

    def local_tag_exists(self, tag: str) -> bool:
        self.calls.append(f"local {tag}")
        return tag in self.local

    def remote_tag_exists(self, remote: str, tag: str) -> bool:
        self.calls.append(f"remote {remote} {tag}")
        return tag in self.remote

    def describe(self) -> str:
        self.calls.append("describe")
        return "r1-2-gabc"

    def head(self) -> str:
        self.calls.append("head")
        return "a" * 40


def project(environ: Mapping[str, str] | None = None) -> Project:
    return Project(ROOT / "build.py", environ=dict(environ or {}), platform="linux")


def ci(ref: str | None, flag: str = "GITHUB_ACTIONS") -> dict[str, str]:
    env = {flag: "true"}
    if ref is not None:
        env["GITHUB_REF"] = ref
    return env


class GitCliTests(unittest.TestCase):
    def cli(self, result: CommandResult | None = None, error: OSError | None = None):
        runner = FakeRunner(result, error)
        return GitCli(ROOT, runner), runner

    def test_branch_name_and_argv(self) -> None:
        cli, runner = self.cli(CommandResult(0, "feature/x\n"))
        self.assertEqual(cli.current_branch(), "feature/x")
        self.assertEqual(runner.calls, [[*C, "symbolic-ref", "--short", "-q", "HEAD"]])

    def test_head_argv_and_sha(self) -> None:
        sha = "0123456789abcdef" * 2 + "01234567"
        cli, runner = self.cli(CommandResult(0, sha + "\n"))
        self.assertEqual(cli.head(), sha)
        self.assertEqual(runner.calls, [[*C, "rev-parse", "--verify", "HEAD^{commit}"]])

    def test_head_accepts_sha256(self) -> None:
        sha = "ab" * 32
        cli, _ = self.cli(CommandResult(0, sha + "\n"))
        self.assertEqual(cli.head(), sha)

    def test_head_rejects_bad_output(self) -> None:
        for output in ("", "main\n", "ABCDEF" * 7 + "ABCD\n", "a" * 39 + "\n", "a" * 41 + "\n"):
            with self.subTest(output=output):
                cli, _ = self.cli(CommandResult(0, output))
                with self.assertRaises(GitError):
                    cli.head()

    def test_head_nonzero_exit_is_git_error(self) -> None:
        cli, _ = self.cli(CommandResult(128, "", "fatal: no commit"))
        with self.assertRaisesRegex(GitError, "exit code 128"):
            cli.head()

    def test_detached_head_is_none(self) -> None:
        cli, _ = self.cli(CommandResult(1, ""))
        self.assertIsNone(cli.current_branch())

    def test_branch_other_exit_is_error(self) -> None:
        cli, _ = self.cli(CommandResult(128, "", "fatal: not a git repository\n"))
        with self.assertRaisesRegex(GitError, r"(?s)symbolic-ref failed with exit code 128.*not a git"):
            cli.current_branch()

    def test_status_lines_and_argv(self) -> None:
        cli, runner = self.cli(CommandResult(0, " M a.py\n?? b.py\n"))
        self.assertEqual(cli.status(), [" M a.py", "?? b.py"])
        self.assertEqual(runner.calls, [[*C, "status", "--porcelain"]])

    def test_status_clean_and_error(self) -> None:
        cli, _ = self.cli(CommandResult(0, ""))
        self.assertEqual(cli.status(), [])
        cli, _ = self.cli(CommandResult(1, "", "boom"))
        with self.assertRaisesRegex(GitError, "status failed"):
            cli.status()

    def test_local_tag_codes_and_argv(self) -> None:
        cli, runner = self.cli(CommandResult(0, "abc\n"))
        self.assertTrue(cli.local_tag_exists("r1"))
        self.assertEqual(runner.calls, [[*C, "rev-parse", "-q", "--verify", "refs/tags/r1"]])
        cli, _ = self.cli(CommandResult(1, ""))
        self.assertFalse(cli.local_tag_exists("r1"))
        cli, _ = self.cli(CommandResult(128, "", "bad"))
        with self.assertRaisesRegex(GitError, r"(?s)rev-parse failed.*'r1'"):
            cli.local_tag_exists("r1")

    def test_remote_tag_codes_and_argv(self) -> None:
        cli, runner = self.cli(CommandResult(0, "abc\trefs/tags/r1\n"))
        self.assertTrue(cli.remote_tag_exists("origin", "r1"))
        self.assertEqual(
            runner.calls, [[*C, "ls-remote", "--exit-code", "--tags", "origin", "refs/tags/r1"]]
        )
        cli, _ = self.cli(CommandResult(2, ""))
        self.assertFalse(cli.remote_tag_exists("origin", "r1"))
        cli, _ = self.cli(CommandResult(128, "", "a\nb\nc\nd\ne\nf\nunreachable"))
        with self.assertRaises(GitError) as caught:
            cli.remote_tag_exists("origin", "r1")
        text = str(caught.exception)
        self.assertIn("'r1'", text)
        self.assertIn("'origin'", text)
        self.assertIn("ls-remote", text)
        self.assertIn("unreachable", text)
        self.assertNotIn("\na\n", text)

    def test_describe(self) -> None:
        cli, runner = self.cli(CommandResult(0, "r1-2-gabc\n"))
        self.assertEqual(cli.describe(), "r1-2-gabc")
        self.assertEqual(runner.calls, [[*C, "describe", "--tags", "--always"]])
        cli, _ = self.cli(CommandResult(128, "", "fatal"))
        with self.assertRaisesRegex(GitError, "describe failed"):
            cli.describe()

    def test_oserror_becomes_git_error(self) -> None:
        cli, _ = self.cli(error=FileNotFoundError(2, "No such file or directory"))
        with self.assertRaisesRegex(GitError, "could not run git status.*No such file"):
            cli.status()

    def test_invalid_names_never_reach_argv(self) -> None:
        cli, runner = self.cli()
        with self.assertRaises(GitError):
            cli.local_tag_exists("--upload-pack=x")
        with self.assertRaises(GitError):
            cli.remote_tag_exists("-o", "r1")
        with self.assertRaises(GitError):
            cli.remote_tag_exists("origin", "a b")
        self.assertEqual(runner.calls, [])


    def test_credentials_in_stderr_urls_are_masked(self) -> None:
        cli, _ = self.cli(
            CommandResult(128, "", "fatal: unable to access 'https://bot:SENTINEL-TOKEN@forge.example/r.git/'")
        )
        with self.assertRaises(GitError) as caught:
            cli.remote_tag_exists("origin", "r1")
        self.assertNotIn("SENTINEL-TOKEN", str(caught.exception))
        self.assertIn("https://***@forge.example/r.git/", str(caught.exception))


class GitConfigTests(unittest.TestCase):
    def test_defaults(self) -> None:
        config = Git()
        self.assertEqual((config.release_branch, config.remote), ("main", "origin"))

    def test_accepts_good_names(self) -> None:
        config = Git()
        config.release_branch = "release/1.x"
        config.remote = "upstream"
        self.assertEqual(config.release_branch, "release/1.x")

    def test_rejects_bad_names(self) -> None:
        bad = [
            "", "a b", "a\tb", "a\x01b", "-x", "a..b", "a~b", "a^b", "a:b", "a?b", "a*b",
            "a[b", "a\\b", "a/", "a.lock", "a@{b", 5,
        ]  # fmt: skip
        for value in bad:
            with self.subTest(value=value):
                with self.assertRaises(ConfigurationError):
                    Git().release_branch = value  # pyright: ignore[reportAttributeAccessIssue]
        with self.assertRaisesRegex(ConfigurationError, r"git\.Git\.remote"):
            Git().remote = "-o"


class CurrentBranchTests(unittest.TestCase):
    def test_ci_heads_ref(self) -> None:
        vcs = FakeVcs(branch="other")
        for flag in ("GITHUB_ACTIONS", "FORGEJO_ACTIONS"):
            with self.subTest(flag=flag):
                lazy_branch = current_branch(project(ci("refs/heads/feature/x", flag)), vcs)
                self.assertEqual(lazy_branch.get(), "feature/x")
        self.assertEqual(vcs.calls, [])

    def test_ci_tag_ref_fails(self) -> None:
        with self.assertRaisesRegex(GitError, "refs/tags/r1"):
            current_branch(project(ci("refs/tags/r1")), FakeVcs()).get()

    def test_ci_missing_ref_fails(self) -> None:
        with self.assertRaisesRegex(GitError, "GITHUB_REF"):
            current_branch(project(ci(None)), FakeVcs()).get()

    def test_ci_empty_branch_name_fails(self) -> None:
        with self.assertRaises(GitError):
            current_branch(project(ci("refs/heads/")), FakeVcs()).get()

    def test_false_flag_uses_vcs(self) -> None:
        vcs = FakeVcs(branch="dev")
        env = {"GITHUB_ACTIONS": "false", "GITHUB_REF": "refs/heads/ignored"}
        self.assertEqual(current_branch(project(env), vcs).get(), "dev")

    def test_local_branch(self) -> None:
        self.assertEqual(current_branch(project(), FakeVcs(branch="dev")).get(), "dev")

    def test_detached_head_locally(self) -> None:
        with self.assertRaisesRegex(GitError, "detached"):
            current_branch(project(), FakeVcs(branch=None)).get()

    def test_describe(self) -> None:
        vcs = FakeVcs()
        value = describe(project(), vcs)
        self.assertEqual(vcs.calls, [])
        self.assertEqual(value.get(), "r1-2-gabc")


class CheckTests(unittest.TestCase):
    def test_release_branch_ok_and_wrong(self) -> None:
        check_release_branch(project(), FakeVcs(branch="main"))
        with self.assertRaisesRegex(GitError, r"'dev'.*'main'"):
            check_release_branch(project(), FakeVcs(branch="dev"))

    def test_release_branch_follows_config(self) -> None:
        p = project()
        with p.configure(Git) as config:
            config.release_branch = "release"
        check_release_branch(p, FakeVcs(branch="release"))
        with self.assertRaises(GitError):
            check_release_branch(p, FakeVcs(branch="main"))

    def test_release_branch_in_ci(self) -> None:
        check_release_branch(project(ci("refs/heads/main")), FakeVcs(branch="x"))
        with self.assertRaisesRegex(GitError, "refs/heads/feature|'feature'"):
            check_release_branch(project(ci("refs/heads/feature")), FakeVcs())
        with self.assertRaisesRegex(GitError, "refs/tags/x"):
            check_release_branch(project(ci("refs/tags/x")), FakeVcs())

    def test_release_branch_detached(self) -> None:
        with self.assertRaisesRegex(GitError, "detached"):
            check_release_branch(project(), FakeVcs(branch=None))

    def test_clean(self) -> None:
        check_clean(project(), FakeVcs())

    def test_dirty_with_untracked(self) -> None:
        with self.assertRaises(GitError) as caught:
            check_clean(project(), FakeVcs(status=[" M a.py", "?? new.txt"]))
        text = str(caught.exception)
        self.assertIn("a.py", text)
        self.assertIn("new.txt", text)
        self.assertNotIn("more", text)

    def test_many_paths_are_truncated(self) -> None:
        lines = [f" M f{i}.py" for i in range(8)]
        with self.assertRaises(GitError) as caught:
            check_clean(project(), FakeVcs(status=lines))
        text = str(caught.exception)
        self.assertIn("f4.py", text)
        self.assertNotIn("f5.py", text)
        self.assertIn("and 3 more", text)

    def test_tag_free(self) -> None:
        vcs = FakeVcs()
        check_tag_free(project(), "r1", vcs)
        self.assertEqual(vcs.calls, ["local r1", "remote origin r1"])

    def test_tag_exists_locally_skips_remote(self) -> None:
        vcs = FakeVcs(local={"r1"}, remote={"r1"})
        with self.assertRaisesRegex(GitError, "'r1' already exists locally"):
            check_tag_free(project(), "r1", vcs)
        self.assertEqual(vcs.calls, ["local r1"])

    def test_tag_on_remote_only(self) -> None:
        p = project()
        with p.configure(Git) as config:
            config.remote = "upstream"
        with self.assertRaisesRegex(GitError, "'r1' already exists on remote 'upstream'"):
            check_tag_free(p, "r1", FakeVcs(remote={"r1"}))

    def test_invalid_tag_names(self) -> None:
        vcs = FakeVcs()
        for tag in ("", "-r", "a b", "a..b", "a.lock", "a/", "a@{1}", "a~1", "a:b"):
            with self.subTest(tag=tag):
                with self.assertRaises(GitError):
                    check_tag_free(project(), tag, vcs)
        self.assertEqual(vcs.calls, [])


class LazinessAndTaskTests(unittest.TestCase):
    def test_configuring_and_applying_never_call_vcs(self) -> None:
        vcs = FakeVcs()
        p = project()
        with p.configure(Git) as config:
            config.release_branch = "main"
        register_git_tasks(p, vcs)
        current_branch(p, vcs)
        describe(p, vcs)
        self.assertEqual(vcs.calls, [])
        self.assertIn("git-check", p.tasks)

    def test_apply_registers_task_without_running_git(self) -> None:
        p = project()
        p.apply(Git)
        task = p.tasks.get("git-check")
        self.assertEqual(task.description, "Check the release branch and a clean working tree")
        self.assertEqual(task.depends_on, ())

    def test_apply_declares_ci_keys_for_the_env_task(self) -> None:
        p = project()
        register_git_tasks(p, FakeVcs())
        out = io.StringIO()
        with redirect_stdout(out):
            p.run("env")
        for key in ("GITHUB_ACTIONS", "FORGEJO_ACTIONS", "GITHUB_REF"):
            self.assertIn(key, out.getvalue())

    def test_task_output(self) -> None:
        vcs = FakeVcs()
        p = project()
        register_git_tasks(p, vcs)
        out = io.StringIO()
        with redirect_stdout(out):
            p.run("git-check")
        self.assertIn("on release branch main, working tree clean", out.getvalue())
        self.assertEqual(vcs.calls, ["branch", "status"])

    def test_task_fails_on_wrong_branch_and_dirty_tree(self) -> None:
        p = project()
        register_git_tasks(p, FakeVcs(branch="dev"))
        with redirect_stdout(io.StringIO()), self.assertRaises(TaskFailedError):
            p.run("git-check")
        p = project()
        register_git_tasks(p, FakeVcs(status=["?? x"]))
        with redirect_stdout(io.StringIO()), self.assertRaisesRegex(TaskFailedError, "not clean"):
            p.run("git-check")

    def test_default_vcs_is_real_git_cli(self) -> None:
        self.assertIsInstance(git._real_vcs(project()), GitCli)  # pyright: ignore[reportPrivateUsage]


if __name__ == "__main__":
    unittest.main()
