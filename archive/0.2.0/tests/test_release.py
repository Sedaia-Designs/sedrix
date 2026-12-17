"""Tests for the release plugin: `Release`, the plan JSON and the `release-plan` task."""

import io
import json
import os
import tempfile
import unittest
from collections.abc import Mapping
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

from sedrix import Project, Version, lazy
from sedrix.errors import (
    BuildError,
    ConfigurationError,
    GitError,
    ReleaseError,
    SecretLeakError,
    SedrixError,
    TaskFailedError,
)
from sedrix.plugins import blender, git
from sedrix.plugins.blender import Extension, Toolchain, package_path
from sedrix.plugins.release import (
    Release,
    ReleasePlan,
    load_plan,
    make_plan,
    register_release_tasks,
)

SENTINEL = "SENTINEL-SECRET-1234"
NOTES = "### Added\n\n- New thing.\n"


class FakeVcs:
    def __init__(
        self,
        branch: str | None = "main",
        status: list[str] | None = None,
        local: set[str] | None = None,
        remote: set[str] | None = None,
    ) -> None:
        self.branch = branch
        self.lines = status or []
        self.local = local or set()
        self.remote = remote or set()
        self.calls: list[str] = []

    def current_branch(self) -> str | None:
        self.calls.append("branch")
        return self.branch

    def status(self) -> list[str]:
        self.calls.append("status")
        return self.lines

    def local_tag_exists(self, tag: str) -> bool:
        self.calls.append(f"local {tag}")
        return tag in self.local

    def remote_tag_exists(self, remote: str, tag: str) -> bool:
        self.calls.append(f"remote {remote} {tag}")
        return tag in self.remote

    def describe(self) -> str:
        self.calls.append("describe")
        return "x"

    def head(self) -> str:
        self.calls.append("head")
        return "a" * 40


class Setup:
    """A temporary project with an extension, a toolchain and `release-plan` registered."""

    def __init__(
        self,
        folder: str,
        vcs: FakeVcs | None = None,
        environ: Mapping[str, str] | None = None,
        version: str = "1.2.3",
    ) -> None:
        self.root = Path(folder)
        self.vcs = vcs or FakeVcs()
        self.project = Project(self.root / "build.py", environ=dict(environ or {}), platform="linux")
        self.project.apply(Toolchain, git.Git)
        with self.project.configure(Extension) as ext:
            ext.id = "sample_extension"
            ext.version = Version(version)
            ext.name = "Sample Extension"
            ext.tagline = "A tiny add-on"
            ext.maintainer = "Example Maintainer"
            ext.blender_version_min = "4.2.0"
            ext.license = ["SPDX:GPL-3.0-or-later"]
        with self.project.configure(Toolchain) as toolchain:
            toolchain.blender = "5.2.2"
        register_release_tasks(self.project, self.vcs)
        self.release = self.project.config(Release)
        self.release.notes = NOTES

    @property
    def extension(self) -> Extension:
        return self.project.config(Extension)

    @property
    def toolchain(self) -> Toolchain:
        return self.project.config(Toolchain)

    def write(self, relative: str, text: str = "x") -> Path:
        path = self.root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        return path

    def run(self, *flags: str) -> tuple[str, str]:
        out, err = io.StringIO(), io.StringIO()
        options = {"release-plan": [flag.removeprefix("--") for flag in flags]} if flags else None
        with redirect_stdout(out), redirect_stderr(err):
            self.project.run("release-plan", options=options)
        return out.getvalue(), err.getvalue()

    def fails(self, *flags: str) -> SedrixError:
        out, err = io.StringIO(), io.StringIO()
        options = {"release-plan": [flag.removeprefix("--") for flag in flags]} if flags else None
        with redirect_stdout(out), redirect_stderr(err), self.assertRaisesRegexHelper() as caught:
            self.project.run("release-plan", options=options)
        return caught[0]

    def assertRaisesRegexHelper(self) -> "_Catch":
        return _Catch()


class _Catch:
    """Collects the cause of a `TaskFailedError`."""

    def __init__(self) -> None:
        self.found: list[SedrixError] = []

    def __enter__(self) -> list[SedrixError]:
        return self.found

    def __exit__(self, kind: object, value: BaseException | None, trace: object) -> bool:
        if not isinstance(value, TaskFailedError):
            return False
        self.found.append(value.cause)
        return True


class ReleaseCase(unittest.TestCase):
    def setup(self, **kwargs: object) -> Setup:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        return Setup(folder.name, **kwargs)  # pyright: ignore[reportArgumentType]


