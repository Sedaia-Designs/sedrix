"""Tests for the Blender extension plugin: validation, rendering and the manifest task."""

import io
import tempfile
import tomllib
import unittest
from contextlib import redirect_stdout
from pathlib import Path

from sedrix import Project, Version
from sedrix.env import Secret
from sedrix.errors import (
    BuildError,
    ConfigurationError,
    ManifestError,
    SecretLeakError,
    TaskFailedError,
)
from sedrix.plugins import blender
from sedrix.plugins.blender import (
    Extension,
    ExtensionType,
    FileManifestStore,
    Permissions,
    Platform,
    Toolchain,
    check_build_blender,
    register_manifest_task,
    render_manifest,
)

SENTINEL = "SENTINEL-SECRET-1234"
FIXTURE = Path(__file__).parent / "fixtures" / "sample_extension"


def secret_with_sentinel() -> Secret:
    folder = tempfile.gettempdir()
    return Project(Path(folder) / "build.py", environ={"API_TOKEN": SENTINEL}).secret("API_TOKEN")


def make_extension() -> Extension:
    ext = Extension()
    ext.id = "my_addon"
    ext.version = Version("1.0.0")
    ext.name = "My Add-on"
    ext.tagline = "Does a thing"
    ext.maintainer = "Example Maintainer"
    ext.blender_version_min = "4.2.0"
    ext.license = ["SPDX:GPL-3.0-or-later"]
    return ext


