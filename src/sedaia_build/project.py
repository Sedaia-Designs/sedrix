"""The project model: configuration, plugins, tasks and runs.

Pattern: Facade (`Project`), Builder (`Project.configure`), Strategy (`Plugin`).
"""

import dataclasses
import os
import time
from collections.abc import Callable, Generator, Iterable, Mapping
from contextlib import AbstractContextManager, contextmanager
from pathlib import Path
from typing import Any, Protocol, TextIO, cast, overload

from sedaia_build.env import (
    NO_DEFAULT,
    CommandRunner,
    Env,
    Environment,
    Secret,
)
from sedaia_build.errors import ConfigurationError
from sedaia_build.tasks import (
    Option,
    Task,
    TaskListener,
    TaskRegistry,
    TaskRunner,
    TaskView,
)


class Plugin(Protocol):
    """Anything with `apply(project)`: a class with a classmethod, or an instance.

    Pattern: Strategy (interchangeable behaviour a project applies to itself).
    """

    def apply(self, project: "Project") -> None:
        """Register configuration types and tasks on `project`."""
        ...


class Project:
    """One build: its root folder, configuration, tasks and listeners.

    Pattern: Facade over the task registry, runner and configuration store.
    """

    def __init__(
        self,
        build_file: str | os.PathLike[str],
        *,
        clock: Callable[[], float] = time.perf_counter,
        environ: Mapping[str, str] | None = None,
        platform: str | None = None,
        command_runner: CommandRunner | None = None,
        mask_stream: TextIO | None = None,
    ) -> None:
        self.root = Path(build_file).resolve().parent
        self._clock = clock
        self._registry = TaskRegistry()
        self._view = TaskView(self._registry)
        self._runner: TaskRunner | None = None
        self._listeners: list[TaskListener] = []
        self._configs: dict[type, object] = {}
        self._applied: list[Plugin] = []
        self._environment = Environment(
            self.root,
            environ=environ,
            platform=platform,
            runner=command_runner,
            mask_stream=mask_stream,
        )
        self._registry.add(
            Task("env", self._print_environment, description="List environment keys and secrets")
        )

    @property
    def tasks(self) -> TaskView:
        """A read-only view of the registered tasks; register through `task`."""
        return self._view

    def apply(self, *plugins: Plugin) -> None:
        """Apply each plugin once; one already applied (by identity) is skipped."""
        for plugin in plugins:
            if any(plugin is applied for applied in self._applied):
                continue
            self._applied.append(plugin)
            plugin.apply(self)

    def configure[T](self, kind: type[T]) -> AbstractContextManager[T]:
        """Yield the one instance of dataclass `kind`, creating it on first use.

        Pattern: Builder. The instance starts from working defaults and the `with` body
        edits it; exceptions in the body propagate untouched.
        """
        return _yielding(self.config(kind))

    def config[T](self, kind: type[T]) -> T:
        """Return the instance `configure(kind)` yields, without a `with`."""
        _require_dataclass(kind)
        if kind not in self._configs:
            self._configs[kind] = _create(kind)
        return cast(T, self._configs[kind])

    @overload
    def env(self, key: str, *, description: str = "") -> Env[str]: ...

    @overload
    def env(self, key: str, *, default: str, description: str = "") -> Env[str]: ...

    @overload
    def env(self, key: str, *, default: None, description: str = "") -> Env[str | None]: ...

    @overload
    def env[T](
        self, key: str, *, parse: Callable[[str], T], description: str = ""
    ) -> Env[T]: ...

    @overload
    def env[T, D](
        self, key: str, *, default: D, parse: Callable[[str], T], description: str = ""
    ) -> Env[T | D]: ...

    def env(
        self,
        key: str,
        *,
        default: object = NO_DEFAULT,
        parse: Callable[[str], Any] | None = None,
        description: str = "",
    ) -> Env[Any]:
        """Declare environment key `key`; the same key declared the same way returns one `Env`."""
        return self._environment.env(key, default=default, parse=parse, description=description)

    def secret(self, key: str, *, description: str = "") -> Secret:
        """Declare secret `key`; its value is only reachable through `Secret.reveal()`."""
        return self._environment.secret(key, description=description)

    def redact(self, text: str) -> str:
        """Replace every secret value resolved so far in `text` with `***`."""
        return self._environment.redact(text)

    def task(
        self,
        name: str | None = None,
        *,
        depends_on: Iterable[str] = (),
        description: str = "",
        env: Iterable[str] = (),
        secrets: Iterable[str] = (),
        options: Iterable[Option] = (),
        secrets_from: Iterable[type] = (),
    ) -> Callable[[Callable[[], None]], Callable[[], None]]:
        """Decorator registering a zero-argument callable as a task; returns it unchanged.

        `options` declares the boolean flags the task accepts; read them with `option`.
        `secrets_from` names configuration types; when a run is planned, the key of every
        `Secret` held directly in a field of their instances is checked like `secrets`.
        """
        dependencies = tuple(depends_on)
        flags = tuple(options)
        names = [flag.name for flag in flags]
        duplicates = sorted({flag for flag in names if names.count(flag) > 1})
        if duplicates:
            listed = ", ".join(repr(flag) for flag in duplicates)
            raise ConfigurationError(f"duplicate task options: {listed}")
        requires = tuple(dict.fromkeys([*env, *secrets]))
        config_types = tuple(dict.fromkeys(secrets_from))

        def decorator(fn: Callable[[], None]) -> Callable[[], None]:
            task_name = name if name is not None else getattr(fn, "__name__").replace("_", "-")
            self._registry.add(
                Task(task_name, fn, dependencies, description, requires, flags, config_types)
            )
            return fn

        return decorator

    def subscribe(self, listener: TaskListener) -> Callable[[], None]:
        """Add `listener`; the returned callable removes it (calling it again is harmless)."""
        self._listeners.append(listener)

        def unsubscribe() -> None:
            for index, existing in enumerate(self._listeners):
                if existing is listener:
                    del self._listeners[index]
                    return

        return unsubscribe

    def option(self, name: str) -> bool:
        """Whether the running task was given flag `name`.

        Flags apply only to the task they were given to, not to its dependencies. Raises
        `ConfigurationError` outside a run or for a flag the running task did not declare.
        """
        if self._runner is None:
            raise ConfigurationError("options can only be read while a task runs")
        return self._runner.option(name)

    def run(self, *names: str, options: Mapping[str, Iterable[str]] | None = None) -> None:
        """Run the named tasks and their dependencies.

        `options` maps a task name to the flags it was given. A flag the task did not
        declare, or flags for a task not among `names`, raise `ConfigurationError` before
        anything runs.
        """
        runner = TaskRunner(
            self._registry,
            tuple(self._listeners),
            self._clock,
            check_keys=self._environment.check,
            redact=self._environment.redact,
            config_keys=self._secret_keys_of,
        )
        previous = self._runner
        self._runner = runner
        try:
            runner.run(names, options)
        finally:
            self._runner = previous

    def _secret_keys_of(self, kind: type) -> list[str]:
        _require_dataclass(kind)
        config = self.config(cast(type[object], kind))
        return [
            value.key
            for field in dataclasses.fields(cast(Any, config))
            if isinstance(value := getattr(config, field.name, None), Secret)
        ]

    def _print_environment(self) -> None:
        print(self._environment.listing())


@contextmanager
def _yielding[T](value: T) -> Generator[T]:
    yield value


def _require_dataclass(kind: object) -> None:
    if not isinstance(kind, type) or not dataclasses.is_dataclass(kind):
        raise ConfigurationError(f"{kind!r} is not a dataclass type")


def _create[T](kind: type[T]) -> T:
    required = [
        field.name
        for field in dataclasses.fields(cast(Any, kind))
        if field.init
        and field.default is dataclasses.MISSING
        and field.default_factory is dataclasses.MISSING
    ]
    if required:
        raise ConfigurationError(
            f"{kind.__qualname__} has required fields: {', '.join(required)}"
        )
    return kind()
