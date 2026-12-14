"""Forge-agnostic publishing: the `Publisher` protocol, the publish flow and its rollback.

Patterns: Strategy (`Publisher` is the injected way to talk to one forge, so the flow is tested
with a fake and `forgejo`/`github` supply the real ones), Facade (`publish_release` and the
registered task give a whole release one small call), and Adapter (`ApiClient` turns a forge's
HTTP statuses and error bodies into answers and `PublishError`, so nothing past it sees raw
responses). The token is a `Secret`: it is revealed only while a request is built, and only goes
into an `Authorization` header.
"""

import re
import sys
from collections.abc import Callable, Collection, Mapping
from dataclasses import dataclass
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path, PurePosixPath
from typing import TYPE_CHECKING, Protocol
from urllib.parse import urlsplit

from sedaia_build.env import CI_FLAGS, Env, Secret, bool_flag
from sedaia_build.errors import ConfigurationError, PublishError, SedaiaBuildError
from sedaia_build.http_client import HttpOpener, HttpRequest, HttpResponse, error_text
from sedaia_build.plugins import git, release
from sedaia_build.plugins.blender import Extension, Toolchain, package_path
from sedaia_build.tasks import Option

if TYPE_CHECKING:
    from sedaia_build.project import Project

GITHUB_SHA = "GITHUB_SHA"
_SHA = re.compile(r"(?:[0-9a-f]{40}|[0-9a-f]{64})")
_REPOSITORY = re.compile(r"[A-Za-z0-9._-]+/[A-Za-z0-9._-]+")


@dataclass(frozen=True)
class ReleaseRef:
    """What a publisher needs to refer to a release it created.

    `id` is the forge's release id, `url` its web page (for progress lines) and `upload_url`
    where assets go when the forge hands out a separate address (GitHub).
    """

    id: int
    url: str | None = None
    upload_url: str | None = None


class Publisher(Protocol):
    """One forge, as the publish flow needs it.

    Pattern: Strategy. Methods raise `PublishError` for any failure. A delete treats "already
    gone" as success.
    """

    def tag_exists(self, tag: str) -> bool:
        """Whether the forge already has a tag named `tag`."""
        ...

    def release_exists(self, tag: str) -> bool:
        """Whether the forge already has a release for `tag`."""
        ...

    def create_tag(self, tag: str, commit: str, message: str) -> None:
        """Create the annotated tag `tag` on `commit`."""
        ...

    def create_release(self, tag: str, title: str, notes: str, prerelease: bool) -> ReleaseRef:
        """Create a draft release for `tag`."""
        ...

    def upload(self, release: ReleaseRef, path: Path, name: str) -> None:
        """Attach the file at `path` to the release under `name`."""
        ...

    def finish(self, release: ReleaseRef) -> None:
        """Publish the draft release."""
        ...

    def delete_release(self, release: ReleaseRef) -> None:
        """Delete the release."""
        ...

    def delete_tag(self, tag: str) -> None:
        """Delete the tag."""
        ...


class ApiClient:
    """Shared request handling for the forge publishers.

    Pattern: Adapter. Subclasses say which headers a request carries (the token is revealed
    there and nowhere else); this class sends, checks the status and words the errors, with
    the token removed from any text it quotes. It has no `__repr__` of its own that shows the
    token, and holds the token only as a `Secret`.
    """

    def __init__(self, forge: str, opener: HttpOpener, token: Secret) -> None:
        self._forge = forge
        self._opener = opener
        self._token = token

    def _headers(self) -> dict[str, str]:
        raise NotImplementedError

    def _secrets(self) -> list[str]:
        return [self._token.reveal()]

    def _send(self, request: HttpRequest, what: str, subject: str, ok: Collection[int]) -> HttpResponse:
        response = self._opener(request)
        if response.status not in ok:
            raise PublishError(
                f"{self._forge} {what} {subject}: {error_text(response, self._secrets())}"
            )
        return response

    def _exists(self, request: HttpRequest, what: str, subject: str) -> bool:
        return self._send(request, what, subject, (200, 404)).status == 200


