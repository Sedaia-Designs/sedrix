"""Environment keys and secrets, and the sources they are read from.

Patterns: Strategy (`EnvSource` and `CommandRunner` are interchangeable behaviour a test
swaps), Adapter (`DotEnvSource` and `KeychainSource` turn a file and a command's output into
values and into the tool's own errors), Facade (`Environment` gives `Project` one small API
over declarations, sources, CI masking and redaction).

A secret's value leaves this module only through `Secret.reveal()`, plus one deliberate
line, `::add-mask::<value>`, written when CI flags are set.
"""

import dataclasses
import os
import re
import subprocess
import sys
from collections.abc import Callable, Iterable, Iterator, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Protocol, SupportsIndex, TextIO, override

from sedaia_build.errors import (
    ConfigurationError,
    EnvError,
    MissingKeysError,
    SecretLeakError,
)
from sedaia_build.lazy import Lazy

NO_DEFAULT: Any = object()
"""Marks "no default" for `Environment.env`, since `None` is a valid default."""

KEYCHAIN_SERVICE = "sedaia-build"
KEY_PATTERN = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")
CI_FLAGS = ("GITHUB_ACTIONS", "FORGEJO_ACTIONS")
_MASK = "***"
_TRUE = frozenset({"true", "1", "yes", "on"})
_FALSE = frozenset({"false", "0", "no", "off"})


class EnvSource(Protocol):
    """A place a key's value can come from.

    Pattern: Strategy. `name` is what the `env` task reports.
    """

    name: str

    def lookup(self, key: str) -> str | None:
        """Return the value of `key`, or `None` if this source does not have it."""
        ...


@dataclass(frozen=True)
class CommandResult:
    """The exit code and output of a finished command (`stderr` is empty if not captured)."""

    returncode: int
    stdout: str
    stderr: str = ""


class CommandRunner(Protocol):
    """Runs an argument list without a shell.

    Pattern: Strategy (tests pass a fake).
    """

    def __call__(self, argv: Sequence[str]) -> CommandResult:
        """Run `argv` and return its exit code and output."""
        ...


def run_command(argv: Sequence[str]) -> CommandResult:
    """The real `CommandRunner`: `subprocess.run` with captured output and no shell."""
    completed = subprocess.run(list(argv), capture_output=True, text=True, check=False)
    return CommandResult(completed.returncode, completed.stdout, completed.stderr)


class MappingSource:
    """Values from a mapping; the process environment by default.

    Pattern: Strategy (an `EnvSource`).
    """

    def __init__(self, mapping: Mapping[str, str], name: str = "environment") -> None:
        self.name = name
        self._mapping = mapping

    def lookup(self, key: str) -> str | None:
        return self._mapping.get(key)


class DotEnvSource:
    """`KEY=value` lines from `.env.local`, read on the first lookup.

    Pattern: Adapter (file text to values; problems become `ConfigurationError`). A missing
    file has no keys. Blank lines and `#` lines are skipped, `export ` is optional, the
    value is stripped and one pair of matching quotes removed; there are no escapes or
    interpolation. An error names the file and line number, never the line.
    """

    def __init__(self, path: Path) -> None:
        self.name = path.name
        self._path = path
        self._values: dict[str, str] | None = None

    def lookup(self, key: str) -> str | None:
        if self._values is None:
            self._values = self._read()
        return self._values.get(key)

    def _read(self) -> dict[str, str]:
        try:
            text = self._path.read_text(encoding="utf-8")
        except FileNotFoundError:
            return {}
        except (OSError, UnicodeDecodeError):
            raise ConfigurationError(f"cannot read {self._path}") from None
        values: dict[str, str] = {}
        for number, line in enumerate(text.splitlines(), start=1):
            stripped = line.strip()
            if not stripped or stripped.startswith("#"):
                continue
            if stripped.startswith("export "):
                stripped = stripped[len("export ") :].lstrip()
            key, separator, value = stripped.partition("=")
            key = key.strip()
            if not separator or not KEY_PATTERN.fullmatch(key):
                raise ConfigurationError(f"{self._path}:{number}: not a KEY=value line")
            value = value.strip()
            if len(value) >= 2 and value[0] == value[-1] and value[0] in "'\"":
                value = value[1:-1]
            values[key] = value
        return values