class FieldValidationTests(unittest.TestCase):
    def assertRejects(self, field: str, value: object) -> None:
        ext = Extension()
        with self.assertRaises(ConfigurationError) as caught:
            setattr(ext, field, value)
        self.assertIn(f"blender.Extension.{field}", str(caught.exception))

    def assertAccepts(self, field: str, value: object) -> None:
        ext = Extension()
        setattr(ext, field, value)
        self.assertEqual(getattr(ext, field), value)

    def test_id(self) -> None:
        for good in ("a", "my_addon", "Sakura_Rig_GUI_Dev", "a1"):
            self.assertAccepts("id", good)
        for bad in ("", "1abc", "_abc", "abc_", "a-b", "a b", "é", 5):
            self.assertRejects("id", bad)

    def test_version_must_be_a_version_not_a_string(self) -> None:
        self.assertAccepts("version", Version("1.0.0-beta.1"))
        self.assertRejects("version", "1.0.0")

    def test_name_and_maintainer(self) -> None:
        for field in ("name", "maintainer"):
            self.assertAccepts(field, "Someone")
            self.assertRejects(field, "")
            self.assertRejects(field, "   ")
            self.assertRejects(field, 3)

    def test_tagline(self) -> None:
        self.assertAccepts("tagline", "x" * 64)
        self.assertAccepts("tagline", "Rigging and (more) tools")
        for good in ("Ends (like this)", "Ends [like this]", "Ends {like this}", "Café", "Version 2"):
            self.assertAccepts("tagline", good)
        for bad in (
            "",
            "x" * 65,
            "Ends with a dot.",
            "Wow!",
            "Really?",
            "Ends with colon:",
            "Ends with an ellipsis\u2026",
            "Ends with a dash \u2014",
            "Ends with a hyphen-",
            "Ends with a quote'",
            "Trailing space ",
            " Leading space",
            "Control\x07 character",
            "Two\nlines",
        ):
            self.assertRejects("tagline", bad)

    def test_permission_reasons_follow_the_same_rule(self) -> None:
        self.assertAccepts("permissions", Permissions(files="Reads files (maybe)"))
        for bad in ("Reads files.", "Reads files ", "Reads\tfiles"):
            with self.assertRaises(ConfigurationError):
                Permissions().files = bad

    def test_blender_versions(self) -> None:
        for field in ("blender_version_min", "blender_version_max"):
            self.assertAccepts(field, "4.2.0")
            self.assertAccepts(field, "10.0.12")
            for bad in ("4.2", "4.2.0.1", "v4.2.0", "4.2.x", "", 4):
                self.assertRejects(field, bad)
        self.assertAccepts("blender_version_max", None)

    def test_license(self) -> None:
        self.assertAccepts("license", ["SPDX:GPL-3.0-or-later", "SPDX:MIT"])
        for bad in ([], ["GPL-3.0"], ["SPDX:"], "SPDX:MIT", [3]):
            self.assertRejects("license", bad)

    def test_type(self) -> None:
        self.assertEqual(Extension().type, ExtensionType.ADD_ON)
        self.assertAccepts("type", ExtensionType.THEME)
        self.assertRejects("type", "theme")

    def test_website(self) -> None:
        self.assertAccepts("website", "https://example.org/x")
        self.assertAccepts("website", "http://example.org")
        self.assertAccepts("website", None)
        for bad in ("example.org", "ftp://example.org", "https://", "https://a b", ""):
            self.assertRejects("website", bad)

    def test_string_lists(self) -> None:
        for field in ("tags", "copyright"):
            self.assertAccepts(field, ["a", "b"])
            self.assertAccepts(field, [])
            self.assertRejects(field, "a")
            self.assertRejects(field, ["a", 1])

    def test_platforms(self) -> None:
        self.assertAccepts("platforms", [Platform.WINDOWS_X64, Platform.LINUX_X64])
        self.assertRejects("platforms", ["windows-x64"])
        self.assertRejects("platforms", Platform.LINUX_X64)

    def test_source_dir(self) -> None:
        self.assertEqual(Extension().source_dir, ".")
        for good in ("src", "a/b", "./src"):
            self.assertAccepts("source_dir", good)
        for bad in ("", "/abs", "../out", "a/../../b", 3):
            self.assertRejects("source_dir", bad)

    def test_source_dir_is_checked_against_the_root_with_symlinks_resolved(self) -> None:
        with tempfile.TemporaryDirectory() as outer, tempfile.TemporaryDirectory() as inner:
            root = Path(inner).resolve()
            (root / "link").symlink_to(Path(outer), target_is_directory=True)
            ext = make_extension()
            ext.source_dir = "link"
            with self.assertRaisesRegex(ConfigurationError, "source_dir"):
                blender.manifest_path(root, ext)

    def test_permissions_and_build_validate_their_own_fields(self) -> None:
        ext = Extension()
        ext.permissions.network = "Download skin data"
        ext.permissions.files = None
        with self.assertRaisesRegex(ConfigurationError, "blender.Permissions.camera"):
            ext.permissions.camera = "Takes pictures."
        with self.assertRaisesRegex(ConfigurationError, "blender.Permissions.clipboard"):
            ext.permissions.clipboard = ""
        with self.assertRaisesRegex(ConfigurationError, "blender.Build.paths"):
            ext.build.paths = "a"  # type: ignore[assignment]
        self.assertRejects("permissions", "network")
        self.assertRejects("build", {"paths": []})

    def test_defaults_are_unshared_and_valid(self) -> None:
        first, second = Extension(), Extension()
        first.tags.append("a")
        first.permissions.network = "Because"
        first.build.paths.append("a.py")
        self.assertEqual(second.tags, [])
        self.assertIsNone(second.permissions.network)
        self.assertEqual(second.build.paths, [])
        first.validate_all()
        second.validate_all()