def https_url(value: object) -> None:
    """A setting check: an `https` URL with a host, no credentials, query or fragment."""
    if not isinstance(value, str):
        raise ValueError("must be a string")
    if any(char.isspace() or ord(char) < 32 for char in value):
        raise ValueError("must not contain whitespace or control characters")
    if "?" in value or "#" in value:
        raise ValueError("must not have a query or fragment")
    try:
        parts = urlsplit(value)
        host = parts.hostname
        parts.port  # noqa: B018 - raises ValueError for a bad port
    except ValueError:
        raise ValueError("is not a valid URL") from None
    if parts.scheme != "https":
        raise ValueError("must be an https URL")
    if not host:
        raise ValueError("must have a host name")
    if "@" in parts.netloc:
        raise ValueError("must not contain credentials (user:password@)")


def repository_name(value: object) -> None:
    """A setting check: `owner/name`, each part made of letters, digits, `.`, `_` and `-`."""
    if not isinstance(value, str):
        raise ValueError("must be a string")
    if not _REPOSITORY.fullmatch(value) or any(
        set(part) == {"."} for part in value.split("/")
    ):
        raise ValueError("must be 'owner/name' using letters, digits, '.', '_' and '-'")


def secret_value(value: object) -> None:
    """A setting check: a `Secret`, such as `project.secret("KEY")`."""
    if not isinstance(value, Secret):
        raise ValueError("must be a Secret, such as project.secret(KEY)")


def forge_setting(
    label: str,
    field: str,
    value: str | None,
    env: Env[str | None],
    check: Callable[[object], None],
    default: str | None = None,
) -> str:
    """The setting `value`, else the environment key `env`, else `default`; never empty.

    Raises `ConfigurationError` naming the field and the key when nothing is set, or the key
    when its value fails `check` (the value is not quoted: it could hold credentials).
    """
    if value is not None:
        return value
    found = env.get()
    if found:
        try:
            check(found)
        except ValueError as error:
            raise ConfigurationError(f"{env.key}: {error}") from None
        return found
    if default is not None:
        return default
    raise ConfigurationError(
        f"{label}.{field} is not set, and neither is the environment key {env.key}"
    )


def normalize_url(url: str) -> str:
    """`url` without trailing slashes."""
    return url.rstrip("/")


def read_plan(project: "Project") -> release.ReleasePlan:
    """Read `<output_dir>/release-plan.json`, next to where `build` puts the package."""
    extension = project.config(Extension)
    extension.validate()
    toolchain = project.config(Toolchain)
    toolchain.validate()
    folder = package_path(project.root, toolchain, extension).parent
    path = folder / release.PLAN_NAME
    shown = path.relative_to(project.root.resolve()).as_posix()
    try:
        text = path.read_text(encoding="utf-8")
    except FileNotFoundError:
        raise PublishError(f"{shown} does not exist; run release-plan first") from None
    except (OSError, UnicodeDecodeError) as error:
        raise PublishError(f"cannot read {shown}: {getattr(error, 'strerror', None) or error}") from None
    plan = release.load_plan(text)
    try:
        git.git_name(plan.tag)
    except ValueError as error:
        raise PublishError(f"{shown}: the tag {plan.tag!r} is invalid: {error}") from None
    return plan


def check_files(root: Path, plan: release.ReleasePlan) -> list[tuple[Path, str]]:
    """The package then the artifacts as `(path, upload name)`, each checked to be a file inside `root`."""
    real_root = root.resolve()
    files: list[tuple[Path, str]] = []
    for index, item in enumerate((plan.package, *plan.artifacts)):
        relative = PurePosixPath(item.replace("\\", "/"))
        path = real_root / relative
        label = "the package" if index == 0 else "the artifact"
        if not path.resolve().is_relative_to(real_root):
            raise PublishError(f"{label} {item!r} must resolve inside the project")
        if not path.is_file():
            hint = "; run build first" if index == 0 else ""
            raise PublishError(f"{label} {item!r} is not a file{hint}")
        files.append((path, path.name))
    return files


def find_commit(project: "Project", vcs: git.Vcs) -> str:
    """`GITHUB_SHA` in a CI run, else HEAD of the local repository."""
    flags = [
        project.env(flag, default=False, parse=bool_flag, description="Set by CI runners")
        for flag in CI_FLAGS
    ]
    if not any(flag.get() for flag in flags):
        return vcs.head()
    sha = project.env(GITHUB_SHA, default=None, description="The commit a CI run was started for")
    value = sha.get()
    if not value:
        raise PublishError(f"{GITHUB_SHA} is not set, so the commit of this CI run is unknown")
    if not _SHA.fullmatch(value):
        raise PublishError(f"{GITHUB_SHA} is not a full lowercase commit SHA")
    return value


