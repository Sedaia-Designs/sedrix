"""Semantic versions.

Pattern: none (small value type).
"""

import re
from functools import total_ordering
from typing import Any, final, override

from sedaia_build.errors import VersionError

# The official pattern from https://semver.org, with named groups.
SEMVER = re.compile(
    r"^(?P<major>0|[1-9]\d*)\.(?P<minor>0|[1-9]\d*)\.(?P<patch>0|[1-9]\d*)"
    r"(?:-(?P<prerelease>(?:0|[1-9]\d*|\d*[a-zA-Z-][0-9a-zA-Z-]*)"
    r"(?:\.(?:0|[1-9]\d*|\d*[a-zA-Z-][0-9a-zA-Z-]*))*))?"
    r"(?:\+(?P<build>[0-9a-zA-Z-]+(?:\.[0-9a-zA-Z-]+)*))?$",
    re.ASCII,  # `\d` would otherwise accept non-ASCII digits such as '١'.
)

type _Identifier = tuple[int, int, str]
type _Key = tuple[int, int, int, int, tuple[_Identifier, ...]]


def _identifier(text: str) -> _Identifier:
    """Numeric identifiers compare as numbers and sort before alphanumeric ones."""
    if text.isdigit():
        return (0, int(text), "")
    return (1, 0, text)


@final
@total_ordering
class Version:
    """An immutable semantic version ordered by semver precedence.

    Pattern: none (small value type). Build metadata is ignored for equality,
    hashing and ordering.
    """

    __slots__ = ("_text", "_major", "_minor", "_patch", "_prerelease", "_build", "_key")

    _text: str
    _major: int
    _minor: int
    _patch: int
    _prerelease: str | None
    _build: str | None
    _key: _Key

    def __init__(self, text: str) -> None:
        match = SEMVER.fullmatch(text)
        if match is None:
            raise VersionError(f"{text!r} is not a semantic version")
        major, minor, patch = int(match["major"]), int(match["minor"]), int(match["patch"])
        prerelease: str | None = match["prerelease"]
        identifiers = tuple(_identifier(part) for part in prerelease.split(".")) if prerelease else ()
        # A release sorts after any of its pre-releases.
        key: _Key = (major, minor, patch, 0 if prerelease else 1, identifiers)
        setter = object.__setattr__
        setter(self, "_text", text)
        setter(self, "_major", major)
        setter(self, "_minor", minor)
        setter(self, "_patch", patch)
        setter(self, "_prerelease", prerelease)
        setter(self, "_build", match["build"])
        setter(self, "_key", key)

    @property
    def major(self) -> int:
        return self._major

    @property
    def minor(self) -> int:
        return self._minor

    @property
    def patch(self) -> int:
        return self._patch

    @property
    def prerelease(self) -> str | None:
        """The pre-release part (`rc.4` in `7.5.0-rc.4`), or `None`."""
        return self._prerelease

    @property
    def build(self) -> str | None:
        """The build metadata (`build.1` in `7.5.0+build.1`), or `None`."""
        return self._build

    @property
    def is_prerelease(self) -> bool:
        return self._prerelease is not None

    @property
    def display(self) -> str:
        """The version written for people.

        `7.5.0-rc.4` -> `7.5.0 RC4`, `4.0.0-beta.1` -> `4.0.0 Beta 1`, and
        `4.0.0` -> `4.0.0`. Build metadata is dropped.
        """
        core = f"{self._major}.{self._minor}.{self._patch}"
        if self._prerelease is None:
            return core
        label, _, number = self._prerelease.partition(".")
        if label.lower() == "rc":
            return f"{core} RC{number}"
        words = [label.capitalize(), *number.split(".")] if number else [label.capitalize()]
        return f"{core} {' '.join(words)}"

    @property
    def base(self) -> "Version":
        """This version without its pre-release and build parts: `7.5.0-rc.4` -> `7.5.0`."""
        return Version(f"{self._major}.{self._minor}.{self._patch}")

    @override
    def __setattr__(self, name: str, value: Any) -> None:
        raise AttributeError(f"{type(self).__name__} is immutable")

    @override
    def __delattr__(self, name: str) -> None:
        raise AttributeError(f"{type(self).__name__} is immutable")

    @override
    def __str__(self) -> str:
        return self._text

    @override
    def __repr__(self) -> str:
        return f"Version({self._text!r})"

    @override
    def __hash__(self) -> int:
        return hash(self._key)

    @override
    def __eq__(self, other: object) -> bool:
        if not isinstance(other, Version):
            return NotImplemented
        return self._key == other._key

    def __lt__(self, other: object) -> bool:
        if not isinstance(other, Version):
            return NotImplemented
        return self._key < other._key
