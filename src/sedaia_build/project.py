"""The project model: configuration, plugins, tasks and runs.

Pattern: Facade (`Project`), Builder (`Project.configure`), Strategy (`Plugin`).
"""

import dataclasses
import os
import time
from collections.abc import Callable, Generator, Iterable
from contextlib import AbstractContextManager, contextmanager
from pathlib import Path
from typing import Any, Protocol, cast

from sedaia_build.errors import ConfigurationError
from sedaia_build.tasks import (
    Task,
    TaskListener,
    TaskRegistry,
    TaskRunner,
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
    ) -> None:
        self.root = Path(build_file).resolve().parent
        self._clock = clock
        self._registry = TaskRegistry()
        self._listeners: list[TaskListener] = []
        self._configs: dict[type, object] = {}
        self._applied: list[Plugin] = []

    @property
    def tasks(self) -> TaskRegistry:
        """The task registry, for listing."""
        return self._registry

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

    def task(
        self,
        name: str | None = None,
        *,
        depends_on: Iterable[str] = (),
        description: str = "",
    ) -> Callable[[Callable[[], None]], Callable[[], None]]:
        """Decorator registering a zero-argument callable as a task; returns it unchanged."""
        dependencies = tuple(depends_on)

        def decorator(fn: Callable[[], None]) -> Callable[[], None]:
            task_name = name if name is not None else getattr(fn, "__name__").replace("_", "-")
            self._registry.add(Task(task_name, fn, dependencies, description))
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

    def run(self, *names: str) -> None:
        """Run the named tasks and their dependencies."""
        runner = TaskRunner(self._registry, tuple(self._listeners), self._clock)
        runner.run(names)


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
