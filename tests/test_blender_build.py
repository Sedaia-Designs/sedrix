"""Tests for the Blender build adapter: script cache, runners and the validate/build tasks."""

import hashlib
import io
import shutil
import tempfile
import unittest
import urllib.error
from collections.abc import Callable, Sequence
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

from sedrix import Project, Version, lazy
from sedrix.cli import main
from sedrix.env import CommandResult
from sedrix.errors import BuildError, ConfigurationError, TaskFailedError
from sedrix.plugins.blender import (
    Extension,
    FileManifestStore,
    Runner,
    Toolchain,
    register_build_tasks,
    register_manifest_task,
)
from sedrix.plugins.blender_tools import (
    KNOWN_SCRIPTS,
    BlenderScripts,
    ScriptHashes,
    UrllibDownloader,
    cache_folder,
    resolve_hashes,
    script_url,
)

EXT_BYTES = b"print('blender_ext')\n"
TAGS_BYTES = b"TAGS = []\n"
EXT_SHA = hashlib.sha256(EXT_BYTES).hexdigest()
TAGS_SHA = hashlib.sha256(TAGS_BYTES).hexdigest()
HASHES = ScriptHashes(EXT_SHA, TAGS_SHA)
EXT_URL = script_url("5.2.2", "blender_ext.py")
TAGS_URL = script_url("5.2.2", "tags.py")


class FakeDownloader:
    def __init__(self, ext: bytes = EXT_BYTES, tags: bytes = TAGS_BYTES) -> None:
        self.bodies = {EXT_URL: ext, TAGS_URL: tags}
        self.calls: list[str] = []
        self.error: BuildError | None = None

    def __call__(self, url: str) -> bytes:
        self.calls.append(url)
        if self.error is not None:
            raise self.error
        return self.bodies[url]


class FakeCommands:
    """Records argv; a `handler` can answer and, for builds, create the zip."""

    def __init__(self, handler: Callable[[list[str]], CommandResult] | None = None) -> None:
        self.calls: list[list[str]] = []
        self.handler = handler

    def __call__(self, argv: Sequence[str]) -> CommandResult:
        self.calls.append(list(argv))
        if self.handler is not None:
            return self.handler(list(argv))
        return CommandResult(0, "", "")


def zip_writer(argv: list[str]) -> CommandResult:
    """Pretend to be a successful build: write the zip the command line asks for."""
    if "build" in argv and "--version" not in argv:
        if "--output-filepath" in argv:
            target = Path(argv[argv.index("--output-filepath") + 1])
        else:
            target = Path(argv[argv.index("--output-dir") + 1]) / "my_addon-1.0.0.zip"
        target.write_bytes(b"PK")
    if "--version" in argv:
        return CommandResult(0, "Blender 5.2.2 LTS\n\tbuild date: x\n", "")
    return CommandResult(0, "tool says hi\n", "")


class Setup:
    """A project in a temporary folder with the manifest and build tasks registered."""

    def __init__(
        self,
        folder: str,
        commands: FakeCommands,
        downloader: FakeDownloader | None = None,
        environ: dict[str, str] | None = None,
        platform: str = "linux",
    ) -> None:
        self.folder = Path(folder)
        self.downloader = downloader or FakeDownloader()
        self.commands = commands
        self.cache = self.folder / "cache"
        env = {"SEDRIX_CACHE": str(self.cache)} if environ is None else environ
        self.project = Project(self.folder / "build.py", environ=env)
        (self.folder / "src").mkdir()
        register_manifest_task(self.project, FileManifestStore())
        register_build_tasks(
            self.project,
            downloader=self.downloader,
            command_runner=commands,
            platform=platform,
            home=self.folder / "home",
            python="PY",
        )
        ext = self.project.config(Extension)
        ext.id = "my_addon"
        ext.version = Version("1.0.0")
        ext.name = "My Add-on"
        ext.tagline = "Does a thing"
        ext.maintainer = "Example Maintainer"
        ext.blender_version_min = "4.2.0"
        ext.license = ["SPDX:GPL-3.0-or-later"]
        ext.source_dir = "src"
        self.toolchain = self.project.config(Toolchain)
        self.toolchain.blender = "5.2.2"
        self.toolchain.blender_ext_sha256 = EXT_SHA
        self.toolchain.tags_sha256 = TAGS_SHA

    @property
    def source(self) -> str:
        return str(self.folder.resolve() / "src")

    def run(self, task: str) -> str:
        out = io.StringIO()
        with redirect_stdout(out):
            self.project.run(task)
        return out.getvalue()

    def failure(self, task: str, kind: type[Exception]) -> str:
        with self.assertRaisesFailed(kind) as caught:
            self.run(task)
        return str(caught[0])

    def assertRaisesFailed(self, kind: type[Exception]) -> "_Failed":
        return _Failed(kind)


