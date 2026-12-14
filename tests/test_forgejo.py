"""Tests for the Forgejo plugin: configuration, API requests and the `publish-forgejo` task."""

import io
import json
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

from sedaia_build import Project
from sedaia_build.errors import ConfigurationError, PublishError, SedaiaBuildError, TaskFailedError
from sedaia_build.http_client import HttpRequest, HttpResponse
from sedaia_build.plugins.forgejo import Forgejo, ForgejoPublisher, register_forgejo_tasks
from sedaia_build.plugins.publish import ReleaseRef
from sedaia_build.tasks import RunFinished, TaskEvent, TaskFailed
from tests.forge_support import SENTINEL, SHA, TAG, FakeOpener, FakeVcs, ProjectCase, reply

SERVER = "https://forge.example"
BASE = f"{SERVER}/api/v1/repos/acme/rig"
ENV = {
    "FORGEJO_TOKEN": SENTINEL,
    "GITHUB_SERVER_URL": SERVER,
    "GITHUB_REPOSITORY": "acme/rig",
}
PACKAGE_NAME = "sample_extension-1.2.3.zip"


def happy(opener: FakeOpener) -> None:
    opener.route("GET", f"{BASE}/tags/{TAG}", reply(404, {"message": "not found"}))
    opener.route("GET", f"{BASE}/releases/tags/{TAG}", reply(404, {"message": "not found"}))
    opener.route("POST", f"{BASE}/tags", reply(201, {}))
    opener.route("POST", f"{BASE}/releases", reply(201, {"id": 7, "html_url": f"{SERVER}/acme/rig/releases/tag/{TAG}"}))
    opener.route("POST", f"{BASE}/releases/7/assets?name={PACKAGE_NAME}", reply(201, {}))
    opener.route("POST", f"{BASE}/releases/7/assets?name=rig.blend", reply(201, {}))
    opener.route("PATCH", f"{BASE}/releases/7", reply(200, {}))
    opener.route("DELETE", f"{BASE}/releases/7", reply(204))
    opener.route("DELETE", f"{BASE}/tags/{TAG}", reply(204))


class ForgejoCase(ProjectCase):
    def setup_task(
        self, environ: dict[str, str] | None = None, **kwargs: object
    ) -> tuple[Project, FakeOpener]:
        project = self.make_project(environ=ENV if environ is None else environ, **kwargs)  # pyright: ignore[reportArgumentType]
        config = project.config(Forgejo)
        config.token = project.secret("FORGEJO_TOKEN", description="token")
        opener = FakeOpener()
        happy(opener)
        register_forgejo_tasks(project, opener, FakeVcs(SHA))
        return project, opener

    def go(self, project: Project, *flags: str) -> str:
        out = io.StringIO()
        with redirect_stdout(out), redirect_stderr(io.StringIO()):
            project.run("publish-forgejo", options={"publish-forgejo": list(flags)} if flags else None)
        return out.getvalue()

    def fails(self, project: Project) -> SedaiaBuildError:
        with self.assertRaises(TaskFailedError) as caught:
            self.go(project)
        return caught.exception.cause


