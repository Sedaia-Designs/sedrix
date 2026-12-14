"""Blender's build scripts: where they come from, how they are checked, and how they run.

Patterns: Strategy (`Downloader` and `BuildRunner` are interchangeable behaviour a test
swaps; `StandaloneRunner` and `BlenderRunner` are the two runners), Adapter
(`UrllibDownloader` turns network failures into `BuildError`; `run_tool` turns exit codes and
`OSError` into `BuildError`), Facade (`BlenderScripts` gives the rest of the tool "verified
paths for this Blender version" and hides the cache and the hash checks).

Nothing here touches a `Secret`: command lines hold paths only.
"""

import hashlib
import http.client
import os
import re
import sys
import tempfile
import urllib.error
import urllib.request
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

from sedaia_build.env import CommandRunner
from sedaia_build.errors import BuildError, ConfigurationError

CACHE_ENV = "SEDAIA_BUILD_CACHE"
BLENDER_EXT_NAME = "blender_ext.py"
TAGS_NAME = "tags.py"
_BASE_URL = "https://raw.githubusercontent.com/blender/blender"
_SCRIPT_PATHS = {
    BLENDER_EXT_NAME: "scripts/addons_core/bl_pkg/cli/blender_ext.py",
    TAGS_NAME: "scripts/modules/_bpy_internal/extensions/tags.py",
}
_VERSION_LINE = re.compile(r"Blender (\d+\.\d+\.\d+)")
_SHA256 = re.compile(r"[0-9a-f]{64}")
_TAIL_LINES = 10


@dataclass(frozen=True)
class ScriptHashes:
    """The SHA-256 of `blender_ext.py` and of `tags.py` for one Blender release."""

    blender_ext: str
    tags: str


_HASHES_5_1 = ScriptHashes(
    "52773b143361ec29bceeaf9aa00051e34abf8945578ca001bafb372b9c7720d0",
    "51d50f12a927b302b7da7055531e278bb58e3b93b06348e82112567ee97060d5",
)
_HASHES_5_2 = ScriptHashes(
    "228c9258617b6a01c464c788c734591ccf10ac0e54d7292ffb6f7dd6ad9edeac",
    "51d50f12a927b302b7da7055531e278bb58e3b93b06348e82112567ee97060d5",
)
_HASHES_5_3 = ScriptHashes(
    "f3b5445be87c5a8404309426e882f88b9486a5de94e1ab5fb94fd4b92bdb0699",
    "ef8c2ab982372e4823799323469b59e912ab112f639751e0079c33868fe286f0",
)

KNOWN_SCRIPTS: Mapping[str, ScriptHashes] = {
    **dict.fromkeys(("5.1.0", "5.1.1", "5.1.2"), _HASHES_5_1),
    **dict.fromkeys(("5.2.0", "5.2.1", "5.2.2", "5.2.3", "5.2.4", "5.2.5"), _HASHES_5_2),
    **dict.fromkeys(("5.3.0", "5.3.1"), _HASHES_5_3),
}
"""SHA-256 of the two scripts at each Blender release tag, computed from the GitHub mirror."""


def is_sha256(value: object) -> bool:
    """Whether `value` is 64 lowercase hex digits."""
    return isinstance(value, str) and _SHA256.fullmatch(value) is not None


def resolve_hashes(
    version: str, blender_ext_sha256: str | None, tags_sha256: str | None
) -> ScriptHashes:
    """The hashes to check for `version`: explicit values win over `KNOWN_SCRIPTS`.

    Raises `ConfigurationError` when either hash is unknown.
    """
    known = KNOWN_SCRIPTS.get(version)
    blender_ext = blender_ext_sha256 or (known.blender_ext if known else None)
    tags = tags_sha256 or (known.tags if known else None)
    if blender_ext is None or tags is None:
        listed = ", ".join(KNOWN_SCRIPTS)
        raise ConfigurationError(
            f"blender.Toolchain: no known script hashes for Blender {version}; known "
            f"versions: {listed}. Set both blender_ext_sha256 and tags_sha256 to use it"
        )
    return ScriptHashes(blender_ext, tags)


def script_url(version: str, name: str) -> str:
    """Where `name` (`blender_ext.py` or `tags.py`) lives at Blender's `v<version>` tag."""
    return f"{_BASE_URL}/v{version}/{_SCRIPT_PATHS[name]}"


