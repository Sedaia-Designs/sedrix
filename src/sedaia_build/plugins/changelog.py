"""The changelog plugin: release notes cut from a changelog file, and the `changelog` task.

Pattern: Builder (`Changelog` is configured field by field and validated as it is set,
through `sedaia_build.config`), Strategy (`Changelog` is a plugin a project applies, and
`ChangelogReader` is the injected way to read the file), Adapter (`FileChangelogReader` turns
`OSError` and bad UTF-8 into the tool's errors), and Facade (`notes` hands a release a single
lazy string and hides the reading, matching and joining). The matching and joining are pure
functions (`section`, `render_notes`) so tests need no file.
"""

import re
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import TYPE_CHECKING, Protocol

from sedaia_build.config import Validated, setting
from sedaia_build.errors import ChangelogError, ConfigurationError
from sedaia_build.lazy import Lazy, Prop, resolve
from sedaia_build.version import Version

if TYPE_CHECKING:
    from sedaia_build.project import Project

DEFAULT_PATH = "CHANGELOG.md"
PLACEHOLDER = "{version}"

_HEADING = re.compile(r"(#+) +\S[^\r\n]*")


@dataclass(frozen=True)
class Section:
    """One part of the release notes: a changelog heading and an optional title.

    `heading` is a whole heading line, such as `## [{version}]` or `## Unreleased`. When it
    holds `{version}`, `version` is required and fills it with `str(version)`; without the
    placeholder `version` must not be given. `title`, when set, is written above the body as
    a `## <title>` line.
    """

    heading: str
    version: Prop[Version] | None = None
    title: Prop[str] | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.heading, str) or not _HEADING.fullmatch(self.heading):  # pyright: ignore[reportUnnecessaryIsInstance]
            raise ConfigurationError(
                "changelog.Section.heading: must be a heading line starting with '#' and a "
                f"space, such as '## [{{version}}]' (got {self.heading!r})"
            )
        if self.version is not None and not isinstance(self.version, (Version, Lazy)):  # pyright: ignore[reportUnnecessaryIsInstance]
            raise ConfigurationError(
                f"changelog.Section.version: must be a Version or a lazy Version "
                f"(got {self.version!r})"
            )
        if self.title is not None and not isinstance(self.title, (str, Lazy)):  # pyright: ignore[reportUnnecessaryIsInstance]
            raise ConfigurationError(
                f"changelog.Section.title: must be a string or a lazy string (got {self.title!r})"
            )
        if PLACEHOLDER in self.heading and self.version is None:
            raise ConfigurationError(
                f"changelog.Section.version: required because the heading {self.heading!r} "
                f"contains {PLACEHOLDER}"
            )
        if PLACEHOLDER not in self.heading and self.version is not None:
            raise ConfigurationError(
                f"changelog.Section.version: given, but the heading {self.heading!r} has no "
                f"{PLACEHOLDER} to fill"
            )


def _relative_path(value: object) -> None:
    if not isinstance(value, str):
        raise ValueError("must be a string")
    if not value.strip():
        raise ValueError("must not be empty")
    path = PurePosixPath(value.replace("\\", "/"))
    if path.is_absolute() or Path(value).is_absolute() or ".." in path.parts:
        raise ValueError("must be a relative path inside the project")


def _sections(value: object) -> None:
    if not isinstance(value, list):
        raise ValueError("must be a list")
    for item in value:  # pyright: ignore[reportUnknownVariableType]
        if not isinstance(item, Section):
            raise ValueError(f"must hold only Section values, found {item!r}")


@dataclass
class Changelog(Validated):
    """Where the changelog is and which sections make the release notes.

    Pattern: Builder. `project.apply(changelog.Changelog)` registers the `changelog` task.
    """

    label = "changelog.Changelog"

    path: str = setting(_relative_path, default=DEFAULT_PATH)
    sections: list[Section] = setting(_sections, default_factory=list)

    @classmethod
    def apply(cls, project: "Project") -> None:
        """Register the `changelog` task on `project`."""
        register_changelog_task(project, FileChangelogReader())


class ChangelogReader(Protocol):
    """Where the changelog text comes from.

    Pattern: Strategy (tests swap in a fake).
    """

    def read(self, path: Path) -> str | None:
        """The text at `path`, or `None` if there is no such file."""
        ...