class ReleaseConfigTests(unittest.TestCase):
    def rejects(self, field: str, value: object, text: str = "") -> None:
        with self.assertRaisesRegex(ConfigurationError, f"release.Release.{field}.*{text}"):
            setattr(Release(), field, value)

    def test_defaults(self) -> None:
        release = Release()
        self.assertEqual(
            (release.tag, release.title, release.notes, release.artifacts, release.versions, release.outputs),
            (None, None, None, [], [], {}),
        )

    def test_accepts_values_and_lazies(self) -> None:
        release = Release()
        release.tag = "v1"
        release.tag = lazy(lambda: "v2")
        release.title = "A title"
        release.title = lazy(lambda: "t")
        release.notes = "notes"
        release.notes = lazy(lambda: "n")
        release.artifacts = ["a.blend", "src/lib/b.blend"]
        release.artifacts += ["c.blend"]
        release.versions = [Version("1.0.0"), lazy(lambda: Version("1.0.0-rc.1"))]
        release.outputs = {"rig_version": "7.5.0", "_x1": lazy(lambda: "y")}
        release.tag = None
        release.validate()

    def test_tag(self) -> None:
        for bad in ("", "a b", "-x", "a..b", "a~b", "x.lock", 3):
            self.rejects("tag", bad)

    def test_title(self) -> None:
        for bad in ("", "  ", "a\nb", "a\rb", 3):
            self.rejects("title", bad)

    def test_notes(self) -> None:
        for bad in ("", " \n ", 3):
            self.rejects("notes", bad)

    def test_artifacts(self) -> None:
        for bad in ("a", [""], [3], ["../x"], ["a/../../x"], ["/abs/x"], ["a\\..\\x"]):
            self.rejects("artifacts", bad)

    def test_in_place_artifact_edit_is_caught_by_validate(self) -> None:
        release = Release()
        release.artifacts.append("../x")
        with self.assertRaises(ConfigurationError):
            release.validate()

    def test_versions(self) -> None:
        for bad in ("1.0.0", ["1.0.0"], [None]):
            self.rejects("versions", bad)

    def test_outputs(self) -> None:
        for bad in ({"1x": "a"}, {"a-b": "a"}, {"": "a"}, {"a b": "a"}, {"a": 3}, ["a"]):
            self.rejects("outputs", bad)
        for name in ("id", "name", "version", "tag", "title", "package", "prerelease", "blender_version"):
            self.rejects("outputs", {name: "x"}, "built in")