class Downloader(Protocol):
    """Fetches the bytes at a URL.

    Pattern: Strategy (tests pass a fake). Failures are `BuildError`.
    """

    def __call__(self, url: str) -> bytes:
        """Return the body at `url`."""
        ...


class UrllibDownloader:
    """The real `Downloader`: `urllib.request` with a timeout and no custom headers.

    Pattern: Adapter (network errors, including HTTP 404 for an unknown tag and timeouts,
    become `BuildError`).
    """

    def __init__(self, timeout: float = 30.0) -> None:
        self._timeout = timeout

    def __call__(self, url: str) -> bytes:
        try:
            with urllib.request.urlopen(url, timeout=self._timeout) as response:  # noqa: S310
                return response.read()
        except urllib.error.HTTPError as error:
            raise BuildError(f"could not download {url}: HTTP {error.code}") from None
        except urllib.error.URLError as error:
            raise BuildError(f"could not download {url}: {error.reason}") from None
        except (OSError, http.client.HTTPException) as error:
            raise BuildError(f"could not download {url}: {error}") from None


def cache_folder(
    *,
    platform: str,
    home: Path,
    override: str | None = None,
    local_app_data: str | None = None,
    xdg_cache_home: str | None = None,
) -> Path:
    """The cache folder: `override` if set, else the platform's usual place.

    darwin `~/Library/Caches/sedaia-build`, win32 `%LOCALAPPDATA%\\sedaia-build`, otherwise
    `$XDG_CACHE_HOME/sedaia-build` or `~/.cache/sedaia-build`.
    """
    if override:
        return Path(override)
    if platform == "darwin":
        return home / "Library" / "Caches" / "sedaia-build"
    if platform == "win32":
        return Path(local_app_data or home / "AppData" / "Local") / "sedaia-build"
    return Path(xdg_cache_home or home / ".cache") / "sedaia-build"


@dataclass(frozen=True)
class ScriptPaths:
    """Paths of the two scripts, each checked against its SHA-256 just before this was built."""

    blender_ext: Path
    tags: Path


class BlenderScripts:
    """Verified local copies of Blender's `blender_ext.py` and `tags.py`.

    Pattern: Facade over the downloader and the cache. A file is cached by content hash
    (`<cache>/blender-scripts/<sha256>-<name>`), written atomically, and only after its
    download matched the expected hash. A cached file is hashed again on every use; a
    mismatch is reported, never repaired by downloading again.
    """

    def __init__(self, downloader: Downloader, cache: Path) -> None:
        self._downloader = downloader
        self._folder = cache / "blender-scripts"

    def fetch(self, version: str, hashes: ScriptHashes) -> ScriptPaths:
        """Return verified paths for Blender `version`, downloading what is not cached."""
        return ScriptPaths(
            self._one(version, BLENDER_EXT_NAME, hashes.blender_ext),
            self._one(version, TAGS_NAME, hashes.tags),
        )

    def _one(self, version: str, name: str, expected: str) -> Path:
        path = self._folder / f"{expected}-{name}"
        if path.is_file():
            try:
                data = path.read_bytes()
            except OSError as error:
                raise BuildError(f"cannot read cached {name}: {error.strerror or error}") from None
            _check_hash(data, name, version, expected, f" (cached at {path})")
            return path
        data = self._downloader(script_url(version, name))
        _check_hash(data, name, version, expected, "")
        self._store(path, data)
        return path

    def _store(self, path: Path, data: bytes) -> None:
        temporary: str | None = None
        try:
            self._folder.mkdir(parents=True, exist_ok=True)
            handle, temporary = tempfile.mkstemp(dir=self._folder, prefix=".download-")
            with os.fdopen(handle, "wb") as stream:
                stream.write(data)
            os.replace(temporary, path)
            temporary = None
        except OSError as error:
            raise BuildError(f"cannot cache {path.name}: {error.strerror or error}") from None
        finally:
            if temporary is not None:
                Path(temporary).unlink(missing_ok=True)


def _check_hash(data: bytes, name: str, version: str, expected: str, where: str) -> None:
    actual = hashlib.sha256(data).hexdigest()
    if actual != expected:
        raise BuildError(
            f"{name} for Blender {version} does not match its SHA-256{where}: "
            f"expected {expected}, got {actual}"
        )


