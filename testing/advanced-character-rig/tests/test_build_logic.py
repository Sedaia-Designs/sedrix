"""Blender-free tests for `build_logic.RigRelease`, the rig's part of the release plan.

Run from the repository root with: uv run python -m unittest discover -s tests
"""

import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from build_logic import RigRelease  # noqa: E402
from sedrix import Project, Version, resolve  # noqa: E402
from sedrix.errors import ConfigurationError  # noqa: E402
from sedrix.plugins import blender, release  # noqa: E402

CHANGELOG = """# Changelog

## SACR rig

## R7.5.0

- Rig final change.

## R7.5.0-rc.5

- Rig candidate change.

## Interface

## [4.0.0]

- Extension final change.

## [4.0.0-beta.2]

- Extension beta change.
"""

BLEND = "src/lib/SACR.B7.5.0.blend"


def make_project(
    root: Path, *, rig: str = "7.5.0-rc.5", extension: str = "4.0.0-beta.2"
) -> Project:
    (root / "build.py").write_text("", encoding="utf-8")
    (root / "CHANGELOG.md").write_text(CHANGELOG, encoding="utf-8")
    (root / "src" / "lib").mkdir(parents=True)
    (root / BLEND).write_bytes(b"BLENDER")
    project = Project(root / "build.py")
    project.apply(blender.Toolchain, RigRelease)
    with project.configure(blender.Extension) as ext:
        ext.id = "Sample_Rig_Interface"
        ext.version = Version(extension)
        ext.name = "Sample Rig Interface"
        ext.tagline = "A sample interface"
        ext.maintainer = "Example Maintainer"
        ext.blender_version_min = "5.2.0"
        ext.license = ["SPDX:GPL-3.0-or-later"]
        ext.source_dir = "src"
    with project.configure(blender.Toolchain) as toolchain:
        toolchain.blender = "5.2.2"
    with project.configure(RigRelease) as rig_release:
        rig_release.version = Version(rig)
        rig_release.blend = BLEND
    return project


class RigReleaseTests(unittest.TestCase):
    def plan(self, **versions: str) -> release.ReleasePlan:
        with tempfile.TemporaryDirectory() as folder:
            return release.make_plan(make_project(Path(folder), **versions))

    def test_tag_and_title(self):
        plan = self.plan()
        self.assertEqual(plan.tag, "r7.5.0-rc.5")
        self.assertEqual(plan.title, "SACR 7.5.0 RC5 + Interface 4.0.0 Beta 2")

    def test_final_versions_have_plain_title(self):
        plan = self.plan(rig="7.5.0", extension="4.0.0")
        self.assertEqual(plan.tag, "r7.5.0")
        self.assertEqual(plan.title, "SACR 7.5.0 + Interface 4.0.0")

    def test_prerelease_when_either_or_both_are_prereleases(self):
        self.assertTrue(self.plan(rig="7.5.0-rc.5", extension="4.0.0").prerelease)
        self.assertTrue(self.plan(rig="7.5.0", extension="4.0.0-beta.2").prerelease)
        self.assertTrue(self.plan().prerelease)

    def test_final_when_neither_is_a_prerelease(self):
        self.assertFalse(self.plan(rig="7.5.0", extension="4.0.0").prerelease)

    def test_rig_version_output(self):
        plan = self.plan()
        self.assertEqual(plan.outputs, {"rig_version": "7.5.0-rc.5"})
        self.assertEqual(plan.ci_outputs()[-1], ("rig_version", "7.5.0-rc.5"))

    def test_artifacts_hold_the_blend_file_once(self):
        plan = self.plan()
        self.assertEqual(plan.artifacts, (BLEND,))

    def test_notes_put_the_rig_section_first(self):
        plan = self.plan()
        self.assertEqual(
            plan.notes,
            "## Rig 7.5.0 RC5\n\n- Rig candidate change.\n\n"
            "## Sample Rig Interface 4.0.0 Beta 2\n\n- Extension beta change.\n",
        )

    def test_notes_fall_back_to_final_sections(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            project = make_project(root, rig="7.5.0-rc.9", extension="4.0.0-beta.9")
            plan = release.make_plan(project)
        self.assertIn("- Rig final change.", plan.notes)
        self.assertIn("- Extension final change.", plan.notes)
        self.assertLess(plan.notes.index("Rig final"), plan.notes.index("Extension final"))

    def test_artifact_follows_the_latest_blend(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            project = make_project(root)
            other = "src/lib/Other.blend"
            (root / other).write_bytes(b"BLENDER")
            project.config(RigRelease).blend = other
            self.assertEqual(release.make_plan(project).artifacts, (other,))

    def test_replacing_artifacts_keeps_nothing_stale(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            project = make_project(root)
            other = "src/lib/Other.blend"
            (root / other).write_bytes(b"BLENDER")
            shipped = project.config(release.Release)
            self.assertEqual(len(shipped.artifacts), 1)
            shipped.artifacts = [other]
            self.assertEqual(release.make_plan(project).artifacts, (other,))

    def test_blend_rejects_a_leading_slash(self):
        with tempfile.TemporaryDirectory() as folder:
            project = make_project(Path(folder))
            with self.assertRaises(ConfigurationError):
                project.config(RigRelease).blend = "/src/lib/SACR.B7.5.0.blend"

    def test_lazies_follow_later_changes(self):
        with tempfile.TemporaryDirectory() as folder:
            project = make_project(Path(folder))
            project.config(RigRelease).version = Version("7.6.0")
            self.assertEqual(resolve(project.config(release.Release).tag), "r7.6.0")


if __name__ == "__main__":
    unittest.main()