class ConfigTests(ProjectCase):
    def rejects(self, field: str, value: object) -> None:
        with self.assertRaisesRegex(ConfigurationError, f"forgejo.Forgejo.{field}"):
            setattr(Forgejo(), field, value)

    def test_defaults(self) -> None:
        config = Forgejo()
        self.assertEqual((config.token, config.server_url, config.repository), (None, None, None))

    def test_accepts(self) -> None:
        config = Forgejo()
        config.server_url = "https://forge.example/"
        config.repository = "acme/rig.v2"

    def test_rejects(self) -> None:
        for bad in ("http://forge.example", "https://u:p@forge.example", "https://x/?q=1", "x", 3):
            self.rejects("server_url", bad)
        for bad in ("acme", "a/b/c", "a/..", "a b/c", 3):
            self.rejects("repository", bad)
        for bad in ("string", 3):
            self.rejects("token", bad)

    def test_token_accepts_only_a_secret(self) -> None:
        project = self.make_project()
        config = Forgejo()
        config.token = project.secret("K", description="d")
        self.assertEqual(config.token.key, "K")

    def test_apply_registers_task_and_default_token(self) -> None:
        project = self.make_project()
        project.apply(Forgejo)
        self.assertIn("publish-forgejo", [task.name for task in project.tasks])
        token = project.config(Forgejo).token
        assert token is not None
        self.assertEqual(token.key, "FORGEJO_TOKEN")
        self.assertIn("release-plan", [task.name for task in project.tasks])

    def test_apply_keeps_a_token_already_set(self) -> None:
        project = self.make_project()
        mine = project.secret("MY_TOKEN", description="mine")
        project.config(Forgejo).token = mine
        project.apply(Forgejo)
        self.assertIs(project.config(Forgejo).token, mine)

    def test_env_keys_are_listed(self) -> None:
        project = self.make_project(environ=ENV)
        project.apply(Forgejo)
        out = io.StringIO()
        with redirect_stdout(out):
            project.run("env")
        for key in ("GITHUB_SERVER_URL", "GITHUB_REPOSITORY", "GITHUB_SHA", "FORGEJO_TOKEN"):
            self.assertIn(key, out.getvalue())
        self.assertNotIn(SENTINEL, out.getvalue())


class SettingsTests(ForgejoCase):
    def test_env_fallback_and_trailing_slash(self) -> None:
        project, opener = self.setup_task(
            environ={**ENV, "GITHUB_SERVER_URL": SERVER + "//"}
        )
        self.go(project)
        self.assertTrue(all(call.split(" ")[1].startswith(BASE) for call in opener.calls()))

    def test_config_wins_over_env(self) -> None:
        project, opener = self.setup_task()
        config = project.config(Forgejo)
        config.server_url = "https://other.example"
        config.repository = "me/mine"
        opener.requests.clear()
        with self.assertRaises(AssertionError):
            self.go(project)
        self.assertEqual(
            opener.calls(), [f"GET https://other.example/api/v1/repos/me/mine/tags/{TAG}"]
        )

    def test_missing_repository_names_field_and_key(self) -> None:
        env = {key: value for key, value in ENV.items() if key != "GITHUB_REPOSITORY"}
        project, opener = self.setup_task(environ=env)
        error = self.fails(project)
        self.assertIsInstance(error, ConfigurationError)
        self.assertIn("forgejo.Forgejo.repository", str(error))
        self.assertIn("GITHUB_REPOSITORY", str(error))
        self.assertEqual(opener.requests, [])

    def test_missing_server_url_names_field_and_key(self) -> None:
        env = {key: value for key, value in ENV.items() if key != "GITHUB_SERVER_URL"}
        project, opener = self.setup_task(environ=env)
        error = self.fails(project)
        self.assertIn("forgejo.Forgejo.server_url", str(error))
        self.assertIn("GITHUB_SERVER_URL", str(error))
        self.assertEqual(opener.requests, [])

    def test_bad_env_values_are_named_but_not_echoed(self) -> None:
        for key, value in (
            ("GITHUB_SERVER_URL", "https://user:hunter2@forge.example"),
            ("GITHUB_REPOSITORY", "not a repo"),
        ):
            with self.subTest(key=key):
                project, opener = self.setup_task(environ={**ENV, key: value})
                error = str(self.fails(project))
                self.assertIn(key, error)
                self.assertNotIn("hunter2", error)
                self.assertEqual(opener.requests, [])

    def test_token_unset_in_config(self) -> None:
        project, opener = self.setup_task()
        project.config(Forgejo).token = None
        self.assertIn("forgejo.Forgejo.token", str(self.fails(project)))
        self.assertEqual(opener.requests, [])


