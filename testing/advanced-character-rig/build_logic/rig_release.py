"""The rig's part of a release: its version, its `.blend` file and how both reach the release.

Pattern: Builder (`RigRelease` is configured field by field and validated as it is set,
through `sedrix.config`) and Strategy (it is a plugin: `project.apply(RigRelease)`
wires the shared `release.Release` and `changelog.Changelog` configurations). Every value
it adds to them, the attached `.blend` path included, is a `Lazy`, so nothing is read until
a task resolves it.
"""

from dataclasses import dataclass
from pathlib import PurePosixPath
from typing import TYPE_CHECKING, cast

from sedrix import Version, lazy
from sedrix.config import Validated, non_empty_text, setting
from sedrix.errors import ConfigurationError
from sedrix.plugins import changelog, release
from sedrix.plugins.blender import Extension

if TYPE_CHECKING:
    from sedrix import Project


def _version(value: object) -> None:
    if not isinstance(value, Version):
        raise ValueError("must be a Version")


def _blend_path(value: object) -> None:
    non_empty_text(value)
    text = cast(str, value)
    path = PurePosixPath(text.replace("\\", "/"))
    if path.is_absolute() or text.startswith("/") or ".." in path.parts:
        raise ValueError("must be a relative path inside the project, without a leading slash")


@dataclass
class RigRelease(Validated):
    """The rig version and `.blend` file that ship together with the extension.

    The rig and the extension keep separate version numbers but ship in one release. The
    rig version names the release (tag `r<version>`); the release is a pre-release when
    either version has a pre-release part. `apply` adds one lazy entry to
    `release.Release.artifacts` that reads `blend` when the release plan is made, so the
    attached file always follows the latest `blend`.
    """

    label = "RigRelease"

    version: Version = setting(_version, required=True)
    blend: str = setting(_blend_path, required=True)

    @classmethod
    def apply(cls, project: "Project") -> None:
        """Apply the release and changelog plugins and wire the rig into them."""
        project.apply(release.Release, changelog.Changelog)
        rig = project.config(cls)

        def rig_version() -> Version:
            return rig.require_version()

        def extension() -> Extension:
            return project.config(Extension)

        def extension_version() -> Version:
            found = extension().version
            if found is None:
                raise ConfigurationError("blender.Extension.version: must be set")
            return found

        def extension_name() -> str:
            found = extension().name
            if found is None:
                raise ConfigurationError("blender.Extension.name: must be set")
            return found

        shipped = project.config(release.Release)
        shipped.tag = lazy(lambda: f"r{rig_version()}")
        shipped.title = lazy(
            lambda: f"SACR {rig_version().display} + Interface {extension_version().display}"
        )
        shipped.versions.append(lazy(rig_version))
        shipped.artifacts.append(lazy(rig.require_blend))
        shipped.outputs["rig_version"] = lazy(lambda: str(rig_version()))
        shipped.notes = changelog.notes(project)
        project.config(changelog.Changelog).sections = [
            changelog.Section(
                "## R{version}", lazy(rig_version), title=lazy(lambda: f"Rig {rig_version().display}")
            ),
            changelog.Section(
                "## [{version}]",
                lazy(extension_version),
                title=lazy(lambda: f"{extension_name()} {extension_version().display}"),
            ),
        ]

    def require_blend(self) -> str:
        """The `.blend` path, or a `ConfigurationError` if `build.py` never set it."""
        if self.blend is None:
            raise ConfigurationError("RigRelease.blend: must be set")
        return self.blend

    def require_version(self) -> Version:
        """The rig version, or a `ConfigurationError` if `build.py` never set it."""
        if self.version is None:
            raise ConfigurationError("RigRelease.version: must be set")
        return self.version