class KeychainSource:
    """Generic passwords in the macOS login Keychain, under the service `sedaia-build`.

    Pattern: Adapter (command output and exit codes to a value or an `EnvError`). Exit 44
    means "not found". Only the key is ever in the command line or in an error.
    """

    name = "keychain"

    def __init__(self, runner: CommandRunner) -> None:
        self._runner = runner

    def lookup(self, key: str) -> str | None:
        argv = ["security", "find-generic-password", "-s", KEYCHAIN_SERVICE, "-a", key, "-w"]
        try:
            result = self._runner(argv)
        except OSError:
            raise EnvError(f"could not run the Keychain lookup for {key}") from None
        if result.returncode == 44:
            return None
        if result.returncode != 0:
            raise EnvError(f"the Keychain lookup for {key} failed")
        return result.stdout.removesuffix("\n")


def bool_flag(value: str) -> bool:
    """Parse true/1/yes/on and false/0/no/off, ignoring case; anything else is an `EnvError`."""
    lowered = value.strip().lower()
    if lowered in _TRUE:
        return True
    if lowered in _FALSE:
        return False
    raise EnvError("the value is not a flag (use true/false, 1/0, yes/no or on/off)")


class Env[T](Lazy[T]):
    """A declared environment key; a `Lazy`, so `resolve()` works on it.

    Pattern: none (a small value type over its `Environment`). A key with a default is
    never missing. Values are ordinary configuration, not secret.
    """

    __slots__ = ("description", "has_default", "key", "_default", "_environment", "_parse")

    def __init__(
        self,
        environment: "Environment",
        key: str,
        default: object,
        parse: Callable[[str], T] | None,
        description: str,
    ) -> None:
        super().__init__(self._compute)
        self.key = key
        self.description = description
        self.has_default = default is not NO_DEFAULT
        self._environment = environment
        self._default = default
        self._parse = parse

    def _compute(self) -> T:
        found = self._environment.find(self.key, secret=False)
        if found is None:
            if self.has_default:
                return self._default  # pyright: ignore[reportReturnType]
            raise MissingKeysError([(self.key, self.description)])
        raw = found[1]
        if self._parse is None:
            return raw  # pyright: ignore[reportReturnType]
        try:
            return self._parse(raw)
        except EnvError as error:
            raise EnvError(f"{self.key}: {error}") from None
        except ValueError:
            raise EnvError(f"{self.key}: the value could not be parsed") from None

    def same_settings(self, default: object, parse: object, description: str) -> bool:
        """Whether declaring the key again with these settings is a repeat, not a conflict."""
        return (
            self.has_default == (default is not NO_DEFAULT)
            and (not self.has_default or self._default == default)
            and self._parse is parse
            and self.description == description
        )

    @override
    def __repr__(self) -> str:
        return f"Env({self.key})"


class Secret:
    """A declared secret. It cannot become text or data by accident.

    Pattern: none (a guarded value type). `str()` and `repr()` show `Secret(KEY=***)`,
    `format()`, f-strings and pickling raise `SecretLeakError`, copies are the same object,
    and `reveal()` is the only way to the value. It is deliberately not a `Lazy`, so `resolve()` never yields the value.
    """

    __slots__ = ("description", "key", "_environment")

    def __init__(self, environment: "Environment", key: str, description: str) -> None:
        self.key = key
        self.description = description
        self._environment = environment

    def reveal(self) -> str:
        """Return the value, resolved through the sources on first use and then cached.

        Raises `MissingKeysError` (naming the key) if no source has it.
        """
        return self._environment.secret_value(self.key)

    @override
    def __str__(self) -> str:
        return f"Secret({self.key}={_MASK})"

    @override
    def __repr__(self) -> str:
        return f"Secret({self.key}={_MASK})"

    @override
    def __format__(self, format_spec: str) -> str:
        raise SecretLeakError(f"secret {self.key} cannot be formatted; use reveal() at the point of use")

    @override
    def __reduce_ex__(self, protocol: SupportsIndex) -> str | tuple[Any, ...]:
        raise SecretLeakError(f"secret {self.key} cannot be pickled or copied by value")

    @override
    def __reduce__(self) -> str | tuple[Any, ...]:
        raise SecretLeakError(f"secret {self.key} cannot be pickled or copied by value")

    def __copy__(self) -> "Secret":
        return self

    def __deepcopy__(self, memo: dict[int, Any]) -> "Secret":
        return self


