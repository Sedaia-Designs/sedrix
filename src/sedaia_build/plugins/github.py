"""The GitHub plugin: its configuration, its publisher and the `publish-github` task.

Patterns: Builder (`GitHub` is configured field by field and validated as it is set),
Adapter (`GitHubPublisher` turns GitHub's REST API into the `Publisher` protocol), Strategy
(the HTTP opener and `Vcs` are injected) and Factory (`register_github_tasks` builds the
publisher from the configuration when the task runs).
"""

from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, cast, override
from urllib.parse import quote

from sedaia_build.config import Validated, setting
from sedaia_build.env import Secret, run_command
from sedaia_build.errors import ConfigurationError, PublishError
from sedaia_build.http_client import (
    HttpOpener,
    HttpRequest,
    UrllibOpener,
    json_request,
    response_json,
)
from sedaia_build.plugins import git, release
from sedaia_build.plugins.publish import (
    ApiClient,
    Publisher,
    ReleaseRef,
    base_headers,
    forge_setting,
    https_url,
    normalize_url,
    register_publish_task,
    repository_name,
    secret_value,
)

if TYPE_CHECKING:
    from sedaia_build.project import Project

TOKEN_KEY = "GITHUB_TOKEN"
API_URL_KEY = "GITHUB_API_URL"
REPOSITORY_KEY = "GITHUB_REPOSITORY"
DEFAULT_API_URL = "https://api.github.com"
API_VERSION = "2022-11-28"


@dataclass
class GitHub(Validated):
    """Where releases are published on GitHub.

    Pattern: Builder. `project.apply(github.GitHub)` applies `release.Release` and registers
    `publish-github`. `token` starts as the secret `GITHUB_TOKEN`; `repository` falls back to
    `GITHUB_REPOSITORY` and `api_url` to `GITHUB_API_URL`, then `https://api.github.com`.
    """

    label = "github.GitHub"

    token: Secret | None = setting(secret_value, nullable=True)
    repository: str | None = setting(repository_name, nullable=True)
    api_url: str | None = setting(https_url, nullable=True)

    @classmethod
    def apply(cls, project: "Project") -> None:
        """Apply the release plugin, declare the token and register `publish-github`."""
        project.apply(release.Release)
        config = project.config(cls)
        if config.token is None:
            config.token = project.secret(
                TOKEN_KEY, description="GitHub token with permission to write releases"
            )
        register_github_tasks(project, UrllibOpener(), git.GitCli(project.root, run_command))


def _quote(text: str) -> str:
    return quote(text, safe="")


def _tag_path(tag: str) -> str:
    """`tag` for a URL path: percent-quoted, but `/` kept (tags are checked by `git.git_name`)."""
    return quote(tag, safe="/")


def _field(data: object, key: str, kind: type) -> object | None:
    if isinstance(data, dict):
        found = cast(dict[str, object], data).get(key)
        if isinstance(found, kind) and not isinstance(found, bool):
            return found
    return None


