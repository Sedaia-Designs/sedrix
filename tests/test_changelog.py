"""Tests for the changelog plugin: section matching, release notes and the `changelog` task."""

import io
import os
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

from sedaia_build import Project, Version, lazy
from sedaia_build.errors import ChangelogError, ConfigurationError, TaskFailedError
from sedaia_build.plugins import changelog
from sedaia_build.plugins.changelog import (
    Changelog,
    FileChangelogReader,
    Section,
    render_notes,
    section,
)

CHANGELOG = """# Changelog

## SACR rig

## R7.5.0

- Rig change.

## R7.4.1

- Old rig change.

## Blender extension

## [1.2.0] - 2026-11-08

### Added

- New thing.

## [1.1.0] - 2026-01-01

- Old thing.
"""

RIG = "## R{version}"
EXTENSION = "## [{version}]"


class FakeReader:
    def __init__(self, text: str | None) -> None:
        self.text = text
        self.reads: list[Path] = []

    def read(self, path: Path) -> str | None:
        self.reads.append(path)
        return self.text


def notes_for(text: str, heading: str, version: str, name: str = "CHANGELOG.md") -> str:
    return render_notes(text, [Section(heading, Version(version))], name)


class SectionTests(unittest.TestCase):
    def test_returns_only_the_version_section(self) -> None:
        self.assertEqual(notes_for(CHANGELOG, EXTENSION, "1.2.0"), "### Added\n\n- New thing.\n")

    def test_rig_heading(self) -> None:
        self.assertEqual(notes_for(CHANGELOG, RIG, "7.4.1"), "- Old rig change.\n")

    def test_exact_prerelease_section_wins(self) -> None:
        text = "## [2.0.0-beta.1]\n\n- Beta.\n\n## [2.0.0]\n\n- Final.\n"
        self.assertEqual(notes_for(text, EXTENSION, "2.0.0-beta.1"), "- Beta.\n")

    def test_does_not_match_a_longer_version(self) -> None:
        self.assertIsNone(section(CHANGELOG, "## [1.2]"))
        with self.assertRaisesRegex(ChangelogError, r"no '## \[1.2\]' section"):
            render_notes(CHANGELOG, [Section("## [1.2]")])

    def test_rejects_empty_section(self) -> None:
        text = "## [3.0.0]\n\n## [2.0.0]\n- Old.\n"
        with self.assertRaisesRegex(ChangelogError, r"CHANGELOG.md section '## \[3.0.0\]' is empty"):
            notes_for(text, EXTENSION, "3.0.0")

    def test_text_after_the_heading_is_allowed(self) -> None:
        self.assertEqual(section("## A - 2026\n\nBody\n", "## A"), "Body")
        self.assertIsNone(section("## AB\n\nBody\n", "## A"))

    def test_second_level_section_stops_at_the_next_one(self) -> None:
        text = "## A\n\none\n\n## B\n\ntwo\n"
        self.assertEqual(section(text, "## A"), "one")

    def test_third_level_section_stops_at_a_third_or_higher_level_heading(self) -> None:
        text = "### A\n\none\n\n#### Deeper\n\nkept\n\n### B\n\ntwo\n"
        self.assertEqual(section(text, "### A"), "one\n\n#### Deeper\n\nkept")
        text = "### A\n\none\n\n## Up\n\ntwo\n"
        self.assertEqual(section(text, "### A"), "one")

    def test_first_level_section_runs_past_second_level_headings(self) -> None:
        text = "# A\n\none\n\n## Sub\n\nsub\n\n# B\n"
        self.assertEqual(section(text, "# A"), "one\n\n## Sub\n\nsub")

    def test_hash_without_a_space_is_not_a_heading(self) -> None:
        text = "## A\n\none\n#tag\n##tag\n"
        self.assertEqual(section(text, "## A"), "one\n#tag\n##tag")

    def test_heading_without_a_version_placeholder(self) -> None:
        text = "## Unreleased\n\n- Soon.\n\n## [1.0.0]\n\n- Done.\n"
        self.assertEqual(render_notes(text, [Section("## Unreleased")]), "- Soon.\n")

    def test_other_braces_in_a_heading_are_left_alone(self) -> None:
        text = "## {Fancy} [1.0.0]\n\n- Done.\n"
        self.assertEqual(notes_for(text, "## {Fancy} [{version}]", "1.0.0"), "- Done.\n")

    def test_prerelease_falls_back_to_the_final_version(self) -> None:
        self.assertEqual(notes_for(CHANGELOG, EXTENSION, "1.2.0-beta.1"), "### Added\n\n- New thing.\n")

    def test_missing_in_both_names_every_heading_tried(self) -> None:
        with self.assertRaisesRegex(
            ChangelogError,
            r"CHANGELOG.md has no '## \[9.0.0-rc.1\]' or '## \[9.0.0\]' section",
        ):
            notes_for(CHANGELOG, EXTENSION, "9.0.0-rc.1")

    def test_missing_final_version_names_one_heading(self) -> None:
        with self.assertRaisesRegex(ChangelogError, "has no '## R7.6.0' section"):
            notes_for(CHANGELOG, RIG, "7.6.0")

    def test_empty_prerelease_section_does_not_fall_back(self) -> None:
        text = "## [2.0.0-rc.1]\n\n## [2.0.0]\n\n- Final.\n"
        with self.assertRaisesRegex(ChangelogError, r"section '## \[2.0.0-rc.1\]' is empty"):
            notes_for(text, EXTENSION, "2.0.0-rc.1")


