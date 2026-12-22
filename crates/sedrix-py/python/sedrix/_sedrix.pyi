from pathlib import Path

class SedrixChild:
    @property
    def name(self) -> str: ...
    @property
    def path(self) -> Path:
        """The child's directory, relative to the project root."""
        ...

class Plugins:
    @property
    def index(self) -> list[str]: ...

class Cache:
    @property
    def enabled(self) -> bool: ...
    @property
    def dir(self) -> str: ...

class Daemon:
    @property
    def enabled(self) -> bool: ...
    @property
    def idle_timeout(self) -> int:
        """Idle timeout in minutes."""
        ...

class PythonSettings:
    @property
    def requires_python(self) -> str | None:
        """Supported Python versions, such as ">=3.11"."""
        ...
    @property
    def classifiers(self) -> list[str] | None: ...
    @property
    def scripts(self) -> dict[str, str] | None:
        """Console commands, from command name to "module:function"."""
        ...
    @property
    def dynamic(self) -> list[str] | None:
        """Metadata keys supplied by the build instead of the settings file."""
        ...

class SedrixProject:
    def __init__(self) -> None:
        """A project with every field at its default."""
        ...
    @staticmethod
    def from_toml(contents: str) -> SedrixProject:
        """Parse the text of a settings.sedrix.toml. Raises ValueError if invalid."""
        ...
    @property
    def name(self) -> str | None: ...
    @property
    def description(self) -> str | None: ...
    @property
    def version(self) -> str | None:
        """The package version, not a pinned Sedrix wrapper version."""
        ...
    @property
    def readme(self) -> str | dict[str, str] | None:
        """A path, or a table with "file" or "text" and maybe "content-type"."""
        ...
    @property
    def license(self) -> str | dict[str, str] | None:
        """An SPDX expression, or a table with "file" or "text"."""
        ...
    @property
    def build_logic(self) -> str: ...
    @property
    def include(self) -> list[str | SedrixChild]:
        """The child projects of this build: globs, or children with explicit names."""
        ...
    @property
    def python(self) -> PythonSettings: ...
    @property
    def plugins(self) -> Plugins: ...
    @property
    def cache(self) -> Cache: ...
    @property
    def daemon(self) -> Daemon: ...