class FileChangelogReader:
    """The real file system, decoded as UTF-8.

    Pattern: Adapter (turns `OSError` and undecodable bytes into `ChangelogError`).
    """

    def read(self, path: Path) -> str | None:
        try:
            return path.read_bytes().decode("utf-8")
        except (FileNotFoundError, IsADirectoryError):
            return None
        except UnicodeDecodeError:
            raise ChangelogError(f"{path.name} is not valid UTF-8") from None
        except OSError as error:
            raise ChangelogError(f"cannot read {path.name}: {error.strerror or error}") from None


def section(text: str, heading: str) -> str | None:
    """The stripped body under `heading` in `text`, or `None` if there is no such heading.

    A line matches when it starts with `heading` followed by whitespace or the end of the
    line, so a date may follow it. The body runs to the next heading with the same or fewer
    `#`s (a deeper heading belongs to the body).
    """
    match = _HEADING.fullmatch(heading)
    if match is None:
        raise ValueError(f"not a heading line: {heading!r}")
    level = len(match.group(1))
    opening = re.compile(rf"{re.escape(heading)}(?:\s|$)")
    closing = re.compile(rf"#{{1,{level}}}(?:\s|$)")
    lines = text.splitlines()
    for start, line in enumerate(lines):
        if opening.match(line):
            break
    else:
        return None
    body: list[str] = []
    for line in lines[start + 1 :]:
        if closing.match(line):
            break
        body.append(line)
    return "\n".join(body).strip()


def _candidates(entry: Section) -> list[str]:
    """The headings to try for `entry`: its version first, then the final version's."""
    if entry.version is None:
        return [entry.heading]
    version = resolve(entry.version)
    if not isinstance(version, Version):  # pyright: ignore[reportUnnecessaryIsInstance]
        raise ConfigurationError(
            f"changelog.Section.version: must resolve to a Version (got {version!r})"
        )
    found = [entry.heading.replace(PLACEHOLDER, str(version))]
    if str(version.base) != str(version):
        found.append(entry.heading.replace(PLACEHOLDER, str(version.base)))
    return found


def _title(entry: Section) -> str | None:
    if entry.title is None:
        return None
    title = resolve(entry.title)
    if not isinstance(title, str):  # pyright: ignore[reportUnnecessaryIsInstance]
        raise ConfigurationError(
            f"changelog.Section.title: must resolve to a string (got {title!r})"
        )
    return title


def render_notes(text: str, sections: Sequence[Section], name: str = DEFAULT_PATH) -> str:
    """The release notes for `sections`, cut from the changelog `text` called `name`.

    Each part is its body, under a `## <title>` line when the section has a title, ending in
    a newline; parts are separated by one blank line. Raises `ChangelogError` naming every
    heading tried when a section is missing, or the heading when its body is empty.
    """
    parts: list[str] = []
    for entry in sections:
        candidates = _candidates(entry)
        for heading in candidates:
            body = section(text, heading)
            if body is None:
                continue
            if not body:
                raise ChangelogError(f"{name} section '{heading}' is empty")
            break
        else:
            tried = " or ".join(repr(heading) for heading in candidates)
            raise ChangelogError(f"{name} has no {tried} section")
        title = _title(entry)
        parts.append((f"## {title}\n\n" if title else "") + body + "\n")
    return "\n".join(parts)


def changelog_path(root: Path, config: Changelog) -> Path:
    """`<root>/<path>`, which must resolve inside `root` (a symlink may not lead out)."""
    resolved = (root / config.path).resolve()
    if not resolved.is_relative_to(root.resolve()):
        raise ConfigurationError(
            f"{config.label}.path: must resolve inside the project (got {config.path!r})"
        )
    return resolved


def _release_notes(project: "Project", reader: ChangelogReader) -> str:
    config = project.config(Changelog)
    config.validate_all()
    if not config.sections:
        raise ConfigurationError(f"{config.label}.sections: no sections are configured")
    path = changelog_path(project.root, config)
    text = reader.read(path)
    if text is None:
        raise ChangelogError(f"{config.path} not found")
    return render_notes(text, config.sections, config.path)


def notes(project: "Project", reader: ChangelogReader | None = None) -> Lazy[str]:
    """The joined release notes as a lazy string.

    Nothing is read while `build.py` runs: the configuration, the versions, the titles and
    the file are all looked at on the first `get()`. `reader` defaults to the file system.
    """
    chosen = FileChangelogReader() if reader is None else reader
    return Lazy(lambda: _release_notes(project, chosen))


def register_changelog_task(project: "Project", reader: ChangelogReader) -> None:
    """Register the `changelog` task on `project`, reading the file through `reader`."""

    @project.task("changelog", description="Print the release notes from the changelog")
    def changelog() -> None:
        print(_release_notes(project, reader), end="")