class PlanTests(ReleaseCase):
    def test_defaults_for_tag_and_title(self) -> None:
        plan = make_plan(self.setup().project)
        self.assertEqual(plan.tag, "v1.2.3")
        self.assertEqual(plan.title, "Sample Extension 1.2.3")
        self.assertEqual(plan.package, "dist/sample_extension-1.2.3.zip")
        self.assertEqual(plan.blender_version, "5.2.2")
        self.assertEqual(plan.notes, NOTES)

    def test_prerelease_title_uses_display(self) -> None:
        plan = make_plan(self.setup(version="2.0.0-rc.4").project)
        self.assertEqual(plan.tag, "v2.0.0-rc.4")
        self.assertEqual(plan.title, "Sample Extension 2.0.0 RC4")

    def test_explicit_tag_and_title(self) -> None:
        setup = self.setup()
        setup.release.tag = "release-1"
        setup.release.title = "Hello"
        plan = make_plan(setup.project)
        self.assertEqual((plan.tag, plan.title), ("release-1", "Hello"))

    def test_lazies_resolve_only_when_planned(self) -> None:
        setup = self.setup()
        calls: list[str] = []
        setup.release.tag = lazy(lambda: calls.append("tag") or "t1")
        setup.release.title = lazy(lambda: calls.append("title") or "T")
        setup.release.notes = lazy(lambda: calls.append("notes") or "N")
        setup.release.versions.append(lazy(lambda: calls.append("version") or Version("1.0.0")))
        setup.release.outputs["extra"] = lazy(lambda: calls.append("output") or "e")
        self.assertEqual(calls, [])
        plan = make_plan(setup.project)
        self.assertCountEqual(calls, ["tag", "title", "notes", "version", "output"])
        self.assertEqual((plan.tag, plan.title, plan.notes, dict(plan.outputs)), ("t1", "T", "N", {"extra": "e"}))

    def test_prerelease_rule(self) -> None:
        setup = self.setup()
        self.assertFalse(make_plan(setup.project).prerelease)
        setup.release.versions = [Version("1.0.0"), lazy(lambda: Version("7.5.0"))]
        self.assertFalse(make_plan(setup.project).prerelease)
        setup.release.versions = [Version("1.0.0"), lazy(lambda: Version("7.5.0-rc.1"))]
        self.assertTrue(make_plan(setup.project).prerelease)
        self.assertTrue(make_plan(self.setup(version="1.0.0-beta.1").project).prerelease)

    def test_missing_notes(self) -> None:
        setup = self.setup()
        setup.release.notes = None
        with self.assertRaisesRegex(ConfigurationError, r"release\.Release\.notes"):
            make_plan(setup.project)

    def test_empty_lazy_notes(self) -> None:
        setup = self.setup()
        setup.release.notes = lazy(lambda: "  \n")
        with self.assertRaisesRegex(ConfigurationError, r"release\.Release\.notes"):
            make_plan(setup.project)

    def test_lazy_tag_and_title_are_checked_when_resolved(self) -> None:
        setup = self.setup()
        setup.release.tag = lazy(lambda: "bad tag")
        with self.assertRaisesRegex(ConfigurationError, r"release\.Release\.tag"):
            make_plan(setup.project)
        setup.release.tag = None
        setup.release.title = lazy(lambda: "two\nlines")
        with self.assertRaisesRegex(ConfigurationError, r"release\.Release\.title"):
            make_plan(setup.project)

    def test_lazy_wrong_types(self) -> None:
        setup = self.setup()
        setup.release.title = lazy(lambda: 3)  # pyright: ignore[reportAttributeAccessIssue, reportArgumentType]
        with self.assertRaisesRegex(ConfigurationError, "title: must resolve to a string"):
            make_plan(setup.project)
        setup.release.title = None
        setup.release.versions = [lazy(lambda: "1.0.0")]  # pyright: ignore[reportAttributeAccessIssue, reportArgumentType]
        with self.assertRaisesRegex(ConfigurationError, "versions"):
            make_plan(setup.project)
        setup.release.versions = []
        setup.release.outputs = {"a": lazy(lambda: 3)}  # pyright: ignore[reportAttributeAccessIssue, reportArgumentType]
        with self.assertRaisesRegex(ConfigurationError, "outputs"):
            make_plan(setup.project)

    def test_extension_must_be_complete(self) -> None:
        setup = self.setup()
        setup.extension.name = None
        with self.assertRaisesRegex(ConfigurationError, "required fields not set"):
            make_plan(setup.project)

    def test_toolchain_must_be_complete(self) -> None:
        setup = self.setup()
        setup.toolchain.blender = None
        with self.assertRaisesRegex(ConfigurationError, "required fields not set"):
            make_plan(setup.project)

    def test_blender_pin_below_min(self) -> None:
        setup = self.setup()
        setup.extension.blender_version_min = "5.3.0"
        with self.assertRaisesRegex(BuildError, r"5\.2\.2 is older than blender_version_min 5\.3\.0"):
            make_plan(setup.project)

    def test_blender_pin_equal_to_min_and_numeric_compare(self) -> None:
        setup = self.setup()
        setup.extension.blender_version_min = "5.2.2"
        make_plan(setup.project)
        setup.toolchain.blender = "5.10.0"
        make_plan(setup.project)

    def test_blender_pin_at_or_above_max(self) -> None:
        setup = self.setup()
        setup.extension.blender_version_max = "5.2.2"
        with self.assertRaisesRegex(BuildError, r"5\.2\.2 is not below blender_version_max 5\.2\.2"):
            make_plan(setup.project)
        setup.extension.blender_version_max = "5.2.1"
        with self.assertRaisesRegex(BuildError, "not below blender_version_max"):
            make_plan(setup.project)
        setup.extension.blender_version_max = "5.2.3"
        make_plan(setup.project)

    def test_package_path_and_package_name(self) -> None:
        setup = self.setup()
        root = setup.root
        self.assertEqual(
            package_path(root, setup.toolchain, setup.extension),
            root.resolve() / "dist" / "sample_extension-1.2.3.zip",
        )
        setup.toolchain.output_dir = "out/zips"
        setup.toolchain.package_name = lazy(lambda: "mine.zip")
        self.assertEqual(
            package_path(root, setup.toolchain, setup.extension), root.resolve() / "out" / "zips" / "mine.zip"
        )
        setup.toolchain.package_name = lazy(lambda: "a/b.zip")
        with self.assertRaisesRegex(ConfigurationError, "package_name"):
            package_path(root, setup.toolchain, setup.extension)
        self.assertEqual(make_plan(self.setup().project).package, "dist/sample_extension-1.2.3.zip")

    def test_package_path_must_stay_inside(self) -> None:
        setup = self.setup()
        if not hasattr(os, "symlink"):
            self.skipTest("needs symlinks")
        with tempfile.TemporaryDirectory() as other:
            try:
                os.symlink(other, setup.root / "linked", target_is_directory=True)
            except OSError:
                self.skipTest("cannot create symlinks here")
            setup.toolchain.output_dir = "linked"
            with self.assertRaisesRegex(ConfigurationError, "must resolve inside the project"):
                make_plan(setup.project)