class ValidationAtWriteTests(unittest.TestCase):
    def test_required_fields_are_reported_together(self) -> None:
        ext = Extension()
        ext.id = "x"
        with self.assertRaises(ConfigurationError) as caught:
            render_manifest(ext)
        self.assertEqual(
            str(caught.exception),
            "blender.Extension: required fields not set: version, name, tagline, "
            "maintainer, blender_version_min, license",
        )

    def test_in_place_list_edits_are_caught(self) -> None:
        ext = make_extension()
        ext.tags += ["fine"]
        assert ext.license is not None
        ext.license.append("MIT")
        with self.assertRaisesRegex(ConfigurationError, "blender.Extension.license"):
            render_manifest(ext)
        ext = make_extension()
        ext.tags.append(5)  # type: ignore[arg-type]
        with self.assertRaisesRegex(ConfigurationError, "blender.Extension.tags"):
            render_manifest(ext)

    def test_in_place_edit_of_nested_lists_is_caught(self) -> None:
        ext = make_extension()
        ext.build.paths_exclude_pattern.append(7)  # type: ignore[arg-type]
        with self.assertRaisesRegex(ConfigurationError, "blender.Build.paths_exclude_pattern"):
            render_manifest(ext)

    def test_maximum_must_exceed_minimum(self) -> None:
        for high in ("4.2.0", "4.1.9", "3.6.0"):
            ext = make_extension()
            ext.blender_version_max = high
            with self.assertRaisesRegex(ConfigurationError, "must be greater"):
                render_manifest(ext)
        ext = make_extension()
        ext.blender_version_max = "4.10.0"  # numeric, not text, comparison
        self.assertIn('blender_version_max = "4.10.0"', render_manifest(ext))

    def test_paths_and_exclude_pattern_are_exclusive(self) -> None:
        ext = make_extension()
        ext.build.paths = ["a.py"]
        ext.build.paths_exclude_pattern = ["*.pyc"]
        with self.assertRaisesRegex(ConfigurationError, "not both"):
            render_manifest(ext)


class SecretRefusalTests(unittest.TestCase):
    def assertLeakRefused(self, ext: Extension) -> None:
        with self.assertRaises(SecretLeakError) as caught:
            render_manifest(ext)
        self.assertNotIn(SENTINEL, str(caught.exception))
        self.assertNotIn(SENTINEL, repr(caught.exception))

    def test_secret_forced_into_a_field_is_refused(self) -> None:
        secret = secret_with_sentinel()
        ext = make_extension()
        object.__setattr__(ext, "maintainer", secret)
        self.assertLeakRefused(ext)

    def test_secret_in_a_list_or_nested_table_is_refused(self) -> None:
        secret = secret_with_sentinel()
        ext = make_extension()
        ext.tags.append(secret)  # type: ignore[arg-type]
        self.assertLeakRefused(ext)
        ext = make_extension()
        object.__setattr__(ext.permissions, "network", secret)
        self.assertLeakRefused(ext)