class RequestTests(ForgejoCase):
    def test_happy_run_requests(self) -> None:
        project, opener = self.setup_task()
        out = self.go(project)
        self.assertEqual(
            opener.calls(),
            [
                f"GET {BASE}/tags/{TAG}",
                f"GET {BASE}/releases/tags/{TAG}",
                f"POST {BASE}/tags",
                f"POST {BASE}/releases",
                f"POST {BASE}/releases/7/assets?name={PACKAGE_NAME}",
                f"POST {BASE}/releases/7/assets?name=rig.blend",
                f"PATCH {BASE}/releases/7",
            ],
        )
        self.assertIn(f"published {SERVER}/acme/rig/releases/tag/{TAG}", out)
        first = opener.requests[0]
        self.assertEqual(
            dict(first.headers),
            {
                "Accept": "application/json",
                "Authorization": f"token {SENTINEL}",
                "User-Agent": first.headers["User-Agent"],
            },
        )
        self.assertRegex(first.headers["User-Agent"], r"^sedaia-build")
        self.assertIsNone(first.body)
        self.assertEqual(
            json.loads(opener.requests[2].body or b""),
            {"tag_name": TAG, "target": SHA, "message": "Sample Extension 1.2.3"},
        )
        self.assertEqual(opener.requests[2].headers["Content-Type"], "application/json")
        self.assertEqual(
            json.loads(opener.requests[3].body or b""),
            {
                "tag_name": TAG,
                "name": "Sample Extension 1.2.3",
                "body": "### Added\n\n- New thing.\n",
                "draft": True,
                "prerelease": False,
            },
        )
        self.assertEqual(json.loads(opener.requests[6].body or b""), {"draft": False})

    def test_multipart_upload(self) -> None:
        project, opener = self.setup_task()
        self.go(project)
        request = opener.requests[4]
        kind, _, boundary = request.headers["Content-Type"].partition("; boundary=")
        self.assertEqual(kind, "multipart/form-data")
        self.assertGreaterEqual(len(boundary), 16)
        expected = (
            f"--{boundary}\r\n"
            f'Content-Disposition: form-data; name="attachment"; filename="{PACKAGE_NAME}"\r\n'
            "Content-Type: application/octet-stream\r\n\r\n"
            f"PACKAGE-BYTES\r\n--{boundary}--\r\n"
        ).encode()
        self.assertEqual(request.body, expected)

    def test_draft_and_prerelease_flags(self) -> None:
        project, opener = self.setup_task()
        self.go(project, "draft", "prerelease")
        self.assertNotIn(f"PATCH {BASE}/releases/7", opener.calls())
        self.assertTrue(json.loads(opener.requests[3].body or b"")["prerelease"])

    def test_special_characters_are_quoted(self) -> None:
        opener = FakeOpener()
        publisher = ForgejoPublisher(opener, SERVER, "acme/rig", self.secret())
        tag = "v1/α b?#%"
        quoted = "v1/%CE%B1%20b%3F%23%25"  # "/" stays a path separator in tags
        opener.route("GET", f"{BASE}/tags/{quoted}", reply(404))
        opener.route("GET", f"{BASE}/releases/tags/{quoted}", reply(200, {}))
        opener.route("DELETE", f"{BASE}/tags/{quoted}", reply(404))
        self.assertFalse(publisher.tag_exists(tag))
        self.assertTrue(publisher.release_exists(tag))
        publisher.delete_tag(tag)
        path = self.write("odd.bin", "bytes")
        name = 'a "b"&c d\r\n.blend'
        url = f"{BASE}/releases/9/assets?name=a%20%22b%22%26c%20d%0D%0A.blend"
        opener.route("POST", url, reply(201, {}))
        publisher.upload(ReleaseRef(9), path, name)
        body = opener.requests[-1].body or b""
        self.assertIn(b'filename="a %22b%22&c d%0D%0A.blend"', body)
        self.assertIn(b"\r\n\r\nbytes\r\n--", body)

    def secret(self):  # noqa: ANN202
        project = self.make_project(environ={"K": SENTINEL})
        return project.secret("K", description="d")


