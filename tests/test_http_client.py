"""Tests for the HTTP helpers and the urllib adapter; urllib is mocked, nothing touches the network."""

import io
import json
import unittest
import urllib.error
import urllib.request
from email.message import Message
from unittest import mock

from sedaia_build.env import Environment, Secret
from sedaia_build.errors import PublishError, SecretLeakError
from sedaia_build.http_client import (
    HttpRequest,
    HttpResponse,
    UrllibOpener,
    error_text,
    json_request,
    response_json,
)
from pathlib import Path

SENTINEL = "SENTINEL-SECRET-1234"
URL = "https://forge.example/api/v1/repos?access=1"


def headers(**values: str) -> Message:
    message = Message()
    for name, value in values.items():
        message[name] = value
    return message


class FakeResponse(io.BytesIO):
    status = 200

    def __init__(self, body: bytes, status: int = 200) -> None:
        super().__init__(body)
        self.status = status
        self.headers = headers(**{"X-One": "1"})


class OpenerTests(unittest.TestCase):
    def opener_with(self, outcome: object) -> tuple[UrllibOpener, mock.Mock]:
        opener = UrllibOpener(timeout=7)
        fake = mock.Mock()
        if isinstance(outcome, BaseException):
            fake.open.side_effect = outcome
        else:
            fake.open.return_value = outcome
        opener._opener = fake  # pyright: ignore[reportPrivateUsage]
        return opener, fake

    def test_success_response_and_request_shape(self) -> None:
        fake_response = FakeResponse(b"{}", 201)
        opener, fake = self.opener_with(fake_response)
        response = opener(HttpRequest("POST", URL, {"Authorization": "token x"}, b"{}"))
        self.assertEqual((response.status, response.body), (201, b"{}"))
        self.assertEqual(response.headers["X-One"], "1")
        request = fake.open.call_args.args[0]
        self.assertEqual(request.get_method(), "POST")
        self.assertEqual(request.full_url, URL)
        self.assertEqual(request.data, b"{}")
        self.assertEqual(request.get_header("Authorization"), "token x")
        self.assertEqual(fake.open.call_args.kwargs["timeout"], 7)

    def test_http_error_becomes_a_response(self) -> None:
        error = urllib.error.HTTPError(
            URL, 422, "Unprocessable", headers(**{"X-Two": "2"}), io.BytesIO(b'{"message":"no"}')
        )
        opener, _ = self.opener_with(error)
        response = opener(HttpRequest("GET", URL, {}))
        self.assertEqual((response.status, response.body), (422, b'{"message":"no"}'))
        self.assertEqual(response.headers["X-Two"], "2")

    def test_url_error_becomes_publish_error_without_query(self) -> None:
        opener, _ = self.opener_with(urllib.error.URLError("name not known"))
        with self.assertRaises(PublishError) as caught:
            opener(HttpRequest("GET", URL, {}))
        self.assertEqual(str(caught.exception), "GET https://forge.example/api/v1/repos: name not known")

    def test_timeout_becomes_publish_error(self) -> None:
        opener, _ = self.opener_with(TimeoutError("timed out"))
        with self.assertRaisesRegex(PublishError, "GET https://forge.example/api/v1/repos: timed out"):
            opener(HttpRequest("GET", URL, {}))

    def test_non_https_is_refused_before_sending(self) -> None:
        for url in ("http://forge.example/x?token=1", "ftp://forge.example/x", "file:///etc/passwd"):
            with self.subTest(url=url):
                opener, fake = self.opener_with(FakeResponse(b""))
                with self.assertRaises(PublishError) as caught:
                    opener(HttpRequest("GET", url, {}))
                self.assertNotIn("token=1", str(caught.exception))
                fake.open.assert_not_called()

    def test_redirects_are_not_followed(self) -> None:
        opener = UrllibOpener()
        handlers = [
            h
            for h in opener._opener.handlers  # pyright: ignore[reportPrivateUsage, reportAttributeAccessIssue, reportUnknownVariableType, reportUnknownMemberType]
            if isinstance(h, urllib.request.HTTPRedirectHandler)
        ]
        self.assertEqual(len(handlers), 1)
        request = urllib.request.Request(URL)
        redirected = handlers[0].redirect_request(
            request,
            io.BytesIO(),
            302,
            "Found",
            headers(Location="https://evil.example/"),  # pyright: ignore[reportArgumentType]
            "https://evil.example/",
        )
        self.assertIsNone(redirected)