def _tail(text: str) -> str:
    lines = [line for line in text.strip().splitlines() if line.strip()]
    return "\n".join(lines[-_TAIL_LINES:])


def run_tool(command_runner: CommandRunner, argv: Sequence[str], what: str) -> str:
    """Run `argv`; return its output, or raise `BuildError` for a failure to start or exit.

    The error carries the last lines of stderr (stdout if stderr is empty).
    """
    try:
        result = command_runner(argv)
    except OSError as error:
        raise BuildError(f"could not run {what}: {error.strerror or error}") from None
    if result.returncode != 0:
        detail = _tail(result.stderr) or _tail(result.stdout)
        message = f"{what} failed with exit code {result.returncode}"
        raise BuildError(f"{message}:\n{detail}" if detail else message)
    return "\n".join(part for part in (result.stdout.strip(), result.stderr.strip()) if part)


class BuildRunner(Protocol):
    """Validates and builds an extension source folder.

    Pattern: Strategy. Each method returns the tool's output and raises `BuildError`.
    """

    def validate(self, source: Path) -> str:
        """Check the extension in `source` (with its `blender_manifest.toml`)."""
        ...

    def build(self, source: Path, output_dir: Path, package: Path | None) -> str:
        """Build into `output_dir`, or to the file `package` when it is given."""
        ...


def _output_args(output_dir: Path, package: Path | None) -> list[str]:
    if package is not None:
        return ["--output-filepath", str(package)]
    return ["--output-dir", str(output_dir)]


class StandaloneRunner:
    """Runs the downloaded `blender_ext.py` with this Python, without Blender.

    Pattern: Strategy (a `BuildRunner`). The scripts are fetched and hash-checked on each
    call, before the command runs.
    """

    def __init__(
        self,
        scripts: BlenderScripts,
        command_runner: CommandRunner,
        version: str,
        hashes: ScriptHashes,
        python: str | None = None,
    ) -> None:
        self._scripts = scripts
        self._run = command_runner
        self._version = version
        self._hashes = hashes
        self._python = sys.executable if python is None else python

    def validate(self, source: Path) -> str:
        paths = self._scripts.fetch(self._version, self._hashes)
        argv = self._base(paths, "validate") + [str(source)]
        return run_tool(self._run, argv, f"{BLENDER_EXT_NAME} validate")

    def build(self, source: Path, output_dir: Path, package: Path | None) -> str:
        paths = self._scripts.fetch(self._version, self._hashes)
        argv = self._base(paths, "build") + ["--source-dir", str(source)]
        argv += _output_args(output_dir, package)
        return run_tool(self._run, argv, f"{BLENDER_EXT_NAME} build")

    def _base(self, paths: ScriptPaths, command: str) -> list[str]:
        return [
            self._python,
            "-I",
            str(paths.blender_ext),
            command,
            "--valid-tags",
            str(paths.tags),
        ]


class BlenderRunner:
    """Runs a local Blender's own `extension` command; downloads nothing.

    Pattern: Strategy (a `BuildRunner`). `blender --version` is checked against the pin
    before each command.
    """

    def __init__(self, blender_path: str, command_runner: CommandRunner, version: str) -> None:
        self._blender = blender_path
        self._run = command_runner
        self._version = version

    def validate(self, source: Path) -> str:
        self._check_version()
        return run_tool(self._run, self._base("validate") + [str(source)], "blender extension validate")

    def build(self, source: Path, output_dir: Path, package: Path | None) -> str:
        self._check_version()
        argv = self._base("build") + ["--source-dir", str(source)]
        argv += _output_args(output_dir, package)
        return run_tool(self._run, argv, "blender extension build")

    def _base(self, command: str) -> list[str]:
        return [self._blender, "--factory-startup", "--command", "extension", command]

    def _check_version(self) -> None:
        output = run_tool(self._run, [self._blender, "--version"], "blender --version")
        first = output.splitlines()[0] if output else ""
        found = _VERSION_LINE.match(first)
        if found is None:
            raise BuildError(f"could not read the Blender version from {first!r}")
        if found.group(1) != self._version:
            raise BuildError(
                f"Blender {found.group(1)} found, but blender.Toolchain.blender is "
                f"{self._version}"
            )