@dataclass(frozen=True)
class KeyStatus:
    """One line of the `env` task: where a declared key would come from."""

    key: str
    kind: str
    source: str
    description: str


class Environment:
    """The declared keys of one project and the state around resolving them.

    Pattern: Facade over the sources, declarations, CI masking and redaction. Sources, in
    order: the process environment, `.env.local`, the Keychain (secrets only, macOS only),
    then the key's default.
    """

    def __init__(
        self,
        root: Path,
        *,
        environ: Mapping[str, str] | None = None,
        platform: str | None = None,
        runner: CommandRunner | None = None,
        mask_stream: TextIO | None = None,
    ) -> None:
        self._environ = os.environ if environ is None else environ
        self._mask_stream = mask_stream
        shared: list[EnvSource] = [MappingSource(self._environ), DotEnvSource(root / ".env.local")]
        self._env_sources = tuple(shared)
        on_mac = (sys.platform if platform is None else platform) == "darwin"
        keychain: list[EnvSource] = (
            [KeychainSource(run_command if runner is None else runner)] if on_mac else []
        )
        self._secret_sources = tuple(shared + keychain)
        self._declared: dict[str, Env[Any] | Secret] = {}
        self._secret_values: dict[str, str] = {}

    def env(
        self,
        key: str,
        *,
        default: object,
        parse: Callable[[str], Any] | None,
        description: str,
    ) -> Env[Any]:
        """Declare an environment key, or return the identical earlier declaration."""
        _check_key(key)
        existing = self._declared.get(key)
        if existing is None:
            declared = Env(self, key, default, parse, description)
            self._declared[key] = declared
            return declared
        if isinstance(existing, Env) and existing.same_settings(default, parse, description):
            return existing  # pyright: ignore[reportUnknownVariableType]
        raise ConfigurationError(f"environment key {key} is already declared differently")

    def secret(self, key: str, *, description: str) -> Secret:
        """Declare a secret, or return the identical earlier declaration."""
        _check_key(key)
        existing = self._declared.get(key)
        if existing is None:
            declared = Secret(self, key, description)
            self._declared[key] = declared
            return declared
        if isinstance(existing, Secret) and existing.description == description:
            return existing
        raise ConfigurationError(f"environment key {key} is already declared differently")

    def find(self, key: str, *, secret: bool) -> tuple[str, str] | None:
        """Return `(source name, value)` from the first source that has `key`.

        Used for listing and for env values; a secret found here is not masked or remembered.
        """
        for source in self._secret_sources if secret else self._env_sources:
            value = source.lookup(key)
            if value is not None:
                return source.name, value
        return None

    def secret_value(self, key: str) -> str:
        """Resolve a secret, masking it on first resolution; missing raises `MissingKeysError`."""
        value = self._resolve_secret(key)
        if value is None:
            declared = self._declared.get(key)
            description = declared.description if declared is not None else ""
            raise MissingKeysError([(key, description)])
        return value

    def _resolve_secret(self, key: str) -> str | None:
        if key in self._secret_values:
            return self._secret_values[key]
        found = self.find(key, secret=True)
        if found is None:
            return None
        value = found[1]
        self._secret_values[key] = value
        self._mask(value)
        return value

    def _mask(self, value: str) -> None:
        if not any(self._environ.get(flag) for flag in CI_FLAGS):
            return
        stream = sys.stdout if self._mask_stream is None else self._mask_stream
        for line in value.splitlines():
            if line:
                stream.write(f"::add-mask::{line}\n")
        stream.flush()

    def check(self, names: Iterable[str]) -> None:
        """Check that every named key is declared and has a value or a default.

        Undeclared names raise `ConfigurationError`; every key with no value raises one
        `MissingKeysError`. A secret found here is resolved, so it is masked in CI.
        """
        unique = sorted(set(names))
        undeclared = [name for name in unique if name not in self._declared]
        if undeclared:
            raise ConfigurationError("undeclared environment keys: " + ", ".join(undeclared))
        missing: list[tuple[str, str]] = []
        for name in unique:
            declared = self._declared[name]
            if isinstance(declared, Secret):
                present = self._resolve_secret(name) is not None
            else:
                present = declared.has_default or self.find(name, secret=False) is not None
            if not present:
                missing.append((name, declared.description))
        if missing:
            raise MissingKeysError(missing)

    def redact(self, text: str) -> str:
        """Replace each secret value resolved so far with `***`, longest first."""
        for value in sorted(self._secret_values.values(), key=len, reverse=True):
            if value:
                text = text.replace(value, _MASK)
        return text

    def statuses(self) -> list[KeyStatus]:
        """Every declared key, sorted, with where its value would come from."""
        result: list[KeyStatus] = []
        for key in sorted(self._declared):
            declared = self._declared[key]
            is_secret = isinstance(declared, Secret)
            try:
                found = self.find(key, secret=is_secret)
            except EnvError:
                result.append(
                    KeyStatus(key, "secret" if is_secret else "env", "error", declared.description)
                )
                continue
            if found is not None:
                source = found[0]
            elif not is_secret and declared.has_default:
                source = "default"
            else:
                source = "missing"
            result.append(
                KeyStatus(key, "secret" if is_secret else "env", source, declared.description)
            )
        return result

    def listing(self) -> str:
        """The `env` task's text: key, kind, source and description, never a value."""
        statuses = self.statuses()
        if not statuses:
            return "no environment keys declared"
        key_width = max(len(status.key) for status in statuses)
        source_width = max(len(status.source) for status in statuses)
        return "\n".join(
            f"{s.key:<{key_width}}  {s.kind:<6}  {s.source:<{source_width}}  {s.description}".rstrip()
            for s in statuses
        )


