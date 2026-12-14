"""Tests for the publish flow, with a fake `Publisher`; no HTTP."""

import io
from contextlib import redirect_stderr, redirect_stdout
from dataclasses import dataclass
from pathlib import Path

from sedaia_build import Project, Secret
from sedaia_build.errors import (
    ConfigurationError,
    MissingKeysError,
    PublishError,
    SedaiaBuildError,
    TaskFailedError,
)
from sedaia_build.plugins.publish import (
    Publisher,
    ReleaseRef,
    https_url,
    register_publish_task,
    repository_name,
)
from tests.forge_support import SHA, TAG, FakeVcs, ProjectCase

TASK = "publish-fake"
REF = ReleaseRef(7, "https://forge.example/r/7")


@dataclass
class FakeConfig:
    token: Secret | None = None


class FakePublisher:
    def __init__(self) -> None:
        self.calls: list[str] = []
        self.tag_present = False
        self.release_present = False
        self.fail: dict[str, BaseException] = {}
        self.release_args: tuple[str, str, str, bool] | None = None

    def _do(self, call: str, key: str) -> None:
        self.calls.append(call)
        if key in self.fail:
            raise self.fail[key]

    def tag_exists(self, tag: str) -> bool:
        self.calls.append(f"tag_exists {tag}")
        return self.tag_present

    def release_exists(self, tag: str) -> bool:
        self.calls.append(f"release_exists {tag}")
        return self.release_present

    def create_tag(self, tag: str, commit: str, message: str) -> None:
        self._do(f"create_tag {tag} {commit} {message}", "create_tag")

    def create_release(self, tag: str, title: str, notes: str, prerelease: bool) -> ReleaseRef:
        self.release_args = (tag, title, notes, prerelease)
        self._do(f"create_release {tag} prerelease={prerelease}", "create_release")
        return REF

    def upload(self, release: ReleaseRef, path: Path, name: str) -> None:
        self._do(f"upload {release.id} {name} {path.read_text(encoding='utf-8')}", f"upload {name}")

    def finish(self, release: ReleaseRef) -> None:
        self._do(f"finish {release.id}", "finish")

    def delete_release(self, release: ReleaseRef) -> None:
        self._do(f"delete_release {release.id}", "delete_release")

    def delete_tag(self, tag: str) -> None:
        self._do(f"delete_tag {tag}", "delete_tag")


_check: Publisher = FakePublisher()

READS = [f"tag_exists {TAG}", f"release_exists {TAG}"]
CREATE_TAG = f"create_tag {TAG} {'a' * 40} Sample Extension 1.2.3"
CREATE_RELEASE = f"create_release {TAG} prerelease=False"
UPLOADS = [
    "upload 7 sample_extension-1.2.3.zip PACKAGE-BYTES",
    "upload 7 rig.blend ARTIFACT-BYTES extras/rig.blend",
]


class PublishCase(ProjectCase):
    def setup_task(
        self, environ: dict[str, str] | None = None, **kwargs: object
    ) -> tuple[Project, FakePublisher, FakeVcs]:
        project = self.make_project(environ={"FAKE_TOKEN": "x", **(environ or {})}, **kwargs)  # pyright: ignore[reportArgumentType]
        config = project.config(FakeConfig)
        config.token = project.secret("FAKE_TOKEN", description="fake")
        publisher = FakePublisher()
        vcs = FakeVcs()
        register_publish_task(project, TASK, FakeConfig, lambda: publisher, vcs, forge="Fake")
        return project, publisher, vcs

    def go(self, project: Project, *flags: str) -> str:
        out = io.StringIO()
        options = {TASK: list(flags)} if flags else None
        with redirect_stdout(out), redirect_stderr(io.StringIO()):
            project.run(TASK, options=options)
        return out.getvalue()

    def fails(self, project: Project, *flags: str) -> SedaiaBuildError:
        with self.assertRaises(TaskFailedError) as caught:
            self.go(project, *flags)
        return caught.exception.cause