class RenderTests(unittest.TestCase):
    def test_minimal_extension_golden_text(self) -> None:
        self.assertEqual(
            render_manifest(make_extension()),
            blender.HEADER
            + "\n\n"
            + 'schema_version = "1.0.0"\n'
            + 'id = "my_addon"\n'
            + 'version = "1.0.0"\n'
            + 'name = "My Add-on"\n'
            + 'tagline = "Does a thing"\n'
            + 'maintainer = "Example Maintainer"\n'
            + 'type = "add-on"\n'
            + 'blender_version_min = "4.2.0"\n'
            + 'license = ["SPDX:GPL-3.0-or-later"]\n',
        )

    def test_header_is_the_only_comment_and_has_no_version_or_date(self) -> None:
        text = render_manifest(make_extension())
        comments = [line for line in text.splitlines() if line.startswith("#")]
        self.assertEqual(comments, [blender.HEADER])
        self.assertNotRegex(blender.HEADER, r"\d")
        self.assertTrue(text.endswith("\n"))
        self.assertFalse(text.endswith("\n\n"))
        self.assertNotIn("\r", text)

    def test_deterministic(self) -> None:
        ext = make_extension()
        ext.tags = ["b", "a"]
        ext.permissions.network = "Because"
        ext.build.paths_exclude_pattern = ["x"]
        self.assertEqual(render_manifest(ext), render_manifest(ext))

    def test_optional_values_and_key_order(self) -> None:
        ext = make_extension()
        ext.website = "https://example.org"
        ext.tags = ["T"]
        ext.blender_version_max = "5.0.0"
        ext.copyright = ["2026 Example Maintainer"]
        ext.platforms = [Platform.MACOS_ARM64, Platform.LINUX_X64]
        ext.permissions.microphone = "Record"
        ext.permissions.files = "Save"
        ext.build.paths = ["a.py", "b.py"]
        text = render_manifest(ext)
        keys = [line.split(" = ")[0] for line in text.splitlines() if " = " in line]
        self.assertEqual(
            keys,
            [
                "schema_version", "id", "version", "name", "tagline", "maintainer", "type",
                "website", "tags", "blender_version_min", "blender_version_max", "license",
                "copyright", "platforms", "files", "microphone", "paths",
            ],
        )  # fmt: skip
        self.assertIn('platforms = ["macos-arm64", "linux-x64"]', text)
        self.assertIn("\n\n[permissions]\nfiles = ", text)
        self.assertIn("\n\n[build]\npaths = ", text)

    def test_empty_optional_tables_are_omitted(self) -> None:
        text = render_manifest(make_extension())
        self.assertNotIn("[permissions]", text)
        self.assertNotIn("[build]", text)

    def test_long_lists_go_one_item_per_line(self) -> None:
        ext = make_extension()
        ext.tags = [f"A fairly long tag number {n}" for n in range(5)]
        text = render_manifest(ext)
        self.assertIn('tags = [\n    "A fairly long tag number 0",\n', text)
        self.assertIn('    "A fairly long tag number 4",\n]\n', text)
        self.assertEqual(tomllib.loads(text)["tags"], ext.tags)

    def test_escaping_round_trips_through_tomllib(self) -> None:
        awkward = 'He said "hi" \\ path\\to\nnew\tline \x01 \x7f é 日本語 \U0001f600'
        ext = make_extension()
        ext.name = awkward
        ext.maintainer = 'Back\\slash "quoted"'
        ext.tags = [awkward, "plain"]
        ext.copyright = ["a\r\nb"]
        reason = 'Reads "files" \\ from path\\to é 日本語 (ok)'
        ext.permissions.files = reason
        ext.build.paths_exclude_pattern = ['"q"', "back\\"]
        text = render_manifest(ext)
        self.assertIn(r'"He said \"hi\" \\ path\\to\nnew\tline \u0001 \u007F é', text)
        data = tomllib.loads(text)
        self.assertEqual(data["name"], awkward)
        self.assertEqual(data["maintainer"], 'Back\\slash "quoted"')
        self.assertEqual(data["tags"], [awkward, "plain"])
        self.assertEqual(data["copyright"], ["a\r\nb"])
        self.assertEqual(data["permissions"]["files"], reason)
        self.assertEqual(data["build"]["paths_exclude_pattern"], ['"q"', "back\\"])

    def test_fixture_golden_text(self) -> None:
        self.assertEqual(
            (FIXTURE / "src" / "blender_manifest.toml").read_text(encoding="utf-8"),
            blender.HEADER + "\n\n"
            'schema_version = "1.0.0"\n'
            'id = "sample_extension"\n'
            'version = "1.2.3"\n'
            'name = "Sample Extension"\n'
            'tagline = "A tiny add-on used to test the build tool"\n'
            'maintainer = "Example Maintainer"\n'
            'type = "add-on"\n'
            'tags = ["Development", "User Interface"]\n'
            'blender_version_min = "4.2.0"\n'
            'license = ["SPDX:GPL-3.0-or-later"]\n'
            'copyright = ["2026 Example Maintainer"]\n'
            "\n"
            "[permissions]\n"
            'files = "Read sample data from the extension folder"\n'
            "\n"
            "[build]\n"
            'paths_exclude_pattern = ["__pycache__/", ".DS_Store", "/*.zip"]\n',
        )

    def test_matches_advanced_character_rig_manifest_values(self) -> None:
        ext = Extension()
        ext.id = "Sakura_Rig_GUI_Dev"
        ext.version = Version("4.0.0-beta.2")
        ext.name = "Sakura Character Rig Interface"
        ext.tagline = "Controls and skin tools for SACR R7.5.0 and newer"
        ext.maintainer = "Example Maintainer"
        ext.website = "https://www.sedaia-designs.org/products/assets/sakura-character-rig"
        ext.tags = ["Rigging", "User Interface"]
        ext.blender_version_min = "5.2.0"
        ext.license = ["SPDX:GPL-3.0-or-later"]
        ext.permissions.network = "Download Minecraft skin data when Online Access is enabled"
        ext.permissions.files = "Store downloaded Minecraft player skin data in extension storage"
        ext.build.paths_exclude_pattern = ["__pycache__/", ".DS_Store", "*.blend[0-9]*", "/*.zip"]
        self.assertEqual(
            tomllib.loads(render_manifest(ext)),
            {
                "schema_version": "1.0.0",
                "id": "Sakura_Rig_GUI_Dev",
                "version": "4.0.0-beta.2",
                "name": "Sakura Character Rig Interface",
                "tagline": "Controls and skin tools for SACR R7.5.0 and newer",
                "maintainer": "Example Maintainer",
                "type": "add-on",
                "website": "https://www.sedaia-designs.org/products/assets/sakura-character-rig",
                "tags": ["Rigging", "User Interface"],
                "blender_version_min": "5.2.0",
                "license": ["SPDX:GPL-3.0-or-later"],
                "permissions": {
                    "network": "Download Minecraft skin data when Online Access is enabled",
                    "files": "Store downloaded Minecraft player skin data in extension storage",
                },
                "build": {
                    "paths_exclude_pattern": [
                        "__pycache__/",
                        ".DS_Store",
                        "*.blend[0-9]*",
                        "/*.zip",
                    ]
                },
            },
        )