def publish_release(
    publisher: Publisher,
    plan: release.ReleasePlan,
    files: list[tuple[Path, str]],
    commit: str,
    *,
    draft: bool,
    prerelease: bool,
) -> None:
    """Create the tag and the release, upload the files and publish, undoing this run's work on failure.

    The tag and the release must not exist yet; nothing is written otherwise. After a failure
    the release (if this run created it) and then the tag (if this run created it) are
    deleted. Raises `PublishError`; a failed rollback is added to its message.
    """
    if publisher.tag_exists(plan.tag):
        raise PublishError(f"the tag {plan.tag} already exists on the forge")
    if publisher.release_exists(plan.tag):
        raise PublishError(f"a release for {plan.tag} already exists on the forge")

    created_tag = False
    created: ReleaseRef | None = None
    # BaseException on purpose: the rollback must also run for a programming error or Ctrl+C;
    # it only undoes this run's own work and then re-raises the original.
    try:
        publisher.create_tag(plan.tag, commit, plan.title)
        created_tag = True
        print(f"created tag {plan.tag} at {commit[:12]}")
        created = publisher.create_release(plan.tag, plan.title, plan.notes, prerelease)
        for path, name in files:
            publisher.upload(created, path, name)
            print(f"uploaded {name}")
        if not draft:
            publisher.finish(created)
    except BaseException as error:
        problems = _roll_back(publisher, plan.tag, created, created_tag)
        if not isinstance(error, SedaiaBuildError):
            for problem in problems:
                print(f"rollback failed: {problem}", file=sys.stderr)
            raise
        if not created_tag:
            raise
        done = ", ".join(
            [*(["release"] if created is not None else []), "tag"]
        )
        if problems:
            raise PublishError(
                f"{error}; " + "; ".join(f"rollback failed: {problem}" for problem in problems)
            ) from error
        raise PublishError(f"{error} (rolled back: {done})") from error
    shown = created.url or plan.title
    print(f"published {shown}" if not draft else f"saved draft {shown}")


def _roll_back(
    publisher: Publisher, tag: str, created: ReleaseRef | None, created_tag: bool
) -> list[str]:
    problems: list[str] = []
    if created is not None:
        try:
            publisher.delete_release(created)
        except SedaiaBuildError as error:
            problems.append(f"release: {error}")
    if created_tag:
        try:
            publisher.delete_tag(tag)
        except SedaiaBuildError as error:
            problems.append(f"tag: {error}")
    return problems


def register_publish_task(
    project: "Project",
    name: str,
    config_type: type,
    make_publisher: Callable[[], Publisher],
    vcs: git.Vcs,
    *,
    forge: str,
) -> None:
    """Register task `name`, which publishes the release plan to `forge`.

    `make_publisher` runs when the task does (it resolves the configuration and the
    environment); `config_type`'s `Secret` fields are required before anything runs.
    """
    for flag in CI_FLAGS:
        project.env(flag, default=False, parse=bool_flag, description="Set by CI runners")
    project.env(GITHUB_SHA, default=None, description="The commit a CI run was started for")

    @project.task(
        name,
        description=f"Publish the release plan to {forge}",
        options=[
            Option("draft", "leave the release as a draft"),
            Option("prerelease", "mark the release as a pre-release"),
        ],
        secrets_from=[config_type],
    )
    def publish() -> None:
        publisher = make_publisher()
        plan = read_plan(project)
        files = check_files(project.root, plan)
        commit = find_commit(project, vcs)
        publish_release(
            publisher,
            plan,
            files,
            commit,
            draft=project.option("draft"),
            prerelease=plan.prerelease or project.option("prerelease"),
        )


def user_agent() -> str:
    """The `User-Agent` value, `sedaia-build/<version>`."""
    try:
        return f"sedaia-build/{version('sedaia-build')}"
    except PackageNotFoundError:
        return "sedaia-build"


def base_headers(accept: str, authorization: str) -> Mapping[str, str]:
    """The headers every forge request carries."""
    return {"Accept": accept, "Authorization": authorization, "User-Agent": user_agent()}