class SectionConfigurationTests(unittest.TestCase):
    def test_heading_must_start_with_hashes_and_a_space(self) -> None:
        for bad in ("", "Unreleased", "#Unreleased", "## ", "##", " ## A", "## A\nB"):
            with self.assertRaises(ConfigurationError, msg=repr(bad)):
                Section(bad)
        for good in ("# A", "## A", "###### A", "## [{version}] - date"):
            Section(good, Version("1.0.0") if "{version}" in good else None)

    def test_placeholder_requires_a_version(self) -> None:
        with self.assertRaisesRegex(ConfigurationError, "version: required"):
            Section(EXTENSION)

    def test_version_requires_a_placeholder(self) -> None:
        with self.assertRaisesRegex(ConfigurationError, "has no {version} to fill"):
            Section("## Unreleased", Version("1.0.0"))

    def test_version_and_title_types(self) -> None:
        with self.assertRaisesRegex(ConfigurationError, "version: must be a Version"):
            Section(EXTENSION, "1.0.0")  # pyright: ignore[reportArgumentType]
        with self.assertRaisesRegex(ConfigurationError, "title: must be a string"):
            Section("## A", title=5)  # pyright: ignore[reportArgumentType]

    def test_lazy_version_resolving_to_a_string_fails_on_get(self) -> None:
        entry = Section(EXTENSION, lazy(lambda: "1.0.0"))  # pyright: ignore[reportArgumentType]
        with self.assertRaisesRegex(ConfigurationError, "must resolve to a Version"):
            render_notes(CHANGELOG, [entry])

    def test_lazy_title_resolving_to_a_number_fails_on_get(self) -> None:
        entry = Section(EXTENSION, Version("1.2.0"), title=lazy(lambda: 3))  # pyright: ignore[reportArgumentType]
        with self.assertRaisesRegex(ConfigurationError, "must resolve to a string"):
            render_notes(CHANGELOG, [entry])


