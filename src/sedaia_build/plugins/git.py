"""The git plugin: release branch, clean tree and tag checks, and the `git-check` task.

Pattern: Builder (`Git` is configured field by field and validated as it is set, through
`sedaia_build.config`), Strategy (`Vcs` is the injected way to ask a repository questions, so
tests swap in a fake), Adapter (`GitCli` turns git's exit codes and output into answers and
`GitError`, so nothing past it sees either), and Facade (`current_branch`, `describe` and the
`check_*` functions give a release small, task-shaped calls). Nothing runs git while
`build.py` is configuring: the functions return lazies or check when called.
"""

import re
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Protocol

from sedaia_build.config import Validated, setting
from sedaia_build.env import CI_FLAGS, Env, CommandResult, CommandRunner, bool_flag, run_command
from sedaia_build.errors import GitError
from sedaia_build.lazy import Lazy

if TYPE_CHECKING:
    from sedaia_build.project import Project

GITHUB_REF = "GITHUB_REF"
_HEADS = "refs/heads/"
_TAIL_LINES = 5
_LISTED_PATHS = 5
_FORBIDDEN = frozenset("~^:?*[\\")
_SHA = re.compile(r"(?:[0-9a-f]{40}|[0-9a-f]{64})")
_URL_USERINFO = re.compile(r"(\b[a-zA-Z][a-zA-Z0-9+.-]*://)[^/@\s]+@")


def git_name(value: object) -> None:
    """Check that `value` is a branch, tag or remote name that is safe in git's argument list.

    Raises `ValueError` with the reason when it is not.
    """
    if not isinstance(value, str):
        raise ValueError("must be a string")
    if not value:
        raise ValueError("must not be empty")
    if any(char.isspace() or ord(char) < 32 or ord(char) == 127 for char in value):
        raise ValueError("must not contain whitespace or control characters")
    if value.startswith("-"):
        raise ValueError("must not start with '-'")
    if ".." in value:
        raise ValueError("must not contain '..'")
    if "@{" in value:
        raise ValueError("must not contain '@{'")
    if any(char in _FORBIDDEN for char in value):
        raise ValueError("must not contain any of ~ ^ : ? * [ \\")
    if value.endswith("/") or value.endswith(".lock"):
        raise ValueError("must not end with '/' or '.lock'")


def _require_name(what: str, value: str) -> None:
    try:
        git_name(value)
    except ValueError as error:
        raise GitError(f"invalid {what} name {value!r}: {error}") from None


@dataclass
class Git(Validated):
    """Which branch releases come from and which remote holds the tags.

    Pattern: Builder. `project.apply(git.Git)` registers the `git-check` task.
    """

    label = "git.Git"

    release_branch: str = setting(git_name, default="main")
    remote: str = setting(git_name, default="origin")

    @classmethod
    def apply(cls, project: "Project") -> None:
        """Register the `git-check` task, asking the real git."""
        register_git_tasks(project, _real_vcs(project))


class Vcs(Protocol):
    """What the checks need to know about a repository.

    Pattern: Strategy (tests swap in a fake). Methods raise `GitError` when git cannot answer.
    """

    def current_branch(self) -> str | None:
        """The checked-out branch, or `None` when HEAD is detached."""
        ...

    def status(self) -> list[str]:
        """The `git status --porcelain` lines; empty for a clean tree."""
        ...

    def local_tag_exists(self, tag: str) -> bool:
        """Whether `tag` exists in this repository."""
        ...

    def remote_tag_exists(self, remote: str, tag: str) -> bool:
        """Whether `tag` exists on `remote`."""
        ...

    def describe(self) -> str:
        """`git describe --tags --always`."""
        ...

    def head(self) -> str:
        """The full commit SHA HEAD points at."""
        ...


def _tail(text: str) -> str:
    """The last lines of git's stderr, with any `user:password@` in a URL masked."""
    lines = [line for line in text.strip().splitlines() if line.strip()]
    return _URL_USERINFO.sub(r"\1***@", "\n".join(lines[-_TAIL_LINES:]))


