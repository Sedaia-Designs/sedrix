"""The Forgejo plugin: its configuration, its publisher and the `publish-forgejo` task.

Patterns: Builder (`Forgejo` is configured field by field and validated as it is set),
Adapter (`ForgejoPublisher` turns Forgejo's REST API, `/api/v1`, into the `Publisher`
protocol), Strategy (the HTTP opener and `Vcs` are injected) and Factory
(`register_forgejo_tasks` builds the publisher from the configuration when the task runs).
"""

import secrets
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

TOKEN_KEY = "FORGEJO_TOKEN"
SERVER_URL_KEY = "GITHUB_SERVER_URL"
REPOSITORY_KEY = "GITHUB_REPOSITORY"


@dataclass
class Forgejo(Validated):
    """Where releases are published on a Forgejo server.

    Pattern: Builder. `project.apply(forgejo.Forgejo)` applies `release.Release` and registers
    `publish-forgejo`. `token` starts as the secret `FORGEJO_TOKEN`; `server_url` and
    `repository` (`owner/name`) fall back to `GITHUB_SERVER_URL` and `GITHUB_REPOSITORY`,
    which Forgejo Actions sets.
    """

    label = "forgejo.Forgejo"

    token: Secret | None = setting(secret_value, nullable=True)
    server_url: str | None = setting(https_url, nullable=True)
    repository: str | None = setting(repository_name, nullable=True)

    @classmethod
    def apply(cls, project: "Project") -> None:
        """Apply the release plugin, declare the token and register `publish-forgejo`."""
        project.apply(release.Release)
        config = project.config(cls)
        if config.token is None:
            config.token = project.secret(
                TOKEN_KEY, description="Forgejo token with write access to the repository"
            )
        register_forgejo_tasks(
            project, UrllibOpener(), git.GitCli(project.root, run_command)
        )


def _quote(text: str) -> str:
    return quote(text, safe="")


def _tag_path(tag: str) -> str:
    """`tag` for a URL path: percent-quoted, but `/` kept (tags are checked by `git.git_name`)."""
    return quote(tag, safe="/")


def _header_text(text: str) -> str:
    """`text` safe inside a quoted header parameter: quotes and line breaks percent-encoded."""
    return text.replace("%", "%25").replace('"', "%22").replace("\r", "%0D").replace("\n", "%0A")


def multipart_body(field: str, name: str, data: bytes, boundary: str) -> bytes:
    """A `multipart/form-data` body with one file part."""
    head = (
        f"--{boundary}\r\n"
        f'Content-Disposition: form-data; name="{field}"; filename="{_header_text(name)}"\r\n'
        "Content-Type: application/octet-stream\r\n\r\n"
    )
    return head.encode("utf-8") + data + f"\r\n--{boundary}--\r\n".encode("ascii")


def _release_id(data: object) -> int:
    if isinstance(data, dict):
        found = cast(dict[str, object], data).get("id")
        if isinstance(found, int) and not isinstance(found, bool):
            return found
    raise PublishError("Forgejo create release: the response has no release id")


def _html_url(data: object) -> str | None:
    if isinstance(data, dict):
        found = cast(dict[str, object], data).get("html_url")
        if isinstance(found, str):
            return found
    return None


class ForgejoPublisher(ApiClient):
    """A `Publisher` for one Forgejo repository.

    Pattern: Adapter. It has no `__repr__` showing the token; the token is revealed per request.
    """

    def __init__(
        self, opener: HttpOpener, server_url: str, repository: str, token: Secret
    ) -> None:
        super().__init__("Forgejo", opener, token)
        owner, _, name = repository.partition("/")
        self._base = f"{normalize_url(server_url)}/api/v1/repos/{_quote(owner)}/{_quote(name)}"

    @override
    def _headers(self) -> dict[str, str]:
        return dict(base_headers("application/json", f"token {self._token.reveal()}"))

    def _get(self, path: str) -> HttpRequest:
        return HttpRequest("GET", f"{self._base}{path}", self._headers())

    def _json(self, method: str, path: str, payload: object | None) -> HttpRequest:
        return json_request(method, f"{self._base}{path}", self._headers(), payload)

    def tag_exists(self, tag: str) -> bool:
        return self._exists(self._get(f"/tags/{_tag_path(tag)}"), "check tag", tag)

    def release_exists(self, tag: str) -> bool:
        return self._exists(self._get(f"/releases/tags/{_tag_path(tag)}"), "check release", tag)

    def create_tag(self, tag: str, commit: str, message: str) -> None:
        payload = {"tag_name": tag, "target": commit, "message": message}
        self._send(self._json("POST", "/tags", payload), "create tag", tag, (201,))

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
        return ReleaseRef(_release_id(data), _html_url(data))

    def upload(self, release: ReleaseRef, path: Path, name: str) -> None:
        try:
            data = path.read_bytes()
        except OSError as error:
            raise PublishError(f"cannot read {name}: {error.strerror or error}") from None
        boundary = secrets.token_hex(16)
        while boundary.encode("ascii") in data:
            boundary = secrets.token_hex(16)
        request = HttpRequest(
            "POST",
            f"{self._base}/releases/{release.id}/assets?name={_quote(name)}",
            {
                **self._headers(),
                "Content-Type": f"multipart/form-data; boundary={boundary}",
            },
            multipart_body("attachment", name, data, boundary),
        )
        self._send(request, "upload", name, (201,))

    def finish(self, release: ReleaseRef) -> None:
        request = self._json("PATCH", f"/releases/{release.id}", {"draft": False})
        self._send(request, "publish release", str(release.id), (200,))

    def delete_release(self, release: ReleaseRef) -> None:
        request = HttpRequest("DELETE", f"{self._base}/releases/{release.id}", self._headers())
        self._send(request, "delete release", str(release.id), (204, 404))

    def delete_tag(self, tag: str) -> None:
        request = HttpRequest("DELETE", f"{self._base}/tags/{_tag_path(tag)}", self._headers())
        self._send(request, "delete tag", tag, (204, 404))


def register_forgejo_tasks(project: "Project", opener: HttpOpener, vcs: git.Vcs) -> None:
    """Register `publish-forgejo` on `project`, sending requests through `opener`."""
    server = project.env(
        SERVER_URL_KEY,
        default=None,
        description="Base URL of the Forgejo server (set by Forgejo Actions)",
    )
    repository = project.env(
        REPOSITORY_KEY,
        default=None,
        description="owner/name of the repository (set by GitHub and Forgejo Actions)",
    )

    def make() -> Publisher:
        config = project.config(Forgejo)
        config.validate_all()
        if config.token is None:
            raise ConfigurationError(f"{config.label}.token: not set; use project.secret(KEY)")
        url = forge_setting(config.label, "server_url", config.server_url, server, https_url)
        repo = forge_setting(config.label, "repository", config.repository, repository, repository_name)
        return ForgejoPublisher(opener, url, repo, config.token)

    register_publish_task(
        project, "publish-forgejo", Forgejo, make, vcs, forge="Forgejo"
    )