class RenderNotesTests(unittest.TestCase):
    def sections(self) -> list[Section]:
        return [
            Section(RIG, Version("7.5.0"), title="Rig 7.5.0"),
            Section(EXTENSION, Version("1.2.0"), title="My Addon 1.2.0"),
        ]

    def test_notes_combine_titled_sections(self) -> None:
        self.assertEqual(
            render_notes(CHANGELOG, self.sections()),
            "## Rig 7.5.0\n\n- Rig change.\n\n## My Addon 1.2.0\n\n### Added\n\n- New thing.\n",
        )

    def test_bodies_without_titles_join_the_same_way(self) -> None:
        sections = [Section(RIG, Version("7.5.0")), Section(EXTENSION, Version("1.2.0"))]
        self.assertEqual(
            render_notes(CHANGELOG, sections), "- Rig change.\n\n### Added\n\n- New thing.\n"
        )

    def test_prerelease_notes_fall_back_to_final_sections(self) -> None:
        sections = [
            Section(RIG, Version("7.5.0-rc.4"), title="Rig 7.5.0 RC4"),
            Section(EXTENSION, Version("1.2.0-beta.1"), title="My Addon 1.2.0 Beta 1"),
        ]
        notes = render_notes(CHANGELOG, sections)
        self.assertIn("## Rig 7.5.0 RC4\n\n- Rig change.", notes)
        self.assertIn("## My Addon 1.2.0 Beta 1\n\n### Added", notes)

    def test_rejects_missing_rig_section(self) -> None:
        sections = [Section(RIG, Version("7.6.0")), Section(EXTENSION, Version("1.2.0"))]
        with self.assertRaisesRegex(ChangelogError, "## R7.6.0"):
            render_notes(CHANGELOG, sections)

    def test_error_names_the_changelog(self) -> None:
        with self.assertRaisesRegex(ChangelogError, "^docs/NOTES.md has no"):
            render_notes("", [Section("## A")], "docs/NOTES.md")

    def test_versions_and_titles_resolve_only_when_rendered(self) -> None:
        calls: list[str] = []

        def version() -> Version:
            calls.append("version")
            return Version("1.2.0")

        def title() -> str:
            calls.append("title")
            return "My Addon 1.2.0"

        sections = [Section(EXTENSION, lazy(version), title=lazy(title))]
        self.assertEqual(calls, [])
        self.assertEqual(
            render_notes(CHANGELOG, sections), "## My Addon 1.2.0\n\n### Added\n\n- New thing.\n"
        )
        self.assertEqual(sorted(calls), ["title", "version"])


class ChangelogConfigurationTests(unittest.TestCase):
    def test_defaults(self) -> None:
        config = Changelog()
        self.assertEqual(config.path, "CHANGELOG.md")
        self.assertEqual(config.sections, [])

    def test_path_must_be_relative_and_inside(self) -> None:
        for bad in ("", "  ", "/etc/passwd", "../CHANGELOG.md", "a/../../b.md", "..\\x.md", 5):
            with self.assertRaises(ConfigurationError, msg=repr(bad)) as caught:
                Changelog().path = bad  # pyright: ignore[reportAttributeAccessIssue]
            self.assertIn("changelog.Changelog.path", str(caught.exception))
        config = Changelog()
        config.path = "docs/NOTES.md"
        self.assertEqual(config.path, "docs/NOTES.md")

    def test_sections_must_be_sections(self) -> None:
        with self.assertRaisesRegex(ConfigurationError, "changelog.Changelog.sections"):
            Changelog().sections = ["## A"]  # pyright: ignore[reportAttributeAccessIssue]
        config = Changelog()
        config.sections.append("## A")  # pyright: ignore[reportArgumentType]
        with self.assertRaises(ConfigurationError):
            config.validate_all()


class ProjectCase(unittest.TestCase):
    def make_project(self, folder: str) -> Project:
        project = Project(Path(folder) / "build.py")
        project.apply(Changelog)
        with project.configure(Changelog) as log:
            log.sections = [
                Section(RIG, Version("7.5.0"), title="Rig 7.5.0"),
                Section(EXTENSION, Version("1.2.0"), title="My Addon 1.2.0"),
            ]
        return project

    def write(self, folder: str, text: str = CHANGELOG, name: str = "CHANGELOG.md") -> None:
        target = Path(folder) / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text, encoding="utf-8")