class _Failed:
    def __init__(self, kind: type[Exception]) -> None:
        self.kind = kind
        self.caught: list[TaskFailedError] = []

    def __enter__(self) -> list[TaskFailedError]:
        return self.caught

    def __exit__(self, exc_type: object, exc: BaseException | None, tb: object) -> bool:
        if not isinstance(exc, TaskFailedError):
            raise AssertionError(f"expected TaskFailedError, got {exc!r}")
        if not isinstance(exc.cause, self.kind):
            raise AssertionError(f"expected cause {self.kind}, got {exc.cause!r}")
        self.caught.append(exc)
        return True


class KnownScriptsTests(unittest.TestCase):
    def test_table_matches_the_plan(self) -> None:
        self.assertEqual(
            list(KNOWN_SCRIPTS),
            ["5.1.0", "5.1.1", "5.1.2", "5.2.0", "5.2.1", "5.2.2", "5.2.3", "5.2.4", "5.2.5", "5.3.0", "5.3.1"],
        )
        self.assertEqual(
            KNOWN_SCRIPTS["5.2.2"],
            ScriptHashes(
                "228c9258617b6a01c464c788c734591ccf10ac0e54d7292ffb6f7dd6ad9edeac",
                "51d50f12a927b302b7da7055531e278bb58e3b93b06348e82112567ee97060d5",
            ),
        )
        self.assertEqual(
            KNOWN_SCRIPTS["5.3.1"].tags,
            "ef8c2ab982372e4823799323469b59e912ab112f639751e0079c33868fe286f0",
        )
        self.assertEqual(
            KNOWN_SCRIPTS["5.1.2"].blender_ext,
            "52773b143361ec29bceeaf9aa00051e34abf8945578ca001bafb372b9c7720d0",
        )

    def test_known_version_needs_no_explicit_hashes(self) -> None:
        self.assertEqual(resolve_hashes("5.2.2", None, None), KNOWN_SCRIPTS["5.2.2"])

    def test_explicit_hashes_override_the_table(self) -> None:
        self.assertEqual(resolve_hashes("5.2.2", "a" * 64, None).blender_ext, "a" * 64)
        self.assertEqual(resolve_hashes("5.2.2", "a" * 64, None).tags, KNOWN_SCRIPTS["5.2.2"].tags)
        self.assertEqual(resolve_hashes("9.9.9", "a" * 64, "b" * 64), ScriptHashes("a" * 64, "b" * 64))

    def test_unknown_version_without_hashes_lists_known_versions(self) -> None:
        with self.assertRaises(ConfigurationError) as caught:
            resolve_hashes("9.9.9", None, None)
        text = str(caught.exception)
        self.assertIn("9.9.9", text)
        self.assertIn("5.2.2", text)
        self.assertIn("blender_ext_sha256 and tags_sha256", text)
        with self.assertRaises(ConfigurationError):
            resolve_hashes("9.9.9", "a" * 64, None)

    def test_urls(self) -> None:
        self.assertEqual(
            EXT_URL,
            "https://raw.githubusercontent.com/blender/blender/v5.2.2/"
            "scripts/addons_core/bl_pkg/cli/blender_ext.py",
        )
        self.assertEqual(
            TAGS_URL,
            "https://raw.githubusercontent.com/blender/blender/v5.2.2/"
            "scripts/modules/_bpy_internal/extensions/tags.py",
        )