class FailureTests(ForgejoCase):
    def test_unexpected_status_on_precheck(self) -> None:
        project, opener = self.setup_task()
        opener.route("GET", f"{BASE}/tags/{TAG}", reply(500, {"message": "down"}))
        error = self.fails(project)
        self.assertEqual(str(error), f"Forgejo check tag {TAG}: HTTP 500: down")
        self.assertEqual(len(opener.requests), 1)

    def test_existing_tag(self) -> None:
        project, opener = self.setup_task()
        opener.route("GET", f"{BASE}/tags/{TAG}", reply(200, {}))
        self.assertIn(f"tag {TAG} already exists", str(self.fails(project)))
        self.assertEqual([r.method for r in opener.requests], ["GET"])

    def test_create_release_failure_deletes_tag_only(self) -> None:
        project, opener = self.setup_task()
        opener.route("POST", f"{BASE}/releases", reply(422, {"message": "nope"}))
        error = self.fails(project)
        self.assertEqual(
            str(error), f"Forgejo create release {TAG}: HTTP 422: nope (rolled back: tag)"
        )
        self.assertEqual(opener.calls()[-1], f"DELETE {BASE}/tags/{TAG}")
        self.assertNotIn(f"DELETE {BASE}/releases/7", opener.calls())

    def test_upload_failure_deletes_release_then_tag(self) -> None:
        project, opener = self.setup_task()
        opener.route("POST", f"{BASE}/releases/7/assets?name=rig.blend", reply(500, raw=b"oops"))
        error = self.fails(project)
        self.assertEqual(
            str(error), "Forgejo upload rig.blend: HTTP 500: oops (rolled back: release, tag)"
        )
        self.assertEqual(
            opener.calls()[-2:], [f"DELETE {BASE}/releases/7", f"DELETE {BASE}/tags/{TAG}"]
        )

    def test_create_tag_failure_deletes_nothing(self) -> None:
        project, opener = self.setup_task()
        opener.route("POST", f"{BASE}/tags", reply(409, {"message": "exists"}))
        self.fails(project)
        self.assertEqual([r.method for r in opener.requests], ["GET", "GET", "POST"])

    def test_rollback_404_counts_as_gone(self) -> None:
        project, opener = self.setup_task()
        opener.route("PATCH", f"{BASE}/releases/7", reply(500, {"message": "x"}))
        opener.route("DELETE", f"{BASE}/releases/7", reply(404))
        opener.route("DELETE", f"{BASE}/tags/{TAG}", reply(404))
        self.assertIn("(rolled back: release, tag)", str(self.fails(project)))

    def test_rollback_failure_is_added(self) -> None:
        project, opener = self.setup_task()
        opener.route("PATCH", f"{BASE}/releases/7", reply(500, {"message": "x"}))
        opener.route("DELETE", f"{BASE}/releases/7", reply(403, {"message": "forbidden"}))
        text = str(self.fails(project))
        self.assertTrue(text.startswith("Forgejo publish release 7: HTTP 500: x; "))
        self.assertIn("rollback failed: release: Forgejo delete release 7: HTTP 403: forbidden", text)
        self.assertEqual(opener.calls()[-1], f"DELETE {BASE}/tags/{TAG}")

    def test_release_response_without_id(self) -> None:
        project, opener = self.setup_task()
        opener.route("POST", f"{BASE}/releases", reply(201, {"id": "7"}))
        self.assertIn("no release id", str(self.fails(project)))

    def test_missing_plan_makes_no_request(self) -> None:
        project, opener = self.setup_task(write_plan=False)
        self.assertIn("run release-plan", str(self.fails(project)))
        self.assertEqual(opener.requests, [])