class GitHubPublisher(ApiClient):
    """A `Publisher` for one GitHub repository.

    Pattern: Adapter. It has no `__repr__` showing the token; the token is revealed per request.
    """

    def __init__(
        self, opener: HttpOpener, api_url: str, repository: str, token: Secret
    ) -> None:
        super().__init__("GitHub", opener, token)
        owner, _, name = repository.partition("/")
        self._base = f"{normalize_url(api_url)}/repos/{_quote(owner)}/{_quote(name)}"

    @override
    def _headers(self) -> dict[str, str]:
        headers = dict(
            base_headers("application/vnd.github+json", f"Bearer {self._token.reveal()}")
        )
        headers["X-GitHub-Api-Version"] = API_VERSION
        return headers

    def _get(self, path: str) -> HttpRequest:
        return HttpRequest("GET", f"{self._base}{path}", self._headers())

    def _json(self, method: str, path: str, payload: object | None) -> HttpRequest:
        return json_request(method, f"{self._base}{path}", self._headers(), payload)

    def tag_exists(self, tag: str) -> bool:
        return self._exists(self._get(f"/git/ref/tags/{_tag_path(tag)}"), "check tag", tag)

    def release_exists(self, tag: str) -> bool:
        return self._exists(self._get(f"/releases/tags/{_tag_path(tag)}"), "check release", tag)

    def create_tag(self, tag: str, commit: str, message: str) -> None:
        payload = {"tag": tag, "message": message, "object": commit, "type": "commit"}
        response = self._send(self._json("POST", "/git/tags", payload), "create tag", tag, (201,))
        sha = _field(response_json(response), "sha", str)
        if not isinstance(sha, str):
            raise PublishError(f"GitHub create tag {tag}: the response has no tag object sha")
        refs = {"ref": f"refs/tags/{tag}", "sha": sha}
        self._send(self._json("POST", "/git/refs", refs), "create tag reference", tag, (201,))

    def create_release(self, tag: str, title: str, notes: str, prerelease: bool) -> ReleaseRef:
        payload = {
            "tag_name": tag,
            "name": title,
            "body": notes,
            "draft": True,
            "prerelease": prerelease,
        }
        response = self._send(self._json("POST", "/releases", payload), "create release", tag, (201,))
        data = response_json(response)
        found = _field(data, "id", int)
        template = _field(data, "upload_url", str)
        if not isinstance(found, int) or not isinstance(template, str):
            raise PublishError(f"GitHub create release {tag}: the response has no id or upload_url")
        upload_url = template.partition("{")[0]
        try:
            https_url(upload_url)
        except ValueError as error:
            raise PublishError(f"GitHub create release {tag}: the upload URL {error}") from None
        html_url = _field(data, "html_url", str)
        return ReleaseRef(found, html_url if isinstance(html_url, str) else None, upload_url)

    def upload(self, release: ReleaseRef, path: Path, name: str) -> None:
        if release.upload_url is None:
            raise PublishError(f"GitHub upload {name}: the release has no upload URL")
        try:
            data = path.read_bytes()
        except OSError as error:
            raise PublishError(f"cannot read {name}: {error.strerror or error}") from None
        request = HttpRequest(
            "POST",
            f"{release.upload_url}?name={_quote(name)}",
            {**self._headers(), "Content-Type": "application/octet-stream"},
            data,
        )
        self._send(request, "upload", name, (201,))

    def finish(self, release: ReleaseRef) -> None:
        request = self._json("PATCH", f"/releases/{release.id}", {"draft": False})
        self._send(request, "publish release", str(release.id), (200,))

    def delete_release(self, release: ReleaseRef) -> None:
        request = HttpRequest("DELETE", f"{self._base}/releases/{release.id}", self._headers())
        self._send(request, "delete release", str(release.id), (204, 404))

    def delete_tag(self, tag: str) -> None:
        request = HttpRequest(
            "DELETE", f"{self._base}/git/refs/tags/{_tag_path(tag)}", self._headers()
        )
        self._send(request, "delete tag", tag, (204, 404))


def register_github_tasks(project: "Project", opener: HttpOpener, vcs: git.Vcs) -> None:
    """Register `publish-github` on `project`, sending requests through `opener`."""
    api = project.env(
        API_URL_KEY,
        default=None,
        description="Base URL of the GitHub API (set by GitHub Actions)",
    )
    repository = project.env(
        REPOSITORY_KEY,
        default=None,
        description="owner/name of the repository (set by GitHub and Forgejo Actions)",
    )

    def make() -> Publisher:
        config = project.config(GitHub)
        config.validate_all()
        if config.token is None:
            raise ConfigurationError(f"{config.label}.token: not set; use project.secret(KEY)")
        url = forge_setting(config.label, "api_url", config.api_url, api, https_url, DEFAULT_API_URL)
        repo = forge_setting(config.label, "repository", config.repository, repository, repository_name)
        return GitHubPublisher(opener, url, repo, config.token)

    register_publish_task(project, "publish-github", GitHub, make, vcs, forge="GitHub")
