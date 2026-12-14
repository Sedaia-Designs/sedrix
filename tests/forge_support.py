"""Shared test helpers for the publish tests: a fake `Vcs`, a fake opener and a temporary project."""

import io
import json
import tempfile
import unittest
from collections.abc import Callable, Mapping
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

from sedaia_build import Project, Version
from sedaia_build.http_client import HttpRequest, HttpResponse
from sedaia_build.plugins import git
from sedaia_build.plugins.blender import Extension, Toolchain
from sedaia_build.plugins.release import ReleasePlan

SENTINEL = "SENTINEL-SECRET-1234"
SHA = "a1b2c3d4e5" * 4
TAG = "v1.2.3"
PACKAGE = "dist/sample_extension-1.2.3.zip"


class FakeVcs:
    def __init__(self, head: str = "a" * 40) -> None:
        self.sha = head
        self.heads = 0

    def current_branch(self) -> str | None:
        return "main"

    def status(self) -> list[str]:
        return []

    def local_tag_exists(self, tag: str) -> bool:
        return False

    def remote_tag_exists(self, remote: str, tag: str) -> bool:
        return False

    def describe(self) -> str:
        return "x"

    def head(self) -> str:
        self.heads += 1
        return self.sha


def reply(status: int, data: object = None, raw: bytes | None = None) -> HttpResponse:
    body = raw if raw is not None else b"" if data is None else json.dumps(data).encode("utf-8")
    return HttpResponse(status, {}, body)


class FakeOpener:
    """Records requests and answers from `routes`, keyed by `(method, url)`.

    A route may be a response or a callable taking the request. An unrouted request raises.
    """

    def __init__(self) -> None:
        self.requests: list[HttpRequest] = []
        self.routes: dict[tuple[str, str], HttpResponse | Callable[[HttpRequest], HttpResponse]] = {}

    def route(
        self,
        method: str,
        url: str,
        response: HttpResponse | Callable[[HttpRequest], HttpResponse],
    ) -> None:
        self.routes[(method, url)] = response

    def __call__(self, request: HttpRequest) -> HttpResponse:
        self.requests.append(request)
        found = self.routes.get((request.method, request.url))
        if found is None:
            raise AssertionError(f"unexpected request {request.method} {request.url}")
        return found(request) if callable(found) else found

    def calls(self) -> list[str]:
        return [f"{request.method} {request.url}" for request in self.requests]


class ProjectCase(unittest.TestCase):
    """A temporary project with an extension, a toolchain, a plan, a package and an artifact."""

    def make_project(
        self,
        environ: Mapping[str, str] | None = None,
        artifacts: tuple[str, ...] = ("extras/rig.blend",),
        prerelease: bool = False,
        write_plan: bool = True,
        write_files: bool = True,
    ) -> Project:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        project = Project(self.root / "build.py", environ=dict(environ or {}), platform="linux")
        project.apply(Toolchain, git.Git)
        with project.configure(Extension) as ext:
            ext.id = "sample_extension"
            ext.version = Version("1.2.3")
            ext.name = "Sample Extension"
            ext.tagline = "A tiny add-on"
            ext.maintainer = "Example Maintainer"
            ext.blender_version_min = "4.2.0"
            ext.license = ["SPDX:GPL-3.0-or-later"]
        with project.configure(Toolchain) as toolchain:
            toolchain.blender = "5.2.2"
        self.plan = ReleasePlan(
            id="sample_extension",
            name="Sample Extension",
            version="1.2.3",
            tag=TAG,
            title="Sample Extension 1.2.3",
            prerelease=prerelease,
            blender_version="5.2.2",
            package=PACKAGE,
            artifacts=artifacts,
            notes="### Added\n\n- New thing.\n",
        )
        if write_plan:
            self.write("dist/release-plan.json", self.plan.to_json())
        if write_files:
            self.write(PACKAGE, "PACKAGE-BYTES")
            for item in artifacts:
                self.write(item, f"ARTIFACT-BYTES {item}")
        return project

    def write(self, relative: str, text: str) -> Path:
        path = self.root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        return path

    def run_task(
        self, project: Project, task: str, *flags: str
    ) -> tuple[str, str]:
        out, err = io.StringIO(), io.StringIO()
        options = {task: list(flags)} if flags else None
        with redirect_stdout(out), redirect_stderr(err):
            project.run(task, options=options)
        return out.getvalue(), err.getvalue()