class FlowTests(PublishCase):
    def test_happy_path(self) -> None:
        project, publisher, _ = self.setup_task()
        out = self.go(project)
        self.assertEqual(
            publisher.calls, [*READS, CREATE_TAG, CREATE_RELEASE, *UPLOADS, "finish 7"]
        )
        self.assertIn(f"created tag {TAG} at {'a' * 12}", out)
        self.assertIn("uploaded sample_extension-1.2.3.zip", out)
        self.assertIn("uploaded rig.blend", out)
        self.assertIn("published https://forge.example/r/7", out)
        assert publisher.release_args is not None
        self.assertEqual(publisher.release_args[2], "### Added\n\n- New thing.\n")

    def test_draft_skips_finish(self) -> None:
        project, publisher, _ = self.setup_task()
        out = self.go(project, "draft")
        self.assertEqual(publisher.calls, [*READS, CREATE_TAG, CREATE_RELEASE, *UPLOADS])
        self.assertNotIn("published", out)

    def test_prerelease_flag(self) -> None:
        project, publisher, _ = self.setup_task()
        self.go(project, "prerelease")
        self.assertIn(f"create_release {TAG} prerelease=True", publisher.calls)

    def test_plan_prerelease(self) -> None:
        project, publisher, _ = self.setup_task(prerelease=True)
        self.go(project)
        self.assertIn(f"create_release {TAG} prerelease=True", publisher.calls)

    def test_no_artifacts(self) -> None:
        project, publisher, _ = self.setup_task(artifacts=())
        self.go(project)
        self.assertEqual(
            publisher.calls, [*READS, CREATE_TAG, CREATE_RELEASE, UPLOADS[0], "finish 7"]
        )


class InputTests(PublishCase):
    def test_missing_plan(self) -> None:
        project, publisher, _ = self.setup_task(write_plan=False)
        error = self.fails(project)
        self.assertIsInstance(error, PublishError)
        self.assertRegex(str(error), r"dist/release-plan\.json does not exist; run release-plan")
        self.assertEqual(publisher.calls, [])

    def test_malformed_plan(self) -> None:
        project, publisher, _ = self.setup_task()
        self.write("dist/release-plan.json", "{")
        self.assertIn("malformed release plan", str(self.fails(project)))
        self.assertEqual(publisher.calls, [])

    def test_missing_package(self) -> None:
        project, publisher, _ = self.setup_task()
        (self.root / "dist/sample_extension-1.2.3.zip").unlink()
        self.assertRegex(str(self.fails(project)), r"package.*not a file; run build")
        self.assertEqual(publisher.calls, [])

    def test_missing_artifact(self) -> None:
        project, publisher, _ = self.setup_task()
        (self.root / "extras/rig.blend").unlink()
        self.assertRegex(str(self.fails(project)), r"artifact 'extras/rig.blend' is not a file")
        self.assertEqual(publisher.calls, [])

    def test_artifact_outside_project(self) -> None:
        project, publisher, _ = self.setup_task(artifacts=("../outside.blend",))
        self.assertRegex(str(self.fails(project)), r"must resolve inside the project")
        self.assertEqual(publisher.calls, [])

    def test_tag_exists_writes_nothing(self) -> None:
        project, publisher, _ = self.setup_task()
        publisher.tag_present = True
        self.assertRegex(str(self.fails(project)), rf"tag {TAG} already exists")
        self.assertEqual(publisher.calls, [f"tag_exists {TAG}"])

    def test_release_exists_writes_nothing(self) -> None:
        project, publisher, _ = self.setup_task()
        publisher.release_present = True
        self.assertRegex(str(self.fails(project)), rf"release for {TAG} already exists")
        self.assertEqual(publisher.calls, READS)

    def test_missing_token_fails_at_planning(self) -> None:
        project = self.make_project(environ={})
        config = project.config(FakeConfig)
        config.token = project.secret("FAKE_TOKEN", description="fake")
        made: list[int] = []

        def make() -> Publisher:
            made.append(1)
            return FakePublisher()

        register_publish_task(project, TASK, FakeConfig, make, FakeVcs(), forge="Fake")
        with self.assertRaises(MissingKeysError) as caught:
            self.go(project)
        self.assertIn("FAKE_TOKEN", str(caught.exception))
        self.assertEqual(made, [])


