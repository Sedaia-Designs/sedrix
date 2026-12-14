"""Tests for the GitHub plugin: configuration, API requests and the `publish-github` task."""

import io
import json
from contextlib import redirect_stderr, redirect_stdout

from sedaia_build import Project
from sedaia_build.errors import ConfigurationError, SedaiaBuildError, TaskFailedError
from sedaia_build.http_client import HttpRequest, HttpResponse
from sedaia_build.plugins.github import GitHub, GitHubPublisher, register_github_tasks
from sedaia_build.plugins.publish import ReleaseRef
from sedaia_build.tasks import RunFinished, TaskEvent, TaskFailed
from tests.forge_support import SENTINEL, SHA, TAG, FakeOpener, FakeVcs, ProjectCase, reply

API = "https://api.github.com"
BASE = f"{API}/repos/acme/rig"
UPLOADS = "https://uploads.github.com/repos/acme/rig/releases/7/assets"
ENV = {"GITHUB_TOKEN": SENTINEL, "GITHUB_REPOSITORY": "acme/rig"}
PACKAGE_NAME = "sample_extension-1.2.3.zip"
TAG_OBJECT = "b" * 40


def happy(opener: FakeOpener, base: str = BASE) -> None:
    opener.route("GET", f"{base}/git/ref/tags/{TAG}", reply(404, {"message": "Not Found"}))
    opener.route("GET", f"{base}/releases/tags/{TAG}", reply(404, {"message": "Not Found"}))
    opener.route("POST", f"{base}/git/tags", reply(201, {"sha": TAG_OBJECT}))
    opener.route("POST", f"{base}/git/refs", reply(201, {}))
    opener.route(
        "POST",
        f"{base}/releases",
        reply(
            201,
            {
                "id": 7,
                "upload_url": f"{UPLOADS}{{?name,label}}",
                "html_url": f"https://github.com/acme/rig/releases/tag/{TAG}",
            },
        ),
    )
    opener.route("POST", f"{UPLOADS}?name={PACKAGE_NAME}", reply(201, {}))
    opener.route("POST", f"{UPLOADS}?name=rig.blend", reply(201, {}))
    opener.route("PATCH", f"{base}/releases/7", reply(200, {}))
    opener.route("DELETE", f"{base}/releases/7", reply(204))
    opener.route("DELETE", f"{base}/git/refs/tags/{TAG}", reply(204))


class GitHubCase(ProjectCase):
    def setup_task(
        self, environ: dict[str, str] | None = None, **kwargs: object
    ) -> tuple[Project, FakeOpener]:
        project = self.make_project(environ=ENV if environ is None else environ, **kwargs)  # pyright: ignore[reportArgumentType]
        project.config(GitHub).token = project.secret("GITHUB_TOKEN", description="token")
        opener = FakeOpener()
        happy(opener)
        register_github_tasks(project, opener, FakeVcs(SHA))
        return project, opener

    def go(self, project: Project, *flags: str) -> str:
        out = io.StringIO()
        with redirect_stdout(out), redirect_stderr(io.StringIO()):
            project.run("publish-github", options={"publish-github": list(flags)} if flags else None)
        return out.getvalue()

    def fails(self, project: Project) -> SedaiaBuildError:
        with self.assertRaises(TaskFailedError) as caught:
            self.go(project)
        return caught.exception.cause


class ConfigTests(ProjectCase):
    def rejects(self, field: str, value: object) -> None:
        with self.assertRaisesRegex(ConfigurationError, f"github.GitHub.{field}"):
            setattr(GitHub(), field, value)

    def test_defaults(self) -> None:
        config = GitHub()
        self.assertEqual((config.token, config.repository, config.api_url), (None, None, None))

    def test_rejects(self) -> None:
        for bad in ("http://api.example", "https://u:p@api.example", "https://x/#f", "x", 3):
            self.rejects("api_url", bad)
        for bad in ("acme", "a/b/c", "../x", 3):
            self.rejects("repository", bad)
        for bad in ("string", 3):
            self.rejects("token", bad)

    def test_apply_registers_task_and_default_token(self) -> None:
        project = self.make_project()
        project.apply(GitHub)
        self.assertIn("publish-github", [task.name for task in project.tasks])
        token = project.config(GitHub).token
        assert token is not None
        self.assertEqual(token.key, "GITHUB_TOKEN")

    def test_both_forges_can_be_applied_together(self) -> None:
        from sedaia_build.plugins.forgejo import Forgejo

        project = self.make_project()
        project.apply(Forgejo, GitHub)
        names = [task.name for task in project.tasks]
        self.assertIn("publish-forgejo", names)
        self.assertIn("publish-github", names)

    def test_env_keys_are_listed(self) -> None:
        project = self.make_project(environ=ENV)
        project.apply(GitHub)
        out = io.StringIO()
        with redirect_stdout(out):
            project.run("env")
        for key in ("GITHUB_API_URL", "GITHUB_REPOSITORY", "GITHUB_SHA", "GITHUB_TOKEN"):
            self.assertIn(key, out.getvalue())
        self.assertNotIn(SENTINEL, out.getvalue())


