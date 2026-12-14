"""HTTP requests for forge publishers: plain values, an opener protocol and a urllib adapter.

Patterns: Strategy (`HttpOpener` is the injected way to send a request, so tests swap in a
fake) and Adapter (`UrllibOpener` turns `urllib` responses, HTTP errors and transport failures
into `HttpResponse` and `PublishError`, so nothing past it sees urllib). The module is named
`http_client` so it does not shadow the standard library's `http`.

A secret's value never appears here: callers put it in an `Authorization` header,
`HttpRequest.__repr__` masks that header, and `error_text` removes the values it is given.
"""

import http.client
import json
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from typing import Protocol, override

from sedaia_build.env import json_default, refuse_secrets
from sedaia_build.errors import PublishError

_MASK = "***"
_BODY_CHARS = 200


@dataclass(frozen=True)
class HttpRequest:
    """A request to send; `__repr__` masks the `Authorization` header."""

    method: str
    url: str
    headers: Mapping[str, str]
    body: bytes | None = None

    @override
    def __repr__(self) -> str:
        shown = {
            name: _MASK if name.lower() == "authorization" else value
            for name, value in self.headers.items()
        }
        size = 0 if self.body is None else len(self.body)
        return f"HttpRequest({self.method} {_without_query(self.url)} headers={shown} body={size} bytes)"


@dataclass(frozen=True)
class HttpResponse:
    """A response: the status, headers and body, for any HTTP status."""

    status: int
    headers: Mapping[str, str]
    body: bytes


class HttpOpener(Protocol):
    """Sends a request and returns the response.

    Pattern: Strategy. It returns a response for any HTTP status (4xx and 5xx too) and raises
    `PublishError` only for transport failures.
    """

    def __call__(self, request: HttpRequest) -> HttpResponse:
        """Send `request`."""
        ...


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    """Does not follow redirects, so a 3xx comes back as a response."""

    @override
    def redirect_request(  # pyright: ignore[reportIncompatibleMethodOverride]
        self,
        req: urllib.request.Request,
        fp: object,
        code: int,
        msg: str,
        headers: object,
        newurl: str,
    ) -> None:
        return None


def _without_query(url: str) -> str:
    return url.partition("?")[0].partition("#")[0]


class UrllibOpener:
    """The real `HttpOpener`: `urllib.request` over https, with a timeout and no redirects.

    Pattern: Adapter (`HTTPError` becomes a response; `URLError`, `OSError` and timeouts become
    `PublishError` naming the method and the URL without its query string).
    """

    def __init__(self, timeout: float = 60.0) -> None:
        self._timeout = timeout
        self._opener = urllib.request.build_opener(_NoRedirect)

    def __call__(self, request: HttpRequest) -> HttpResponse:
        where = f"{request.method} {_without_query(request.url)}"
        if urllib.parse.urlsplit(request.url).scheme != "https":
            raise PublishError(f"{where}: only https URLs are allowed")
        prepared = urllib.request.Request(  # noqa: S310
            request.url,
            data=request.body,
            headers=dict(request.headers),
            method=request.method,
        )
        try:
            with self._opener.open(prepared, timeout=self._timeout) as response:
                return HttpResponse(response.status, dict(response.headers), response.read())
        except urllib.error.HTTPError as error:
            try:
                body = error.read()
            except OSError as read_error:
                raise PublishError(f"{where}: {read_error.strerror or read_error}") from None
            return HttpResponse(error.code, dict(error.headers), body)
        except urllib.error.URLError as error:
            raise PublishError(f"{where}: {error.reason}") from None
        except (OSError, http.client.HTTPException) as error:
            raise PublishError(f"{where}: {getattr(error, 'strerror', None) or error}") from None


def json_request(
    method: str, url: str, headers: Mapping[str, str], payload: object | None
) -> HttpRequest:
    """A request with `payload` as a UTF-8 JSON body (none if `payload` is `None`).

    Raises `SecretLeakError` if a `Secret` is anywhere in `payload`.
    """
    merged = dict(headers)
    body: bytes | None = None
    if payload is not None:
        refuse_secrets(payload, f"{method} {_without_query(url)}")
        body = json.dumps(payload, default=json_default).encode("utf-8")
        merged["Content-Type"] = "application/json"
    return HttpRequest(method, url, merged, body)


def response_json(response: HttpResponse) -> object:
    """The response body parsed as JSON; anything else raises `PublishError`."""
    try:
        return json.loads(response.body.decode("utf-8"))
    except (UnicodeDecodeError, ValueError):
        raise PublishError(f"HTTP {response.status}: the response body is not JSON") from None


def error_text(response: HttpResponse, secret_values: Iterable[str]) -> str:
    """A one-line description of a failed response, with every secret value replaced by `***`.

    The status plus the JSON `message` field if there is one, else the body, cut to 200
    characters after the secrets are removed, so a cut never leaves half of one.
    """
    text = response.body.decode("utf-8", errors="replace")
    detail: str | None = None
    try:
        parsed = json.loads(text)
    except ValueError:
        parsed = None
    if isinstance(parsed, dict):
        message = parsed.get("message")  # pyright: ignore[reportUnknownVariableType, reportUnknownMemberType]
        if isinstance(message, str):
            detail = message
    if detail is None:
        detail = text
    for value in sorted(secret_values, key=len, reverse=True):
        if value:
            detail = detail.replace(value, _MASK)
    detail = " ".join(detail.split())[:_BODY_CHARS]
    return f"HTTP {response.status}: {detail}" if detail else f"HTTP {response.status}"