class CommitTests(PublishCase):
    def commit_of(self, publisher: FakePublisher) -> str:
        return next(call for call in publisher.calls if call.startswith("create_tag")).split()[2]

    def test_local_uses_head(self) -> None:
        project, publisher, vcs = self.setup_task()
        vcs.sha = SHA
        self.go(project)
        self.assertEqual(self.commit_of(publisher), SHA)
        self.assertEqual(vcs.heads, 1)

    def test_ci_uses_github_sha(self) -> None:
        for flag in ("GITHUB_ACTIONS", "FORGEJO_ACTIONS"):
            with self.subTest(flag=flag):
                project, publisher, vcs = self.setup_task(
                    environ={flag: "true", "GITHUB_SHA": SHA}
                )
                self.go(project)
                self.assertEqual(self.commit_of(publisher), SHA)
                self.assertEqual(vcs.heads, 0)

    def test_ci_without_sha(self) -> None:
        project, publisher, vcs = self.setup_task(environ={"GITHUB_ACTIONS": "true"})
        self.assertRegex(str(self.fails(project)), "GITHUB_SHA is not set")
        self.assertEqual(publisher.calls, [])
        self.assertEqual(vcs.heads, 0)

    def test_ci_with_bad_sha(self) -> None:
        for bad in ("abc", SHA.upper(), "g" * 40, SHA + "0"):
            with self.subTest(bad=bad):
                project, publisher, _ = self.setup_task(
                    environ={"GITHUB_ACTIONS": "true", "GITHUB_SHA": bad}
                )
                self.assertRegex(str(self.fails(project)), "GITHUB_SHA is not a full")
                self.assertEqual(publisher.calls, [])

    def test_sha256_accepted(self) -> None:
        project, publisher, _ = self.setup_task(
            environ={"GITHUB_ACTIONS": "true", "GITHUB_SHA": "f" * 64}
        )
        self.go(project)
        self.assertEqual(self.commit_of(publisher), "f" * 64)