class ArtifactTests(ReleaseCase):
    def test_artifacts_listed_as_posix_paths(self) -> None:
        setup = self.setup()
        setup.write("src/lib/x.blend")
        setup.write("y.blend")
        setup.release.artifacts += ["src/lib/x.blend", "./y.blend"]
        self.assertEqual(make_plan(setup.project).artifacts, ("src/lib/x.blend", "y.blend"))

    def test_missing_artifact(self) -> None:
        setup = self.setup()
        setup.release.artifacts = ["nope.blend"]
        with self.assertRaisesRegex(ReleaseError, "'nope.blend' is not a file"):
            make_plan(setup.project)

    def test_directory_artifact(self) -> None:
        setup = self.setup()
        (setup.root / "folder").mkdir()
        setup.release.artifacts = ["folder"]
        with self.assertRaisesRegex(ReleaseError, "'folder' is not a file"):
            make_plan(setup.project)

    def test_lazy_artifact_resolves_at_plan_time(self) -> None:
        setup = self.setup()
        setup.write("late.blend")
        chosen = "early.blend"
        setup.release.artifacts.append(lazy(lambda: chosen))
        chosen = "late.blend"
        self.assertEqual(make_plan(setup.project).artifacts, ("late.blend",))

    def test_lazy_artifact_must_resolve_to_a_safe_path(self) -> None:
        for bad in (None, 3, "../x", "/abs/x", ""):
            with self.subTest(bad=bad):
                setup = self.setup()
                setup.release.artifacts.append(lazy(lambda: bad))  # pyright: ignore[reportArgumentType, reportUnknownLambdaType]
                with self.assertRaisesRegex(ConfigurationError, "release.Release.artifacts"):
                    make_plan(setup.project)

    def test_lazy_artifact_none_is_not_skipped(self) -> None:
        setup = self.setup()
        setup.release.artifacts.append(lazy(lambda: None))  # pyright: ignore[reportArgumentType]
        with self.assertRaisesRegex(ConfigurationError, "must resolve to strings"):
            make_plan(setup.project)

    def test_lazy_artifact_is_checked_like_a_string(self) -> None:
        setup = self.setup()
        setup.release.artifacts.append(lazy(lambda: "nope.blend"))
        with self.assertRaisesRegex(ReleaseError, "'nope.blend' is not a file"):
            make_plan(setup.project)
        setup.write("a/x.blend")
        setup.write("b/x.blend")
        setup.release.artifacts = ["a/x.blend", lazy(lambda: "b/x.blend")]
        with self.assertRaisesRegex(ReleaseError, "share the file name 'x.blend'"):
            make_plan(setup.project)
        setup.write("elsewhere/sample_extension-1.2.3.zip")
        setup.release.artifacts = [lazy(lambda: "elsewhere/sample_extension-1.2.3.zip")]
        with self.assertRaisesRegex(ReleaseError, "share the file name"):
            make_plan(setup.project)

    def test_setter_rejects_non_path_items(self) -> None:
        setup = self.setup()
        with self.assertRaisesRegex(ConfigurationError, "paths or lazy paths"):
            setup.release.artifacts = ["a.blend", 3]  # pyright: ignore[reportAttributeAccessIssue, reportArgumentType]

    def test_setter_rejects_parent_and_absolute(self) -> None:
        setup = self.setup()
        with self.assertRaisesRegex(ConfigurationError, "release.Release.artifacts"):
            setup.release.artifacts = ["../x"]
        with self.assertRaisesRegex(ConfigurationError, "release.Release.artifacts"):
            setup.release.artifacts = [str(setup.root / "x")]

    @unittest.skipUnless(hasattr(os, "symlink"), "needs symlinks")
    def test_symlink_outside_the_project(self) -> None:
        setup = self.setup()
        with tempfile.TemporaryDirectory() as other:
            (Path(other) / "x.blend").write_text("x", encoding="utf-8")
            try:
                os.symlink(Path(other) / "x.blend", setup.root / "x.blend")
            except OSError:
                self.skipTest("cannot create symlinks here")
            setup.release.artifacts = ["x.blend"]
            with self.assertRaisesRegex(ReleaseError, "must resolve inside the project"):
                make_plan(setup.project)

    def test_duplicate_file_names(self) -> None:
        setup = self.setup()
        setup.write("a/x.blend")
        setup.write("b/x.blend")
        setup.release.artifacts = ["a/x.blend", "b/x.blend"]
        with self.assertRaisesRegex(ReleaseError, r"'b/x.blend' and 'a/x.blend' share the file name 'x.blend'"):
            make_plan(setup.project)

    def test_clash_with_the_package_name(self) -> None:
        setup = self.setup()
        setup.write("elsewhere/sample_extension-1.2.3.zip")
        setup.release.artifacts = ["elsewhere/sample_extension-1.2.3.zip"]
        with self.assertRaisesRegex(
            ReleaseError,
            r"'elsewhere/sample_extension-1.2.3.zip' and 'dist/sample_extension-1.2.3.zip' share the file name",
        ):
            make_plan(setup.project)

    def test_artifact_inside_dist_may_be_the_package_itself_only_once(self) -> None:
        setup = self.setup()
        setup.write("dist/other.zip")
        setup.release.artifacts = ["dist/other.zip"]
        self.assertEqual(make_plan(setup.project).artifacts, ("dist/other.zip",))