class CacheFolderTests(unittest.TestCase):
    home = Path("/home/u")

    def test_override_wins_everywhere(self) -> None:
        for platform in ("darwin", "win32", "linux"):
            self.assertEqual(
                cache_folder(platform=platform, home=self.home, override="/tmp/x"), Path("/tmp/x")
            )

    def test_darwin(self) -> None:
        self.assertEqual(
            cache_folder(platform="darwin", home=self.home),
            self.home / "Library" / "Caches" / "sedrix",
        )

    def test_windows(self) -> None:
        self.assertEqual(
            cache_folder(platform="win32", home=self.home, local_app_data="/appdata"),
            Path("/appdata") / "sedrix",
        )
        self.assertEqual(
            cache_folder(platform="win32", home=self.home),
            self.home / "AppData" / "Local" / "sedrix",
        )

    def test_linux(self) -> None:
        self.assertEqual(
            cache_folder(platform="linux", home=self.home, xdg_cache_home="/xdg"),
            Path("/xdg") / "sedrix",
        )
        self.assertEqual(
            cache_folder(platform="linux", home=self.home), self.home / ".cache" / "sedrix"
        )

    def test_empty_override_is_unset(self) -> None:
        self.assertEqual(
            cache_folder(platform="linux", home=self.home, override=""),
            self.home / ".cache" / "sedrix",
        )