class SentinelTests(ForgejoCase):
    def run_collecting(
        self, project: Project, opener: FakeOpener
    ) -> tuple[list[str], list[TaskEvent]]:
        """Run the task; return every text a leak could be in, and the events."""
        events: list[TaskEvent] = []
        project.subscribe(events.append)
        out, err = io.StringIO(), io.StringIO()
        texts: list[str] = []
        try:
            with redirect_stdout(out), redirect_stderr(err):
                project.run("publish-forgejo")
        except TaskFailedError as error:
            texts += [str(error), str(error.cause), repr(error), repr(error.cause)]
        texts += [out.getvalue(), err.getvalue()]
        texts += [request.url for request in opener.requests]
        texts += [repr(request) for request in opener.requests]
        texts += [repr(event) for event in events]
        texts.append((self.root / "dist/release-plan.json").read_text(encoding="utf-8"))
        texts += [repr(project.config(Forgejo)), repr(project.config(Forgejo).token)]
        return texts, events

    def assert_clean(self, texts: list[str]) -> None:
        for text in texts:
            self.assertNotIn(SENTINEL, text)

    def assert_sent_in_header_only(self, opener: FakeOpener) -> None:
        self.assertTrue(opener.requests)
        for request in opener.requests:
            self.assertEqual(request.headers["Authorization"], f"token {SENTINEL}")
            self.assertNotIn(SENTINEL, request.url)
            self.assertNotIn(SENTINEL, (request.body or b"").decode("utf-8", errors="replace"))
            others = {k: v for k, v in request.headers.items() if k != "Authorization"}
            self.assertNotIn(SENTINEL, repr(others))

    def test_happy_run(self) -> None:
        project, opener = self.setup_task()
        texts, _ = self.run_collecting(project, opener)
        self.assert_clean(texts)
        self.assert_sent_in_header_only(opener)

    def test_publisher_and_config_repr(self) -> None:
        project, _ = self.setup_task()
        publisher = ForgejoPublisher(
            FakeOpener(), SERVER, "acme/rig", project.config(Forgejo).token  # pyright: ignore[reportArgumentType]
        )
        self.assert_clean([repr(publisher), str(publisher), repr(vars(publisher))])

    def test_failures_that_echo_the_authorization_header(self) -> None:
        def json_echo(request: HttpRequest) -> HttpResponse:
            return reply(500, {"message": f"bad credentials: {request.headers['Authorization']}"})

        def raw_echo(request: HttpRequest) -> HttpResponse:
            return reply(502, raw=f"<html>{request.headers['Authorization']}</html>".encode())

        def long_echo(request: HttpRequest) -> HttpResponse:
            pad = "x" * 190
            return reply(500, raw=(pad + request.headers["Authorization"]).encode())

        steps = [
            ("GET", f"{BASE}/tags/{TAG}"),
            ("POST", f"{BASE}/tags"),
            ("POST", f"{BASE}/releases"),
            ("POST", f"{BASE}/releases/7/assets?name=rig.blend"),
            ("PATCH", f"{BASE}/releases/7"),
        ]
        for echo in (json_echo, raw_echo, long_echo):
            for method, url in steps:
                with self.subTest(echo=echo.__name__, step=f"{method} {url}"):
                    project, opener = self.setup_task()
                    opener.route(method, url, echo)
                    # Rollback calls echo too, so their text is covered as well.
                    opener.route("DELETE", f"{BASE}/releases/7", echo)
                    opener.route("DELETE", f"{BASE}/tags/{TAG}", echo)
                    texts, events = self.run_collecting(project, opener)
                    self.assert_clean(texts)
                    self.assertTrue(any(isinstance(e, TaskFailed) for e in events))
                    self.assertEqual(events[-1], RunFinished(False))
                    self.assert_sent_in_header_only(opener)

    def test_echo_does_appear_unredacted_without_the_adapter(self) -> None:
        # Guards the test itself: the fake server really sends the token back.
        def echo(request: HttpRequest) -> HttpResponse:
            return reply(500, {"message": request.headers["Authorization"]})

        self.assertIn(SENTINEL, echo(HttpRequest("GET", BASE, {"Authorization": f"token {SENTINEL}"})).body.decode())