class RollbackTests(PublishCase):
    def failing(self, key: str) -> tuple[FakePublisher, SedaiaBuildError]:
        project, publisher, _ = self.setup_task()
        publisher.fail[key] = PublishError(f"boom at {key}")
        return publisher, self.fails(project)

    def test_create_tag_fails_deletes_nothing(self) -> None:
        publisher, error = self.failing("create_tag")
        self.assertEqual(publisher.calls, [*READS, CREATE_TAG])
        self.assertEqual(str(error), "boom at create_tag")

    def test_create_release_fails_deletes_tag_only(self) -> None:
        publisher, error = self.failing("create_release")
        self.assertEqual(
            publisher.calls, [*READS, CREATE_TAG, CREATE_RELEASE, f"delete_tag {TAG}"]
        )
        self.assertEqual(str(error), "boom at create_release (rolled back: tag)")

    def test_package_upload_fails(self) -> None:
        publisher, error = self.failing("upload sample_extension-1.2.3.zip")
        self.assertEqual(
            publisher.calls,
            [*READS, CREATE_TAG, CREATE_RELEASE, UPLOADS[0], "delete_release 7", f"delete_tag {TAG}"],
        )
        self.assertEqual(
            str(error), "boom at upload sample_extension-1.2.3.zip (rolled back: release, tag)"
        )

    def test_artifact_upload_fails(self) -> None:
        publisher, error = self.failing("upload rig.blend")
        self.assertEqual(
            publisher.calls,
            [
                *READS,
                CREATE_TAG,
                CREATE_RELEASE,
                *UPLOADS,
                "delete_release 7",
                f"delete_tag {TAG}",
            ],
        )
        self.assertIsInstance(error, PublishError)

    def test_finish_fails(self) -> None:
        publisher, _ = self.failing("finish")
        self.assertEqual(
            publisher.calls[-3:], ["finish 7", "delete_release 7", f"delete_tag {TAG}"]
        )

    def test_draft_run_does_not_finish(self) -> None:
        project, publisher, _ = self.setup_task()
        publisher.fail["upload rig.blend"] = PublishError("x")
        self.fails(project, "draft")
        self.assertNotIn("finish 7", publisher.calls)

    def test_rollback_failure_keeps_original(self) -> None:
        project, publisher, _ = self.setup_task()
        publisher.fail["upload rig.blend"] = PublishError("upload broke")
        publisher.fail["delete_release"] = PublishError("release gone wrong")
        error = self.fails(project)
        text = str(error)
        self.assertTrue(text.startswith("upload broke; "))
        self.assertIn("rollback failed: release: release gone wrong", text)
        self.assertNotIn("rolled back", text)
        # The tag is still attempted after the release rollback failed.
        self.assertEqual(publisher.calls[-1], f"delete_tag {TAG}")

    def test_both_rollbacks_fail(self) -> None:
        project, publisher, _ = self.setup_task()
        publisher.fail["finish"] = PublishError("finish broke")
        publisher.fail["delete_release"] = PublishError("r")
        publisher.fail["delete_tag"] = PublishError("t")
        text = str(self.fails(project))
        self.assertEqual(
            text, "finish broke; rollback failed: release: r; rollback failed: tag: t"
        )

    def test_other_error_kinds_are_wrapped(self) -> None:
        project, publisher, _ = self.setup_task()
        publisher.fail["create_release"] = ConfigurationError("odd")
        error = self.fails(project)
        self.assertIsInstance(error, PublishError)
        self.assertEqual(str(error), "odd (rolled back: tag)")

    def test_unexpected_error_still_rolls_back_and_propagates_unchanged(self) -> None:
        project, publisher, _ = self.setup_task()
        original = RuntimeError("bug")
        publisher.fail["upload rig.blend"] = original
        with self.assertRaises(RuntimeError) as caught, redirect_stdout(io.StringIO()):
            project.run(TASK)
        self.assertIs(caught.exception, original)
        self.assertEqual(publisher.calls[-2:], ["delete_release 7", f"delete_tag {TAG}"])

    def test_unexpected_error_with_failing_rollback_reports_on_stderr(self) -> None:
        project, publisher, _ = self.setup_task()
        publisher.fail["create_release"] = RuntimeError("bug")
        publisher.fail["delete_tag"] = PublishError("cannot delete")
        err = io.StringIO()
        with self.assertRaises(RuntimeError), redirect_stdout(io.StringIO()), redirect_stderr(err):
            project.run(TASK)
        self.assertIn("rollback failed: tag: cannot delete", err.getvalue())


class ValidatorTests(PublishCase):
    def test_https_url(self) -> None:
        for good in ("https://forge.example", "https://forge.example/", "https://f.example:8443/base"):
            https_url(good)
        for bad in (
            "http://forge.example",
            "https://",
            "https://user:pass@forge.example",
            "https://user@forge.example",
            "https://forge.example/?a=1",
            "https://forge.example/#x",
            "https://forge.example/ x",
            "forge.example",
            "https://forge.example:99999",
            3,
        ):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                https_url(bad)

    def test_repository(self) -> None:
        for good in ("owner/name", "A.b_c-1/x.y"):
            repository_name(good)
        for bad in ("owner", "a/b/c", "/b", "a/", "a b/c", "a/../b", "../x", "./x", "a/b?", "", 3):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                repository_name(bad)