class SettingsTests(GitHubCase):
    def test_default_api_url(self) -> None:
        project, opener = self.setup_task()
        self.go(project)
        self.assertEqual(opener.calls()[0], f"GET {BASE}/git/ref/tags/{TAG}")

    def test_env_api_url_and_trailing_slash(self) -> None:
        project, opener = self.setup_task(
            environ={**ENV, "GITHUB_API_URL": "https://ghe.example/api/v3/"}
        )
        base = "https://ghe.example/api/v3/repos/acme/rig"
        happy(opener, base)
        self.go(project)
        self.assertEqual(opener.calls()[0], f"GET {base}/git/ref/tags/{TAG}")

    def test_config_wins_over_env(self) -> None:
        project, opener = self.setup_task(environ={**ENV, "GITHUB_API_URL": "https://env.example"})
        project.config(GitHub).api_url = "https://cfg.example"
        project.config(GitHub).repository = "me/mine"
        with self.assertRaises(AssertionError):
            self.go(project)
        self.assertEqual(opener.calls(), [f"GET https://cfg.example/repos/me/mine/git/ref/tags/{TAG}"])

    def test_missing_repository_names_field_and_key(self) -> None:
        project, opener = self.setup_task(environ={"GITHUB_TOKEN": SENTINEL})
        error = self.fails(project)
        self.assertIsInstance(error, ConfigurationError)
        self.assertIn("github.GitHub.repository", str(error))
        self.assertIn("GITHUB_REPOSITORY", str(error))
        self.assertEqual(opener.requests, [])

    def test_bad_env_api_url_is_named_but_not_echoed(self) -> None:
        project, opener = self.setup_task(
            environ={**ENV, "GITHUB_API_URL": "https://user:hunter2@api.example"}
        )
        error = str(self.fails(project))
        self.assertIn("GITHUB_API_URL", error)
        self.assertNotIn("hunter2", error)
        self.assertEqual(opener.requests, [])