class BlenderScriptsTests(unittest.TestCase):
    def test_first_use_downloads_and_caches_by_hash_and_second_use_does_not(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            downloader = FakeDownloader()
            scripts = BlenderScripts(downloader, Path(folder))
            paths = scripts.fetch("5.2.2", HASHES)
            self.assertEqual(downloader.calls, [EXT_URL, TAGS_URL])
            self.assertEqual(paths.blender_ext, Path(folder) / "blender-scripts" / f"{EXT_SHA}-blender_ext.py")
            self.assertEqual(paths.tags, Path(folder) / "blender-scripts" / f"{TAGS_SHA}-tags.py")
            self.assertEqual(paths.blender_ext.read_bytes(), EXT_BYTES)
            again = scripts.fetch("5.2.2", HASHES)
            self.assertEqual(again, paths)
            self.assertEqual(len(downloader.calls), 2)
            leftovers = sorted(path.name for path in (Path(folder) / "blender-scripts").iterdir())
            self.assertEqual(leftovers, sorted([paths.blender_ext.name, paths.tags.name]))

    def test_corrupted_cache_file_is_reported_not_repaired(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            downloader = FakeDownloader()
            scripts = BlenderScripts(downloader, Path(folder))
            paths = scripts.fetch("5.2.2", HASHES)
            paths.blender_ext.write_bytes(b"tampered")
            downloader.calls.clear()
            with self.assertRaises(BuildError) as caught:
                scripts.fetch("5.2.2", HASHES)
            text = str(caught.exception)
            self.assertIn("blender_ext.py", text)
            self.assertIn("5.2.2", text)
            self.assertIn(EXT_SHA, text)
            self.assertIn(hashlib.sha256(b"tampered").hexdigest(), text)
            self.assertEqual(downloader.calls, [])

    def test_wrong_download_is_never_cached(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            downloader = FakeDownloader(ext=b"evil")
            with self.assertRaises(BuildError) as caught:
                BlenderScripts(downloader, Path(folder)).fetch("5.2.2", HASHES)
            self.assertIn("blender_ext.py", str(caught.exception))
            self.assertIn("5.2.2", str(caught.exception))
            self.assertIn(EXT_SHA, str(caught.exception))
            self.assertFalse(
                (Path(folder) / "blender-scripts").exists()
                and any((Path(folder) / "blender-scripts").iterdir())
            )

    def test_download_failure_propagates(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            downloader = FakeDownloader()
            downloader.error = BuildError("offline")
            with self.assertRaises(BuildError):
                BlenderScripts(downloader, Path(folder)).fetch("5.2.2", HASHES)


class UrllibDownloaderTests(unittest.TestCase):
    def failing(self, error: BaseException) -> str:
        with mock.patch("urllib.request.urlopen", side_effect=error):
            with self.assertRaises(BuildError) as caught:
                UrllibDownloader()("https://example.invalid/x")
        return str(caught.exception)

    def test_http_404(self) -> None:
        error = urllib.error.HTTPError("https://example.invalid/x", 404, "Not Found", {}, None)  # pyright: ignore[reportArgumentType]
        text = self.failing(error)
        self.assertIn("404", text)
        self.assertIn("https://example.invalid/x", text)

    def test_url_error_timeout_and_os_error(self) -> None:
        self.assertIn("no route", self.failing(urllib.error.URLError("no route")))
        self.assertIn("timed out", self.failing(TimeoutError("timed out")))
        self.assertIn("refused", self.failing(ConnectionRefusedError("refused")))

    def test_success_returns_the_body_with_a_timeout(self) -> None:
        response = mock.MagicMock()
        response.__enter__.return_value.read.return_value = b"body"
        with mock.patch("urllib.request.urlopen", return_value=response) as opened:
            self.assertEqual(UrllibDownloader(timeout=5.0)("https://example.invalid/x"), b"body")
        self.assertEqual(opened.call_args.kwargs["timeout"], 5.0)


class ToolchainFieldTests(unittest.TestCase):
    def rejects(self, field: str, value: object) -> None:
        with self.assertRaises(ConfigurationError) as caught:
            setattr(Toolchain(), field, value)
        self.assertIn(f"blender.Toolchain.{field}", str(caught.exception))

    def test_defaults(self) -> None:
        toolchain = Toolchain()
        self.assertIsNone(toolchain.blender)
        self.assertEqual(toolchain.runner, Runner.STANDALONE)
        self.assertEqual(toolchain.output_dir, "dist")
        self.assertIsNone(toolchain.package_name)
        self.assertEqual(toolchain.missing_required(), ["blender"])

    def test_blender_version(self) -> None:
        Toolchain().blender = "5.2.2"
        for bad in ("5.2", "v5.2.2", "5.2.x", "", 5):
            self.rejects("blender", bad)

    def test_hashes(self) -> None:
        Toolchain().tags_sha256 = "0123456789abcdef" * 4
        for bad in ("A" * 64, "a" * 63, "", "g" * 64, 5):
            self.rejects("blender_ext_sha256", bad)
            self.rejects("tags_sha256", bad)

    def test_runner_must_be_an_enum_member(self) -> None:
        Toolchain().runner = Runner.BLENDER
        self.rejects("runner", "blender")

    def test_output_dir(self) -> None:
        Toolchain().output_dir = "out/zips"
        for bad in ("..", "../x", "a/../b", "/abs", "", 3):
            self.rejects("output_dir", bad)

    def test_package_name(self) -> None:
        toolchain = Toolchain()
        toolchain.package_name = "mine.zip"
        toolchain.package_name = lazy(lambda: "later.zip")
        toolchain.package_name = None
        for bad in ("a/b.zip", "x.tar", "..", "/x.zip", "a\\b.zip", ".zip", "", 3):
            self.rejects("package_name", bad)

    def test_apply_registers_both_tasks_and_the_extension(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            project = Project(Path(folder) / "build.py")
            project.apply(Toolchain)
            self.assertEqual(project.tasks.get("validate").depends_on, ("manifest",))
            self.assertEqual(project.tasks.get("build").depends_on, ("validate",))
            self.assertIn("manifest", project.tasks)


class StandaloneTaskTests(unittest.TestCase):
    def test_validate_argv_and_output(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            commands = FakeCommands(lambda argv: CommandResult(0, "validated ok\n", ""))
            setup = Setup(folder, commands)
            out = setup.run("validate")
            scripts = setup.cache / "blender-scripts"
            self.assertEqual(
                commands.calls,
                [
                    [
                        "PY",
                        "-I",
                        str(scripts / f"{EXT_SHA}-blender_ext.py"),
                        "validate",
                        "--valid-tags",
                        str(scripts / f"{TAGS_SHA}-tags.py"),
                        setup.source,
                    ]
                ],
            )
            self.assertIn("validated ok", out)

    def test_build_argv_creates_output_folder_and_prints_the_path(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            commands = FakeCommands(zip_writer)
            setup = Setup(folder, commands)
            out = setup.run("build")
            scripts = setup.cache / "blender-scripts"
            dist = str(setup.folder.resolve() / "dist")
            self.assertEqual(
                commands.calls[-1],
                [
                    "PY",
                    "-I",
                    str(scripts / f"{EXT_SHA}-blender_ext.py"),
                    "build",
                    "--valid-tags",
                    str(scripts / f"{TAGS_SHA}-tags.py"),
                    "--source-dir",
                    setup.source,
                    "--output-dir",
                    dist,
                ],
            )
            self.assertTrue(out.endswith("built dist/my_addon-1.0.0.zip\n"))
            self.assertTrue((setup.folder / "dist" / "my_addon-1.0.0.zip").is_file())
            self.assertEqual(len(commands.calls), 2)

    def test_package_name_uses_output_filepath(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            commands = FakeCommands(zip_writer)
            setup = Setup(folder, commands)
            setup.toolchain.package_name = "custom.zip"
            setup.toolchain.output_dir = "out"
            out = setup.run("build")
            argv = commands.calls[-1]
            self.assertNotIn("--output-dir", argv)
            self.assertEqual(argv[-2:], ["--output-filepath", str(setup.folder.resolve() / "out" / "custom.zip")])
            self.assertTrue(out.endswith("built out/custom.zip\n"))

    def test_lazy_package_name_resolves_at_task_time(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            commands = FakeCommands(zip_writer)
            setup = Setup(folder, commands)
            calls: list[int] = []
            setup.toolchain.package_name = lazy(lambda: calls.append(1) or "lazy.zip")
            self.assertEqual(calls, [])
            out = setup.run("build")
            self.assertEqual(calls, [1])
            self.assertTrue(out.endswith("built dist/lazy.zip\n"))

    def test_lazy_package_name_is_checked_when_resolved(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            setup = Setup(folder, FakeCommands(zip_writer))
            setup.toolchain.package_name = lazy(lambda: "a/b.zip")
            self.assertIn("package_name", setup.failure("build", ConfigurationError))

    def test_second_run_does_not_download_again(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            setup = Setup(folder, FakeCommands(zip_writer))
            setup.run("build")
            self.assertEqual(len(setup.downloader.calls), 2)
            setup.run("build")
            self.assertEqual(len(setup.downloader.calls), 2)

    def test_corrupted_cache_stops_before_any_command(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            commands = FakeCommands(zip_writer)
            setup = Setup(folder, commands)
            setup.run("validate")
            (setup.cache / "blender-scripts" / f"{TAGS_SHA}-tags.py").write_bytes(b"x")
            commands.calls.clear()
            text = setup.failure("validate", BuildError)
            self.assertIn("tags.py", text)
            self.assertEqual(commands.calls, [])

    def test_wrong_download_caches_nothing_and_runs_nothing(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            commands = FakeCommands(zip_writer)
            setup = Setup(folder, commands, FakeDownloader(tags=b"evil"))
            text = setup.failure("validate", BuildError)
            self.assertIn("tags.py", text)
            self.assertEqual(commands.calls, [])
            self.assertFalse((setup.cache / "blender-scripts" / f"{TAGS_SHA}-tags.py").exists())

    def test_unknown_version_without_hashes_fails_at_task_time(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            commands = FakeCommands(zip_writer)
            setup = Setup(folder, commands)
            setup.toolchain.blender = "9.9.9"
            setup.toolchain.blender_ext_sha256 = None
            setup.toolchain.tags_sha256 = None
            text = setup.failure("validate", ConfigurationError)
            self.assertIn("9.9.9", text)
            self.assertIn("5.3.1", text)
            self.assertEqual(setup.downloader.calls, [])
            self.assertEqual(commands.calls, [])

    def test_known_version_uses_the_table_hashes(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            setup = Setup(folder, FakeCommands(zip_writer))
            setup.toolchain.blender_ext_sha256 = None
            setup.toolchain.tags_sha256 = None
            text = setup.failure("validate", BuildError)
            self.assertIn(KNOWN_SCRIPTS["5.2.2"].blender_ext, text)

    def test_cache_folder_follows_environment_and_platform(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            setup = Setup(folder, FakeCommands(), environ={"XDG_CACHE_HOME": str(Path(folder) / "xdg")})
            setup.run("validate")
            self.assertTrue((Path(folder) / "xdg" / "sedrix" / "blender-scripts").is_dir())
        with tempfile.TemporaryDirectory() as folder:
            setup = Setup(folder, FakeCommands(), environ={}, platform="darwin")
            setup.run("validate")
            self.assertTrue((Path(folder) / "home" / "Library" / "Caches" / "sedrix").is_dir())

    def test_non_zero_exit_reports_the_last_stderr_lines(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            noisy = "\n".join(f"line {n}" for n in range(30))
            setup = Setup(folder, FakeCommands(lambda argv: CommandResult(1, "stdout text", noisy)))
            text = setup.failure("validate", BuildError)
            self.assertIn("exit code 1", text)
            self.assertIn("line 29", text)
            self.assertIn("line 20", text)
            self.assertNotIn("line 19", text)
            self.assertNotIn("stdout text", text)

    def test_non_zero_exit_falls_back_to_stdout(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            setup = Setup(folder, FakeCommands(lambda argv: CommandResult(2, "only stdout\n", "")))
            self.assertIn("only stdout", setup.failure("validate", BuildError))

    def test_missing_executable_is_a_build_error(self) -> None:
        def missing(argv: list[str]) -> CommandResult:
            raise FileNotFoundError(2, "No such file or directory")

        with tempfile.TemporaryDirectory() as folder:
            setup = Setup(folder, FakeCommands(missing))
            text = setup.failure("validate", BuildError)
            self.assertIn("could not run", text)

    def test_missing_zip_after_a_successful_build(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            setup = Setup(folder, FakeCommands())
            text = setup.failure("build", BuildError)
            self.assertIn("dist/my_addon-1.0.0.zip", text)

    def test_output_dir_must_stay_inside_the_project(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            outside = Path(folder) / "outside"
            outside.mkdir()
            project_dir = Path(folder) / "project"
            project_dir.mkdir()
            setup = Setup(str(project_dir), FakeCommands(zip_writer))
            (project_dir / "link").symlink_to(outside, target_is_directory=True)
            setup.toolchain.output_dir = "link"
            self.assertIn("output_dir", setup.failure("build", ConfigurationError))

    def test_tasks_depend_on_each_other(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            setup = Setup(folder, FakeCommands())
            self.assertEqual(setup.project.tasks.get("validate").depends_on, ("manifest",))
            self.assertEqual(setup.project.tasks.get("build").depends_on, ("validate",))

    def test_build_runs_manifest_then_validate_then_build(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            setup = Setup(folder, FakeCommands(zip_writer))
            out = setup.run("build")
            self.assertTrue(out.startswith("wrote src/blender_manifest.toml\n"))
            self.assertEqual([call[3] for call in setup.commands.calls], ["validate", "build"])

    def test_missing_blender_field_is_reported(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            setup = Setup(folder, FakeCommands())
            setup.toolchain.blender = None
            self.assertIn("required fields not set: blender", setup.failure("validate", ConfigurationError))


class BuildRangeTests(unittest.TestCase):
    def test_pin_inside_the_range_runs_as_before(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            setup = Setup(folder, FakeCommands(zip_writer))
            setup.project.config(Extension).blender_version_max = "5.3.0"
            setup.run("build")
            self.assertEqual([call[3] for call in setup.commands.calls], ["validate", "build"])

    def test_pin_below_min_fails_before_any_download_or_command(self) -> None:
        for task in ("validate", "build"):
            with self.subTest(task=task), tempfile.TemporaryDirectory() as folder:
                commands = FakeCommands(zip_writer)
                setup = Setup(folder, commands)
                setup.project.config(Extension).blender_version_min = "5.3.0"
                text = setup.failure(task, BuildError)
                self.assertIn("blender.Toolchain.blender 5.2.2 is older than blender_version_min 5.3.0", text)
                self.assertEqual(setup.downloader.calls, [])
                self.assertEqual(commands.calls, [])
                self.assertFalse((setup.folder / "dist").exists())

    def test_build_alone_checks_the_range(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            commands = FakeCommands(zip_writer)
            setup = Setup(folder, commands)
            setup.project.config(Extension).blender_version_min = "5.3.0"
            with self.assertRaisesRegex(BuildError, "is older than"):
                setup.project.tasks.get("build").action()
            self.assertEqual(commands.calls, [])
            self.assertEqual(setup.downloader.calls, [])

    def test_pin_equal_to_max_fails(self) -> None:
        for task in ("validate", "build"):
            with self.subTest(task=task), tempfile.TemporaryDirectory() as folder:
                commands = FakeCommands(zip_writer)
                setup = Setup(folder, commands)
                setup.project.config(Extension).blender_version_max = "5.2.2"
                text = setup.failure(task, BuildError)
                self.assertIn("blender.Toolchain.blender 5.2.2 is not below blender_version_max 5.2.2", text)
                self.assertEqual(setup.downloader.calls, [])
                self.assertEqual(commands.calls, [])

    def test_no_max_accepts_a_pin_far_above_min(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            setup = Setup(folder, FakeCommands(zip_writer))
            setup.project.config(Extension).blender_version_min = "1.0.0"
            setup.run("validate")
            self.assertEqual(len(setup.commands.calls), 1)

    def test_blender_runner_fails_before_blender_version_runs(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            commands = FakeCommands(zip_writer)
            setup = Setup(folder, commands, environ={"BLENDER_PATH": "/opt/blender"})
            setup.toolchain.runner = Runner.BLENDER
            setup.project.config(Extension).blender_version_min = "5.3.0"
            self.assertIn("is older than", setup.failure("validate", BuildError))
            self.assertEqual(commands.calls, [])

    def test_main_exits_one_with_the_message(self) -> None:
        source = Path(__file__).parent / "fixtures" / "sample_extension"
        with tempfile.TemporaryDirectory() as folder:
            copy = Path(folder) / "sample_extension"
            shutil.copytree(source, copy, ignore=shutil.ignore_patterns("__pycache__"))
            build_py = copy / "build.py"
            build_py.write_text(
                build_py.read_text(encoding="utf-8").replace('toolchain.blender = "5.2.2"', 'toolchain.blender = "4.1.0"'),
                encoding="utf-8",
            )
            err = io.StringIO()
            with redirect_stdout(io.StringIO()), mock.patch("sys.stderr", err):
                code = main(["--project-dir", str(copy), "build"])
            self.assertEqual(code, 1)
            self.assertIn("blender.Toolchain.blender 4.1.0 is older than blender_version_min 4.2.0", err.getvalue())


class BlenderRunnerTests(unittest.TestCase):
    def setup(self, folder: str, commands: FakeCommands, path: str | None = "/opt/blender") -> Setup:
        environ = {} if path is None else {"BLENDER_PATH": path}
        setup = Setup(folder, commands, environ=environ)
        setup.toolchain.runner = Runner.BLENDER
        return setup

    def test_validate_argv_checks_version_first_and_downloads_nothing(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            commands = FakeCommands(zip_writer)
            setup = self.setup(folder, commands)
            setup.run("validate")
            self.assertEqual(
                commands.calls,
                [
                    ["/opt/blender", "--version"],
                    ["/opt/blender", "--factory-startup", "--command", "extension", "validate", setup.source],
                ],
            )
            self.assertEqual(setup.downloader.calls, [])

    def test_build_argv(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            commands = FakeCommands(zip_writer)
            setup = self.setup(folder, commands)
            out = setup.run("build")
            self.assertEqual(
                commands.calls[-1],
                [
                    "/opt/blender",
                    "--factory-startup",
                    "--command",
                    "extension",
                    "build",
                    "--source-dir",
                    setup.source,
                    "--output-dir",
                    str(setup.folder.resolve() / "dist"),
                ],
            )
            self.assertIn("built dist/my_addon-1.0.0.zip", out)

    def test_build_with_package_name(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            commands = FakeCommands(zip_writer)
            setup = self.setup(folder, commands)
            setup.toolchain.package_name = "n.zip"
            setup.run("build")
            self.assertEqual(
                commands.calls[-1][-2:],
                ["--output-filepath", str(setup.folder.resolve() / "dist" / "n.zip")],
            )

    def test_version_mismatch(self) -> None:
        def other(argv: list[str]) -> CommandResult:
            return CommandResult(0, "Blender 5.3.1\n", "")

        with tempfile.TemporaryDirectory() as folder:
            commands = FakeCommands(other)
            setup = self.setup(folder, commands)
            text = setup.failure("validate", BuildError)
            self.assertIn("5.3.1", text)
            self.assertIn("5.2.2", text)
            self.assertEqual(len(commands.calls), 1)

    def test_unreadable_version_line(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            setup = self.setup(folder, FakeCommands(lambda argv: CommandResult(0, "hello\n", "")))
            self.assertIn("could not read the Blender version", setup.failure("validate", BuildError))

    def test_missing_blender_path_names_the_key(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            commands = FakeCommands(zip_writer)
            setup = self.setup(folder, commands, path=None)
            self.assertIn("BLENDER_PATH", setup.failure("validate", ConfigurationError))
            self.assertEqual(commands.calls, [])

    def test_failure_message(self) -> None:
        def failing(argv: list[str]) -> CommandResult:
            if "--version" in argv:
                return CommandResult(0, "Blender 5.2.2 LTS\n", "")
            return CommandResult(1, "", "Error: bad manifest\n")

        with tempfile.TemporaryDirectory() as folder:
            setup = self.setup(folder, FakeCommands(failing))
            self.assertIn("Error: bad manifest", setup.failure("validate", BuildError))


if __name__ == "__main__":
    unittest.main()