class RequestTests(unittest.TestCase):
    def test_repr_masks_authorization(self) -> None:
        request = HttpRequest(
            "GET", URL, {"Authorization": f"token {SENTINEL}", "authorization ": "x", "Accept": "a"}
        )
        text = repr(request)
        self.assertNotIn(SENTINEL, text)
        self.assertNotIn("access=1", text)
        self.assertIn("***", text)
        self.assertIn("Accept", text)

    def test_json_request_encodes_body(self) -> None:
        request = json_request("POST", URL, {"Accept": "x"}, {"name": "é", "n": [1]})
        self.assertEqual(request.body, json.dumps({"name": "é", "n": [1]}).encode("utf-8"))
        self.assertEqual(request.headers["Content-Type"], "application/json")
        self.assertEqual(request.headers["Accept"], "x")

    def test_json_request_without_payload_has_no_body(self) -> None:
        request = json_request("GET", URL, {}, None)
        self.assertIsNone(request.body)
        self.assertNotIn("Content-Type", request.headers)

    def test_json_request_refuses_a_secret(self) -> None:
        secret = Environment(Path("/nowhere"), environ={}).secret("TOKEN", description="")
        with self.assertRaises(SecretLeakError) as caught:
            json_request("POST", URL, {}, {"outer": {"token": secret}})
        self.assertIn("TOKEN", str(caught.exception))
        self.assertIsInstance(secret, Secret)


class ResponseTests(unittest.TestCase):
    def test_response_json(self) -> None:
        self.assertEqual(response_json(HttpResponse(200, {}, b'{"a": 1}')), {"a": 1})

    def test_bad_json_is_publish_error(self) -> None:
        for body in (b"not json", b"\xff\xfe"):
            with self.subTest(body=body):
                with self.assertRaises(PublishError):
                    response_json(HttpResponse(200, {}, body))

    def test_error_text_uses_json_message(self) -> None:
        body = json.dumps({"message": f"bad token {SENTINEL}", "other": 1}).encode()
        text = error_text(HttpResponse(401, {}, body), [SENTINEL])
        self.assertEqual(text, "HTTP 401: bad token ***")
        self.assertNotIn(SENTINEL, text)

    def test_error_text_uses_raw_body_and_truncates(self) -> None:
        body = f"oops {SENTINEL}\nline two".encode() + b"x" * 500
        text = error_text(HttpResponse(500, {}, body), [SENTINEL])
        self.assertNotIn(SENTINEL, text)
        self.assertNotIn("\n", text)
        self.assertTrue(text.startswith("HTTP 500: oops *** line two"))
        self.assertLessEqual(len(text), len("HTTP 500: ") + 200)

    def test_error_text_does_not_leave_half_a_secret_at_the_cut(self) -> None:
        body = b"a" * 195 + SENTINEL.encode()
        text = error_text(HttpResponse(400, {}, body), [SENTINEL])
        self.assertNotIn(SENTINEL[:5], text)

    def test_error_text_invalid_utf8_and_empty_body(self) -> None:
        self.assertIn("HTTP 502", error_text(HttpResponse(502, {}, b"\xff bad"), []))
        self.assertEqual(error_text(HttpResponse(404, {}, b""), []), "HTTP 404")

    def test_error_text_non_string_message_falls_back_to_body(self) -> None:
        text = error_text(HttpResponse(400, {}, b'{"message": 5}'), [])
        self.assertEqual(text, 'HTTP 400: {"message": 5}')


if __name__ == "__main__":
    unittest.main()