def _check_key(key: str) -> None:
    if not KEY_PATTERN.fullmatch(key):
        raise ConfigurationError("environment key names are letters, digits and underscores")


def refuse_secrets(data: object, where: str) -> None:
    """Raise `SecretLeakError` if a `Secret` is anywhere inside `data`.

    Walks dicts (keys and values), lists, tuples, sets, frozensets and dataclass instances.
    The error names `where` and the path, such as `release-plan: secret FORGEJO_TOKEN at
    notes.token`, never the value.
    """
    _walk(data, where, "", set())


def _walk(data: object, where: str, path: str, seen: set[int]) -> None:
    if isinstance(data, Secret):
        raise SecretLeakError(f"{where}: secret {data.key} at {path or '(top level)'}")
    if isinstance(data, (str, bytes, int, float, bool)) or data is None:
        return
    if id(data) in seen:
        return
    seen.add(id(data))
    for child_path, child in _children(data, path):
        _walk(child, where, child_path, seen)


def _children(data: object, path: str) -> Iterator[tuple[str, object]]:
    if isinstance(data, Mapping):
        for key, value in data.items():  # pyright: ignore[reportUnknownVariableType]
            label = key if isinstance(key, str) else "<key>"
            yield (f"{path}.{label}" if path else label), key
            yield (f"{path}.{label}" if path else label), value
    elif isinstance(data, (list, tuple)):
        for index, item in enumerate(data):  # pyright: ignore[reportUnknownVariableType, reportUnknownArgumentType]
            yield f"{path}[{index}]", item
    elif isinstance(data, (set, frozenset)):
        for item in data:  # pyright: ignore[reportUnknownVariableType]
            yield f"{path}[*]", item
    elif dataclasses.is_dataclass(data) and not isinstance(data, type):
        for field in dataclasses.fields(data):
            name = f"{path}.{field.name}" if path else field.name
            yield name, getattr(data, field.name)


def json_default(value: object) -> object:
    """A `json.dumps(default=...)` hook: raises `SecretLeakError` for a `Secret`.

    Any other object it is given gets the `TypeError` `json` itself would raise.
    """
    if isinstance(value, Secret):
        raise SecretLeakError(f"json: secret {value.key} cannot be serialised")
    raise TypeError(f"Object of type {type(value).__name__} is not JSON serializable")