class RequestTests(GitHubCase):
    def test_happy_run_requests(self) -> None:
        project, opener = self.setup_task()
        out = self.go(project)
        self.assertEqual(
            opener.calls(),
            [
                f"GET {BASE}/git/ref/tags/{TAG}",
                f"GET {BASE}/releases/tags/{TAG}",
                f"POST {BASE}/git/tags",
                f"POST {BASE}/git/refs",
                f"POST {BASE}/releases",
                f"POST {UPLOADS}?name={PACKAGE_NAME}",
                f"POST {UPLOADS}?name=rig.blend",
                f"PATCH {BASE}/releases/7",
            ],
        )
        self.assertIn(f"published https://github.com/acme/rig/releases/tag/{TAG}", out)
        first = opener.requests[0]
        self.assertEqual(
            dict(first.headers),
            {
                "Accept": "application/vnd.github+json",
                "Authorization": f"Bearer {SENTINEL}",
                "User-Agent": first.headers["User-Agent"],
                "X-GitHub-Api-Version": "2022-11-28",
            },
        )
        self.assertEqual(
            json.loads(opener.requests[2].body or b""),
            {"tag": TAG, "message": "Sample Extension 1.2.3", "object": SHA, "type": "commit"},
        )
        self.assertEqual(
            json.loads(opener.requests[3].body or b""),
            {"ref": f"refs/tags/{TAG}", "sha": TAG_OBJECT},
        )
        self.assertEqual(
            json.loads(opener.requests[4].body or b""),
            {
                "tag_name": TAG,
                "name": "Sample Extension 1.2.3",
                "body": "### Added\n\n- New thing.\n",
                "draft": True,
                "prerelease": False,
            },
        )
        self.assertEqual(json.loads(opener.requests[7].body or b""), {"draft": False})

    def test_upload_is_raw_bytes(self) -> None:
        project, opener = self.setup_task()
        self.go(project)
        upload = opener.requests[5]
        self.assertEqual(upload.body, b"PACKAGE-BYTES")
        self.assertEqual(upload.headers["Content-Type"], "application/octet-stream")
        self.assertEqual(upload.headers["Authorization"], f"Bearer {SENTINEL}")
        self.assertEqual(opener.requests[6].body, b"ARTIFACT-BYTES extras/rig.blend")

    def test_draft_skips_finish(self) -> None:
        project, opener = self.setup_task()
        self.go(project, "draft", "prerelease")
        self.assertNotIn(f"PATCH {BASE}/releases/7", opener.calls())
        self.assertTrue(json.loads(opener.requests[4].body or b"")["prerelease"])

    def test_special_characters_are_quoted(self) -> None:
        project = self.make_project(environ={"K": SENTINEL})
        opener = FakeOpener()
        publisher = GitHubPublisher(opener, API, "acme/rig", project.secret("K", description="d"))
        tag = "v1/α b?#%"
        quoted = "v1/%CE%B1%20b%3F%23%25"  # "/" stays a path separator in tags
        opener.route("GET", f"{BASE}/git/ref/tags/{quoted}", reply(404))
        opener.route("GET", f"{BASE}/releases/tags/{quoted}", reply(200, {}))
        opener.route("DELETE", f"{BASE}/git/refs/tags/{quoted}", reply(404))
        self.assertFalse(publisher.tag_exists(tag))
        self.assertTrue(publisher.release_exists(tag))
        publisher.delete_tag(tag)
        path = self.write("odd.bin", "bytes")
        release = ReleaseRef(9, None, f"{UPLOADS}")
        opener.route("POST", f"{UPLOADS}?name=a%20b%26c%2F%C3%A9.blend", reply(201, {}))
        publisher.upload(release, path, "a b&c/é.blend")

    def test_upload_url_must_be_https(self) -> None:
        for bad in ("http://uploads.github.com/x{?name}", "https://u:p@uploads.github.com/x{?name}"):
            with self.subTest(bad=bad):
                project, opener = self.setup_task()
                opener.route("POST", f"{BASE}/releases", reply(201, {"id": 7, "upload_url": bad}))
                error = str(self.fails(project))
                self.assertIn("upload URL", error)
                self.assertNotIn("u:p", error)
                self.assertEqual(opener.calls()[-1], f"DELETE {BASE}/git/refs/tags/{TAG}")


class FailureTests(GitHubCase):
    def test_tag_object_without_sha(self) -> None:
        project, opener = self.setup_task()
        opener.route("POST", f"{BASE}/git/tags", reply(201, {}))
        self.assertIn("no tag object sha", str(self.fails(project)))
        # No ref was created, so there is no tag to delete.
        self.assertEqual([r.method for r in opener.requests], ["GET", "GET", "POST"])

    def test_ref_creation_failure_deletes_nothing(self) -> None:
        project, opener = self.setup_task()
        opener.route("POST", f"{BASE}/git/refs", reply(422, {"message": "Reference already exists"}))
        error = str(self.fails(project))
        self.assertEqual(
            error, f"GitHub create tag reference {TAG}: HTTP 422: Reference already exists"
        )
        self.assertEqual([r.method for r in opener.requests], ["GET", "GET", "POST", "POST"])

    def test_create_release_failure_deletes_tag_only(self) -> None:
        project, opener = self.setup_task()
        opener.route("POST", f"{BASE}/releases", reply(500, {"message": "down"}))
        self.assertIn("(rolled back: tag)", str(self.fails(project)))
        self.assertEqual(opener.calls()[-1], f"DELETE {BASE}/git/refs/tags/{TAG}")

    def test_upload_failure_deletes_release_then_tag(self) -> None:
        project, opener = self.setup_task()
        opener.route("POST", f"{UPLOADS}?name=rig.blend", reply(500, raw=b"oops"))
        error = self.fails(project)
        self.assertEqual(
            str(error), "GitHub upload rig.blend: HTTP 500: oops (rolled back: release, tag)"
        )
        self.assertEqual(
            opener.calls()[-2:],
            [f"DELETE {BASE}/releases/7", f"DELETE {BASE}/git/refs/tags/{TAG}"],
        )

    def test_rollback_failure_is_added(self) -> None:
        project, opener = self.setup_task()
        opener.route("PATCH", f"{BASE}/releases/7", reply(500, {"message": "x"}))
        opener.route("DELETE", f"{BASE}/git/refs/tags/{TAG}", reply(403, {"message": "no"}))
        text = str(self.fails(project))
        self.assertTrue(text.startswith("GitHub publish release 7: HTTP 500: x; "))
        self.assertIn(f"rollback failed: tag: GitHub delete tag {TAG}: HTTP 403: no", text)
        self.assertIn(f"DELETE {BASE}/releases/7", opener.calls())

    def test_precheck_release_exists(self) -> None:
        project, opener = self.setup_task()
        opener.route("GET", f"{BASE}/releases/tags/{TAG}", reply(200, {}))
        self.assertIn(f"release for {TAG} already exists", str(self.fails(project)))
        self.assertEqual([r.method for r in opener.requests], ["GET", "GET"])