class CheckBuildBlenderTests(unittest.TestCase):
    def check(self, pin: str, low: str, high: str | None) -> str:
        extension = make_extension()
        extension.blender_version_min = low
        extension.blender_version_max = high
        toolchain = Toolchain()
        toolchain.blender = pin
        return check_build_blender(toolchain, extension)

    def test_returns_the_pin_inside_the_range(self) -> None:
        self.assertEqual(self.check("5.2.2", "4.2.0", "5.3.0"), "5.2.2")
        self.assertEqual(self.check("4.2.0", "4.2.0", None), "4.2.0")
        self.assertEqual(self.check("12.0.0", "4.2.0", None), "12.0.0")

    def test_below_min(self) -> None:
        with self.assertRaisesRegex(
            BuildError, r"^blender\.Toolchain\.blender 4\.1\.9 is older than blender_version_min 4\.2\.0$"
        ):
            self.check("4.1.9", "4.2.0", None)

    def test_compares_numbers_not_text(self) -> None:
        with self.assertRaises(BuildError):
            self.check("5.9.0", "5.10.0", None)
        self.assertEqual(self.check("5.10.0", "5.9.0", None), "5.10.0")

    def test_max_is_exclusive(self) -> None:
        with self.assertRaisesRegex(
            BuildError, r"^blender\.Toolchain\.blender 5\.3\.0 is not below blender_version_max 5\.3\.0$"
        ):
            self.check("5.3.0", "4.2.0", "5.3.0")
        with self.assertRaisesRegex(BuildError, "is not below"):
            self.check("5.4.0", "4.2.0", "5.3.0")
        self.assertEqual(self.check("5.2.9", "4.2.0", "5.3.0"), "5.2.9")


class FakeStore:
    def __init__(self, files: dict[Path, str] | None = None) -> None:
        self.files = files or {}
        self.writes: list[Path] = []

    def read(self, path: Path) -> str | None:
        return self.files.get(path)

    def write(self, path: Path, text: str) -> None:
        self.files[path] = text
        self.writes.append(path)