class GitCli:
    """The real repository, asked through the `git` command.

    Pattern: Adapter (turns exit codes, output and `OSError` into answers and `GitError`).
    Every call runs `git -C <root> ...`.
    """

    def __init__(self, root: Path, runner: CommandRunner) -> None:
        self._root = root
        self._runner = runner

    def _run(
        self, args: Sequence[str], subject: str, accepted: Sequence[int] = (0,)
    ) -> CommandResult:
        argv = ["git", "-C", str(self._root), *args]
        command = f"git {args[0]}"
        try:
            result = self._runner(argv)
        except OSError as error:
            raise GitError(
                f"could not run {command} for {subject}: {error.strerror or error}"
            ) from None
        if result.returncode not in accepted:
            detail = _tail(result.stderr)
            message = f"{command} failed with exit code {result.returncode} for {subject}"
            raise GitError(f"{message}:\n{detail}" if detail else message)
        return result

    def current_branch(self) -> str | None:
        result = self._run(["symbolic-ref", "--short", "-q", "HEAD"], "HEAD", (0, 1))
        if result.returncode == 1:
            return None
        name = result.stdout.strip()
        if not name:
            raise GitError("git symbolic-ref gave no branch name for HEAD")
        return name

    def status(self) -> list[str]:
        result = self._run(["status", "--porcelain"], "the working tree")
        return [line for line in result.stdout.splitlines() if line.strip()]

    def local_tag_exists(self, tag: str) -> bool:
        _require_name("tag", tag)
        result = self._run(
            ["rev-parse", "-q", "--verify", f"refs/tags/{tag}"], f"tag {tag!r}", (0, 1)
        )
        return result.returncode == 0

    def remote_tag_exists(self, remote: str, tag: str) -> bool:
        _require_name("remote", remote)
        _require_name("tag", tag)
        result = self._run(
            ["ls-remote", "--exit-code", "--tags", remote, f"refs/tags/{tag}"],
            f"tag {tag!r} on remote {remote!r}",
            (0, 2),
        )
        return result.returncode == 0

    def describe(self) -> str:
        result = self._run(["describe", "--tags", "--always"], "HEAD")
        text = result.stdout.strip()
        if not text:
            raise GitError("git describe gave no output")
        return text

    def head(self) -> str:
        result = self._run(["rev-parse", "--verify", "HEAD^{commit}"], "HEAD")
        sha = result.stdout.strip()
        if not _SHA.fullmatch(sha):
            raise GitError("git rev-parse did not give a commit SHA for HEAD")
        return sha


def _real_vcs(project: "Project") -> Vcs:
    return GitCli(project.root, run_command)


def _vcs(project: "Project", vcs: Vcs | None) -> Vcs:
    return _real_vcs(project) if vcs is None else vcs


def _config(project: "Project") -> Git:
    config = project.config(Git)
    config.validate_all()
    return config


def _ci_keys(project: "Project") -> tuple[list[Env[bool]], Env[str | None]]:
    """Declare (idempotently) the CI flags and `GITHUB_REF`, so the `env` task lists them."""
    flags = [
        project.env(flag, default=False, parse=bool_flag, description="Set by CI runners")
        for flag in CI_FLAGS
    ]
    ref = project.env(GITHUB_REF, default=None, description="The ref a CI run was started for")
    return flags, ref


def _branch(project: "Project", vcs: Vcs) -> str:
    flags, ref = _ci_keys(project)
    if any(flag.get() for flag in flags):
        value = ref.get()
        if not value:
            raise GitError(f"{GITHUB_REF} is not set, so the branch of this CI run is unknown")
        if not value.startswith(_HEADS) or len(value) == len(_HEADS):
            raise GitError(f"this CI run is for {value!r}, not a branch ({_HEADS}<name>)")
        return value[len(_HEADS) :]
    branch = vcs.current_branch()
    if branch is None:
        raise GitError("HEAD is detached, so there is no current branch")
    return branch


def current_branch(project: "Project", vcs: Vcs | None = None) -> Lazy[str]:
    """The current branch as a lazy string.

    In CI (`GITHUB_ACTIONS` or `FORGEJO_ACTIONS` true) it comes from `GITHUB_REF`, which must
    be `refs/heads/<name>`; elsewhere it is asked of `vcs`. A detached HEAD is a `GitError`.
    """
    chosen = _vcs(project, vcs)
    return Lazy(lambda: _branch(project, chosen))


def describe(project: "Project", vcs: Vcs | None = None) -> Lazy[str]:
    """`git describe --tags --always` as a lazy string."""
    chosen = _vcs(project, vcs)
    return Lazy(chosen.describe)


def check_release_branch(project: "Project", vcs: Vcs | None = None) -> None:
    """Raise `GitError` unless the current branch is `Git.release_branch`."""
    config = _config(project)
    branch = _branch(project, _vcs(project, vcs))
    if branch != config.release_branch:
        raise GitError(
            f"on branch {branch!r}, but releases are made from {config.release_branch!r}"
        )


def check_clean(project: "Project", vcs: Vcs | None = None) -> None:
    """Raise `GitError` when the working tree has changes or untracked files."""
    lines = _vcs(project, vcs).status()
    if not lines:
        return
    shown = [line[3:] if len(line) > 3 else line for line in lines[:_LISTED_PATHS]]
    more = len(lines) - len(shown)
    listed = ", ".join(shown) + (f" and {more} more" if more else "")
    raise GitError(f"the working tree is not clean: {listed}")


def check_tag_free(project: "Project", tag: str, vcs: Vcs | None = None) -> None:
    """Raise `GitError` when `tag` exists locally or on the remote named in `Git.remote`."""
    _require_name("tag", tag)
    config = _config(project)
    chosen = _vcs(project, vcs)
    if chosen.local_tag_exists(tag):
        raise GitError(f"tag {tag!r} already exists locally")
    if chosen.remote_tag_exists(config.remote, tag):
        raise GitError(f"tag {tag!r} already exists on remote {config.remote!r}")


def register_git_tasks(project: "Project", vcs: Vcs) -> None:
    """Register the `git-check` task on `project`, asking `vcs`."""
    _ci_keys(project)

    @project.task("git-check", description="Check the release branch and a clean working tree")
    def git_check() -> None:
        check_release_branch(project, vcs)
        check_clean(project, vcs)
        print(f"on release branch {_config(project).release_branch}, working tree clean")