class PlanJsonTests(ReleaseCase):
    GOLDEN = (
        "{\n"
        '  "schema": 1,\n'
        '  "id": "sample_extension",\n'
        '  "name": "Sample Extension",\n'
        '  "version": "1.2.3-rc.1",\n'
        '  "tag": "v1.2.3-rc.1",\n'
        '  "title": "Sample Extension 1.2.3 RC1",\n'
        '  "prerelease": true,\n'
        '  "blender_version": "5.2.2",\n'
        '  "package": "dist/sample_extension-1.2.3-rc.1.zip",\n'
        '  "artifacts": [\n'
        '    "src/lib/x.blend"\n'
        "  ],\n"
        '  "notes": "### Added\\n\\n- café\\n",\n'
        '  "outputs": {\n'
        '    "rig_version": "7.5.0"\n'
        "  }\n"
        "}\n"
    )

    def plan(self) -> ReleasePlan:
        return ReleasePlan(
            id="sample_extension",
            name="Sample Extension",
            version="1.2.3-rc.1",
            tag="v1.2.3-rc.1",
            title="Sample Extension 1.2.3 RC1",
            prerelease=True,
            blender_version="5.2.2",
            package="dist/sample_extension-1.2.3-rc.1.zip",
            artifacts=("src/lib/x.blend",),
            notes="### Added\n\n- café\n",
            outputs={"rig_version": "7.5.0"},
        )

    def test_golden_text(self) -> None:
        self.assertEqual(self.plan().to_json(), self.GOLDEN)

    def test_round_trip(self) -> None:
        self.assertEqual(load_plan(self.GOLDEN), self.plan())
        self.assertEqual(load_plan(self.plan().to_json()).to_json(), self.GOLDEN)

    def test_made_plan_matches_the_schema(self) -> None:
        setup = self.setup(version="1.2.3-rc.1")
        setup.write("src/lib/x.blend")
        setup.release.artifacts = ["src/lib/x.blend"]
        setup.release.notes = "### Added\n\n- café\n"
        setup.release.outputs = {"rig_version": "7.5.0"}
        self.assertEqual(make_plan(setup.project).to_json(), self.GOLDEN)

    def test_malformed(self) -> None:
        good = json.loads(self.GOLDEN)

        def without(key: str) -> str:
            return json.dumps({k: v for k, v in good.items() if k != key})

        cases = [
            "not json",
            "[]",
            "{}",
            json.dumps({**good, "schema": 2}),
            json.dumps({**good, "schema": True}),
            json.dumps({**good, "extra": 1}),
            without("notes"),
            json.dumps({**good, "prerelease": "yes"}),
            json.dumps({**good, "tag": 3}),
            json.dumps({**good, "artifacts": "x"}),
            json.dumps({**good, "artifacts": [1]}),
            json.dumps({**good, "outputs": []}),
            json.dumps({**good, "outputs": {"a": 1}}),
        ]
        for text in cases:
            with self.subTest(text=text[:40]), self.assertRaisesRegex(ReleaseError, "malformed release plan"):
                load_plan(text)

    def test_ci_outputs_order(self) -> None:
        self.assertEqual(
            self.plan().ci_outputs(),
            [
                ("id", "sample_extension"),
                ("name", "Sample Extension"),
                ("version", "1.2.3-rc.1"),
                ("tag", "v1.2.3-rc.1"),
                ("title", "Sample Extension 1.2.3 RC1"),
                ("package", "sample_extension-1.2.3-rc.1.zip"),
                ("prerelease", "true"),
                ("blender_version", "5.2.2"),
                ("rig_version", "7.5.0"),
            ],
        )