class ManifestTaskTests(unittest.TestCase):
    def make_project(self, folder: str, store: FakeStore | None = None) -> tuple[Project, Path]:
        project = Project(Path(folder) / "build.py")
        register_manifest_task(project, store or FileManifestStore())
        ext = project.config(Extension)
        ext.id = "my_addon"
        ext.version = Version("1.0.0")
        ext.name = "My Add-on"
        ext.tagline = "Does a thing"
        ext.maintainer = "Example Maintainer"
        ext.blender_version_min = "4.2.0"
        ext.license = ["SPDX:GPL-3.0-or-later"]
        ext.source_dir = "src"
        return project, project.root / "src" / "blender_manifest.toml"

    def run_task(self, project: Project, *flags: str) -> str:
        out = io.StringIO()
        with redirect_stdout(out):
            project.run("manifest", options={"manifest": flags})
        return out.getvalue()

    def failure(self, project: Project, kind: type[Exception], check: bool = True) -> str:
        with self.assertRaises(TaskFailedError) as caught:
            self.run_task(project, *(["check"] if check else []))
        self.assertIsInstance(caught.exception.cause, kind)
        return str(caught.exception)

    def test_apply_registers_the_task_with_its_flag(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            project = Project(Path(folder) / "build.py")
            project.apply(Extension)
            task = project.tasks.get("manifest")
            self.assertEqual([option.name for option in task.options], ["check"])
            self.assertEqual(task.requires, ())
            self.assertTrue(task.description)

    def test_writes_the_file_under_source_dir(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            project, path = self.make_project(folder)
            path.parent.mkdir()
            out = self.run_task(project)
            self.assertEqual(out, "wrote src/blender_manifest.toml\n")
            self.assertEqual(
                path.read_bytes(), render_manifest(project.config(Extension)).encode("utf-8")
            )

    def test_write_skips_an_identical_file(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            store = FakeStore()
            project, path = self.make_project(folder, store)
            self.run_task(project)
            self.assertEqual(store.writes, [path])
            self.assertEqual(self.run_task(project), "")
            self.assertEqual(store.writes, [path])
            project.config(Extension).name = "Renamed"
            self.run_task(project)
            self.assertEqual(store.writes, [path, path])

    def test_check_passes_on_a_fresh_file_and_writes_nothing(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            store = FakeStore()
            project, path = self.make_project(folder, store)
            store.files[path] = render_manifest(project.config(Extension))
            self.assertEqual(self.run_task(project, "check"), "")
            self.assertEqual(store.writes, [])

    def test_check_fails_on_a_stale_file_naming_the_relative_path(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            project, path = self.make_project(folder)
            path.parent.mkdir()
            path.write_text("# old\n", encoding="utf-8")
            message = self.failure(project, ManifestError)
            self.assertIn("src/blender_manifest.toml is out of date", message)
            self.assertIn("sedrix manifest", message)
            self.assertNotIn(folder, message)
            self.assertEqual(path.read_text(encoding="utf-8"), "# old\n")

    def test_check_fails_on_a_missing_file(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            project, path = self.make_project(folder)
            self.assertIn("src/blender_manifest.toml is missing", self.failure(project, ManifestError))
            self.assertFalse(path.exists())

    def test_check_is_exact_about_line_endings(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            project, path = self.make_project(folder)
            path.parent.mkdir()
            text = render_manifest(project.config(Extension))
            path.write_bytes(text.replace("\n", "\r\n").encode("utf-8"))
            self.failure(project, ManifestError)

    def test_unset_required_fields_fail_the_task(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            project = Project(Path(folder) / "build.py")
            register_manifest_task(project, FakeStore())
            self.assertIn("required fields not set: id,", self.failure(project, ConfigurationError, check=False))


if __name__ == "__main__":
    unittest.main()