class NotesTests(ProjectCase):
    def test_reads_the_project_file(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            project = self.make_project(folder)
            self.write(folder)
            self.assertEqual(
                changelog.notes(project).get(),
                "## Rig 7.5.0\n\n- Rig change.\n\n## My Addon 1.2.0\n\n### Added\n\n- New thing.\n",
            )

    def test_does_not_read_at_configure_time(self) -> None:
        reader = FakeReader(CHANGELOG)
        with tempfile.TemporaryDirectory() as folder:
            project = self.make_project(folder)
            value = changelog.notes(project, reader)
            self.assertEqual(reader.reads, [])
            value.get()
            self.assertEqual(reader.reads, [(Path(folder) / "CHANGELOG.md").resolve()])

    def test_configuration_is_read_when_resolved(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            project = Project(Path(folder) / "build.py")
            value = changelog.notes(project, FakeReader(CHANGELOG))
            with project.configure(Changelog) as log:
                log.sections = [Section(RIG, Version("7.4.1"))]
            self.assertEqual(value.get(), "- Old rig change.\n")

    def test_no_sections_is_an_error(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            project = Project(Path(folder) / "build.py")
            with self.assertRaisesRegex(ConfigurationError, "changelog.Changelog.sections"):
                changelog.notes(project, FakeReader(CHANGELOG)).get()

    def test_custom_changelog(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            project = self.make_project(folder)
            self.write(folder, "## R7.5.0\n\n- Rig.\n\n## [1.2.0]\n\n- Custom.\n", "docs/NOTES.md")
            project.config(Changelog).path = "docs/NOTES.md"
            self.assertIn("- Custom.", changelog.notes(project).get())

    def test_rejects_missing_changelog(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            project = self.make_project(folder)
            project.config(Changelog).path = "MISSING.md"
            with self.assertRaisesRegex(ChangelogError, "MISSING.md not found"):
                changelog.notes(project).get()

    def test_a_folder_is_not_found(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            project = self.make_project(folder)
            (Path(folder) / "CHANGELOG.md").mkdir()
            with self.assertRaisesRegex(ChangelogError, "CHANGELOG.md not found"):
                changelog.notes(project).get()

    def test_rejects_invalid_utf8(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            project = self.make_project(folder)
            (Path(folder) / "CHANGELOG.md").write_bytes(b"## R7.5.0\n\xff\n")
            with self.assertRaisesRegex(ChangelogError, "not valid UTF-8"):
                changelog.notes(project).get()

    def test_rejects_changelog_outside_the_project(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            project = self.make_project(folder)
            for bad in ("../CHANGELOG.md", "/etc/hosts"):
                with self.assertRaisesRegex(ConfigurationError, "inside the project"):
                    project.config(Changelog).path = bad

    @unittest.skipUnless(hasattr(os, "symlink"), "needs symlinks")
    def test_rejects_symlink_leading_out_of_the_project(self) -> None:
        with tempfile.TemporaryDirectory() as folder, tempfile.TemporaryDirectory() as other:
            project = self.make_project(folder)
            (Path(other) / "CHANGELOG.md").write_text(CHANGELOG, encoding="utf-8")
            try:
                os.symlink(other, Path(folder) / "linked", target_is_directory=True)
            except OSError:
                self.skipTest("cannot create symlinks here")
            project.config(Changelog).path = "linked/CHANGELOG.md"
            with self.assertRaisesRegex(ConfigurationError, "must resolve inside the project"):
                changelog.notes(project).get()

    def test_file_reader(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            target = Path(folder) / "a.md"
            self.assertIsNone(FileChangelogReader().read(target))
            self.assertIsNone(FileChangelogReader().read(Path(folder)))
            target.write_bytes("café\r\n".encode("utf-8"))
            self.assertEqual(FileChangelogReader().read(target), "café\r\n")


class ChangelogTaskTests(ProjectCase):
    def run_task(self, project: Project) -> str:
        out = io.StringIO()
        with redirect_stdout(out):
            project.run("changelog")
        return out.getvalue()

    def test_apply_registers_the_task(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            project = Project(Path(folder) / "build.py")
            project.apply(Changelog)
            task = project.tasks.get("changelog")
            self.assertEqual(task.options, ())
            self.assertTrue(task.description)

    def test_task_prints_the_notes(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            project = self.make_project(folder)
            self.write(folder)
            out = self.run_task(project)
            self.assertIn(
                "## Rig 7.5.0\n\n- Rig change.\n\n## My Addon 1.2.0\n\n### Added\n\n- New thing.\n",
                out,
            )

    def test_task_fails_naming_a_missing_heading(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            project = self.make_project(folder)
            self.write(folder, "## R7.5.0\n\n- Rig.\n")
            with self.assertRaises(TaskFailedError) as caught:
                self.run_task(project)
            self.assertIsInstance(caught.exception.cause, ChangelogError)
            self.assertIn("has no '## [1.2.0]' section", str(caught.exception))

    def test_task_fails_without_the_file(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            project = self.make_project(folder)
            with self.assertRaises(TaskFailedError) as caught:
                self.run_task(project)
            self.assertIn("CHANGELOG.md not found", str(caught.exception))