class TaskTests(ReleaseCase):
    def test_apply_registers_the_task_and_env_key(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            project = Project(Path(folder) / "build.py", environ={}, platform="linux")
            project.apply(Release)
            task = project.tasks.get("release-plan")
            self.assertEqual(task.depends_on, ())
            self.assertEqual([option.name for option in task.options], ["github-output", "dry-run"])
            self.assertTrue(task.description)
            self.assertIn("git-check", [t.name for t in project.tasks])
            self.assertIn("build", [t.name for t in project.tasks])
            out = io.StringIO()
            with redirect_stdout(out):
                project.run("env")
            self.assertIn("GITHUB_OUTPUT", out.getvalue())

    def test_writes_the_plan_and_prints(self) -> None:
        setup = self.setup()
        out, err = setup.run()
        written = (setup.root / "dist" / "release-plan.json").read_bytes()
        self.assertEqual(written, make_plan(setup.project).to_json().encode("utf-8"))
        self.assertTrue(written.endswith(b"\n"))
        self.assertEqual(
            out.splitlines(),
            [
                "wrote dist/release-plan.json",
                "Sample Extension 1.2.3 -> tag v1.2.3, package sample_extension-1.2.3.zip",
                "pre-release: no",
            ],
        )
        self.assertEqual(err, "")

    def test_output_dir_setting(self) -> None:
        setup = self.setup()
        setup.toolchain.output_dir = "out/plans"
        out, _ = setup.run()
        self.assertTrue((setup.root / "out" / "plans" / "release-plan.json").is_file())
        self.assertIn("wrote out/plans/release-plan.json", out)

    def test_git_checks_get_the_resolved_tag(self) -> None:
        setup = self.setup()
        setup.release.tag = lazy(lambda: "resolved-tag")
        setup.run()
        self.assertEqual(
            setup.vcs.calls, ["branch", "status", "local resolved-tag", "remote origin resolved-tag"]
        )

    def test_prerelease_printed(self) -> None:
        setup = self.setup(version="1.0.0-rc.1")
        out, _ = setup.run()
        self.assertIn("pre-release: yes", out)

    def test_non_git_errors_come_before_git_checks(self) -> None:
        setup = self.setup()
        setup.release.notes = None
        cause = setup.fails()
        self.assertIsInstance(cause, ConfigurationError)
        self.assertEqual(setup.vcs.calls, [])

    def test_each_git_failure_fails_the_task(self) -> None:
        cases = [
            (FakeVcs(branch="dev"), "releases are made from"),
            (FakeVcs(status=["?? x"]), "not clean"),
            (FakeVcs(local={"v1.2.3"}), "already exists locally"),
            (FakeVcs(remote={"v1.2.3"}), "already exists on remote"),
        ]
        for vcs, text in cases:
            with self.subTest(text=text):
                setup = self.setup(vcs=vcs)
                cause = setup.fails()
                self.assertIsInstance(cause, GitError)
                self.assertIn(text, str(cause))
                self.assertFalse((setup.root / "dist").exists())

    def test_dry_run_turns_git_failures_into_warnings(self) -> None:
        setup = self.setup(vcs=FakeVcs(branch="dev", status=["?? x"], local={"v1.2.3"}))
        out, err = setup.run("--dry-run")
        self.assertEqual(
            err.splitlines()[:3],
            [
                "warning: on branch 'dev', but releases are made from 'main'",
                "warning: the working tree is not clean: x",
                "warning: tag 'v1.2.3' already exists locally",
            ],
        )
        self.assertEqual(out, make_plan(setup.project).to_json())
        self.assertFalse((setup.root / "dist").exists())

    def test_dry_run_without_problems(self) -> None:
        setup = self.setup()
        out, err = setup.run("--dry-run")
        self.assertEqual(json.loads(out)["tag"], "v1.2.3")
        self.assertEqual(err, "")

    def test_dry_run_still_fails_for_other_errors(self) -> None:
        setup = self.setup()
        setup.release.notes = None
        self.assertIsInstance(setup.fails("--dry-run"), ConfigurationError)
        setup = self.setup()
        setup.release.artifacts = ["missing"]
        self.assertIsInstance(setup.fails("--dry-run"), ReleaseError)

    def test_dry_run_still_rejects_an_invalid_tag(self) -> None:
        setup = self.setup()
        setup.release.tag = lazy(lambda: "bad tag")
        self.assertIsInstance(setup.fails("--dry-run"), ConfigurationError)
        self.assertEqual(setup.vcs.calls, [])

    def test_dry_run_catches_only_git_errors(self) -> None:
        setup = self.setup()

        def boom() -> list[str]:
            raise OSError("disk")

        setup.vcs.status = boom  # pyright: ignore[reportAttributeAccessIssue]
        with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
            with self.assertRaises(OSError):
                setup.project.run("release-plan", options={"release-plan": ["dry-run"]})

    def test_dry_run_wins_over_github_output(self) -> None:
        with tempfile.TemporaryDirectory() as other:
            target = Path(other) / "out.txt"
            setup = self.setup(environ={"GITHUB_OUTPUT": str(target)})
            out, err = setup.run("--dry-run", "--github-output")
            self.assertIn("ignoring --github-output", err)
            self.assertEqual(out, make_plan(setup.project).to_json())
            self.assertFalse(target.exists())
            self.assertFalse((setup.root / "dist").exists())

    def test_github_output_lines_are_appended(self) -> None:
        with tempfile.TemporaryDirectory() as other:
            target = Path(other) / "out.txt"
            target.write_text("earlier=1\n", encoding="utf-8")
            setup = self.setup(environ={"GITHUB_OUTPUT": str(target)}, version="1.2.3-rc.1")
            setup.release.title = "Café release"
            setup.release.outputs = {"rig_version": "7.5.0", "extra": lazy(lambda: "z")}
            setup.run("--github-output")
            self.assertEqual(
                target.read_bytes().decode("utf-8"),
                "earlier=1\n"
                "id=sample_extension\n"
                "name=Sample Extension\n"
                "version=1.2.3-rc.1\n"
                "tag=v1.2.3-rc.1\n"
                "title=Café release\n"
                "package=sample_extension-1.2.3-rc.1.zip\n"
                "prerelease=true\n"
                "blender_version=5.2.2\n"
                "rig_version=7.5.0\n"
                "extra=z\n",
            )
            self.assertNotIn("blender_series", target.read_text(encoding="utf-8"))
            self.assertNotIn("blender_sha256", target.read_text(encoding="utf-8"))

    def test_github_output_prerelease_false(self) -> None:
        with tempfile.TemporaryDirectory() as other:
            target = Path(other) / "out.txt"
            setup = self.setup(environ={"GITHUB_OUTPUT": str(target)})
            setup.run("--github-output")
            self.assertIn("prerelease=false\n", target.read_text(encoding="utf-8"))

    def test_github_output_unset_or_empty(self) -> None:
        for environ in ({}, {"GITHUB_OUTPUT": ""}):
            with self.subTest(environ=environ):
                setup = self.setup(environ=environ)
                cause = setup.fails("--github-output")
                self.assertIsInstance(cause, ReleaseError)
                self.assertIn("GITHUB_OUTPUT", str(cause))
                self.assertFalse((setup.root / "dist").exists())

    def test_newline_in_an_output_value(self) -> None:
        with tempfile.TemporaryDirectory() as other:
            target = Path(other) / "out.txt"
            setup = self.setup(environ={"GITHUB_OUTPUT": str(target)})
            setup.release.outputs = {"rig_version": lazy(lambda: "7\n8=9")}
            cause = setup.fails("--github-output")
            self.assertIsInstance(cause, ReleaseError)
            self.assertIn("'rig_version'", str(cause))
            self.assertNotIn("7", str(cause).replace("rig_version", ""))
            self.assertFalse(target.exists())
            setup.release.outputs = {"rig_version": "7\r8"}
            self.assertIsInstance(setup.fails("--github-output"), ReleaseError)

    def test_newline_in_a_built_in_value(self) -> None:
        setup = self.setup()
        setup.extension.name = "Two\nLines"
        setup.release.title = "A title"
        cause = setup.fails()
        self.assertIsInstance(cause, ReleaseError)
        self.assertIn("'name'", str(cause))

    def test_unwritable_output_dir(self) -> None:
        setup = self.setup()
        setup.write("dist")  # a file where the folder should be
        cause = setup.fails()
        self.assertIsInstance(cause, ReleaseError)
        self.assertIn("cannot write dist/release-plan.json", str(cause))


class SecretTests(ReleaseCase):
    def setup_with_secret(self) -> tuple[Setup, object]:
        setup = self.setup(environ={"RELEASE_TOKEN": SENTINEL})
        return setup, setup.project.secret("RELEASE_TOKEN")

    def assert_clean(self, setup: Setup, cause: SedrixError, out: str, err: str) -> None:
        self.assertIsInstance(cause, SecretLeakError)
        self.assertNotIn(SENTINEL, str(cause))
        self.assertIn("RELEASE_TOKEN", str(cause))
        self.assertNotIn(SENTINEL, out + err)
        for path in setup.root.rglob("*"):
            if path.is_file():
                self.assertNotIn(SENTINEL, path.read_text(encoding="utf-8"))
        self.assertFalse((setup.root / "dist").exists())

    def run_failing(self, setup: Setup, *flags: str) -> None:
        out, err = io.StringIO(), io.StringIO()
        options = {"release-plan": [flag.removeprefix("--") for flag in flags]} if flags else None
        with redirect_stdout(out), redirect_stderr(err):
            with self.assertRaises(TaskFailedError) as caught:
                setup.project.run("release-plan", options=options)
        self.assertNotIn(SENTINEL, str(caught.exception))
        self.assert_clean(setup, caught.exception.cause, out.getvalue(), err.getvalue())

    def test_secret_in_outputs_is_refused_when_set(self) -> None:
        setup, secret = self.setup_with_secret()
        with self.assertRaises(SecretLeakError) as caught:
            setup.release.outputs = {"token": secret}  # pyright: ignore[reportAttributeAccessIssue]
        self.assertNotIn(SENTINEL, str(caught.exception))

    def test_secret_in_versions_is_refused_when_set(self) -> None:
        setup, secret = self.setup_with_secret()
        with self.assertRaises(SecretLeakError):
            setup.release.versions = [secret]  # pyright: ignore[reportAttributeAccessIssue]

    def test_secret_in_artifacts_is_refused_when_set(self) -> None:
        setup, secret = self.setup_with_secret()
        with self.assertRaises(SecretLeakError) as caught:
            setup.release.artifacts = [secret]  # pyright: ignore[reportAttributeAccessIssue]
        self.assertNotIn(SENTINEL, str(caught.exception))
        self.assertNotIn(SENTINEL, repr(caught.exception))

    def test_secret_from_an_artifact_lazy(self) -> None:
        setup, secret = self.setup_with_secret()
        setup.release.artifacts.append(lazy(lambda: secret))  # pyright: ignore[reportArgumentType, reportUnknownLambdaType]
        with self.assertRaises(SecretLeakError) as caught:
            make_plan(setup.project)
        self.assertNotIn(SENTINEL, str(caught.exception))
        self.assertNotIn(SENTINEL, repr(caught.exception))
        self.run_failing(setup)

    def test_secret_edited_into_outputs_in_place(self) -> None:
        setup, secret = self.setup_with_secret()
        setup.release.outputs["token"] = secret  # pyright: ignore[reportArgumentType]
        self.run_failing(setup)
        setup.release.outputs.clear()
        setup.release.artifacts.append(secret)  # pyright: ignore[reportArgumentType]
        self.run_failing(setup)

    def test_secret_from_a_title_lazy(self) -> None:
        setup, secret = self.setup_with_secret()
        setup.release.title = lazy(lambda: secret)  # pyright: ignore[reportAttributeAccessIssue, reportArgumentType, reportUnknownLambdaType]
        self.run_failing(setup)
        self.run_failing(setup, "--dry-run")

    def test_secret_from_other_lazies(self) -> None:
        setup, secret = self.setup_with_secret()
        setup.release.notes = lazy(lambda: secret)  # pyright: ignore[reportAttributeAccessIssue, reportArgumentType, reportUnknownLambdaType]
        self.run_failing(setup)
        setup.release.notes = NOTES
        setup.release.outputs = {"x": lazy(lambda: secret)}  # pyright: ignore[reportAttributeAccessIssue, reportArgumentType, reportUnknownLambdaType]
        self.run_failing(setup)


if __name__ == "__main__":
    unittest.main()