class SentinelTests(GitHubCase):
    def run_collecting(
        self, project: Project, opener: FakeOpener
    ) -> tuple[list[str], list[TaskEvent]]:
        events: list[TaskEvent] = []
        project.subscribe(events.append)
        out, err = io.StringIO(), io.StringIO()
        texts: list[str] = []
        try:
            with redirect_stdout(out), redirect_stderr(err):
                project.run("publish-github")
        except TaskFailedError as error:
            texts += [str(error), str(error.cause), repr(error), repr(error.cause)]
        texts += [out.getvalue(), err.getvalue()]
        texts += [request.url for request in opener.requests]
        texts += [repr(request) for request in opener.requests]
        texts += [repr(event) for event in events]
        texts.append((self.root / "dist/release-plan.json").read_text(encoding="utf-8"))
        texts += [repr(project.config(GitHub)), repr(project.config(GitHub).token)]
        return texts, events

    def assert_clean(self, texts: list[str]) -> None:
        for text in texts:
            self.assertNotIn(SENTINEL, text)

    def assert_sent_in_header_only(self, opener: FakeOpener) -> None:
        self.assertTrue(opener.requests)
        for request in opener.requests:
            self.assertEqual(request.headers["Authorization"], f"Bearer {SENTINEL}")
            self.assertNotIn(SENTINEL, request.url)
            self.assertNotIn(SENTINEL, (request.body or b"").decode("utf-8", errors="replace"))
            others = {k: v for k, v in request.headers.items() if k != "Authorization"}
            self.assertNotIn(SENTINEL, repr(others))

    def test_happy_run(self) -> None:
        project, opener = self.setup_task()
        texts, _ = self.run_collecting(project, opener)
        self.assert_clean(texts)
        self.assert_sent_in_header_only(opener)

    def test_publisher_repr(self) -> None:
        project, _ = self.setup_task()
        publisher = GitHubPublisher(
            FakeOpener(), API, "acme/rig", project.config(GitHub).token  # pyright: ignore[reportArgumentType]
        )
        self.assert_clean([repr(publisher), str(publisher), repr(vars(publisher))])

    def test_failures_that_echo_the_authorization_header(self) -> None:
        def json_echo(request: HttpRequest) -> HttpResponse:
            return reply(500, {"message": f"bad credentials: {request.headers['Authorization']}"})

        def raw_echo(request: HttpRequest) -> HttpResponse:
            return reply(502, raw=f"<html>{request.headers['Authorization']}</html>".encode())

        def long_echo(request: HttpRequest) -> HttpResponse:
            return reply(500, raw=("x" * 190 + request.headers["Authorization"]).encode())

        steps = [
            ("GET", f"{BASE}/git/ref/tags/{TAG}"),
            ("POST", f"{BASE}/git/tags"),
            ("POST", f"{BASE}/git/refs"),
            ("POST", f"{BASE}/releases"),
            ("POST", f"{UPLOADS}?name=rig.blend"),
            ("PATCH", f"{BASE}/releases/7"),
        ]
        for echo in (json_echo, raw_echo, long_echo):
            for method, url in steps:
                with self.subTest(echo=echo.__name__, step=f"{method} {url}"):
                    project, opener = self.setup_task()
                    opener.route(method, url, echo)
                    opener.route("DELETE", f"{BASE}/releases/7", echo)
                    opener.route("DELETE", f"{BASE}/git/refs/tags/{TAG}", echo)
                    texts, events = self.run_collecting(project, opener)
                    self.assert_clean(texts)
                    self.assertTrue(any(isinstance(e, TaskFailed) for e in events))
                    self.assertEqual(events[-1], RunFinished(False))
                    self.assert_sent_in_header_only(opener)
