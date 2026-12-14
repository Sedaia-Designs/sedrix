"""Tasks, their registry and the runner that executes them.

Pattern: Observer (`TaskRunner` is the producer; listeners are plain callbacks and the
runner never imports them). `Task` and the events are dataclasses.
"""

import graphlib
import heapq
from collections.abc import Callable, Iterable, Iterator, Sequence
from dataclasses import dataclass

from sedaia_build.errors import (
    ConfigurationError,
    SedaiaBuildError,
    TaskCycleError,
    TaskFailedError,
)


@dataclass(frozen=True)
class Task:
    """A named zero-argument action and the names of the tasks it needs first."""

    name: str
    action: Callable[[], None]
    depends_on: tuple[str, ...] = ()
    description: str = ""
    requires: tuple[str, ...] = ()


@dataclass(frozen=True)
class TaskStarted:
    """A task is about to run."""

    name: str


@dataclass(frozen=True)
class TaskFinished:
    """A task returned normally after `seconds`."""

    name: str
    seconds: float


@dataclass(frozen=True)
class TaskFailed:
    """A task raised; `message` describes the error."""

    name: str
    message: str


@dataclass(frozen=True)
class RunFinished:
    """A run ended; `ok` is false when a task failed."""

    ok: bool


type TaskEvent = TaskStarted | TaskFinished | TaskFailed | RunFinished
type TaskListener = Callable[[TaskEvent], None]


def _identity(text: str) -> str:
    return text


def _no_check(names: Iterable[str]) -> None:
    del names


class TaskRegistry:
    """Tasks by name.

    Pattern: none (a small keyed collection). Unknown dependency names are not checked
    here, so tasks may be registered in any order; `TaskRunner` checks when it plans.
    """

    def __init__(self) -> None:
        self._tasks: dict[str, Task] = {}

    def add(self, task: Task) -> None:
        """Register `task`; a name already taken raises `ConfigurationError`."""
        if task.name in self._tasks:
            raise ConfigurationError(f"task {task.name!r} is already registered")
        self._tasks[task.name] = task

    def get(self, name: str) -> Task:
        """Return the task called `name`; raises `ConfigurationError` if there is none."""
        try:
            return self._tasks[name]
        except KeyError:
            raise ConfigurationError(f"unknown task {name!r}") from None

    def __contains__(self, name: object) -> bool:
        return name in self._tasks

    def all(self) -> list[Task]:
        """Every task, sorted by name."""
        return [self._tasks[name] for name in sorted(self._tasks)]

    def __iter__(self) -> Iterator[Task]:
        return iter(self.all())

    def __len__(self) -> int:
        return len(self._tasks)


class TaskRunner:
    """Runs requested tasks and their dependencies, announcing each step to listeners.

    Pattern: Observer (producer). Tasks run one at a time; among those ready, the
    smallest name goes first, so runs are deterministic. `check_keys` receives every
    environment key the planned tasks need (it raises if any is missing) and `redact`
    cleans error text before it reaches an event or a `TaskFailedError`; both are injected
    so this module never imports the environment. An exception that is not a
    `SedaiaBuildError` still propagates with its own traceback, unredacted.
    """

    def __init__(
        self,
        registry: TaskRegistry,
        listeners: Sequence[TaskListener],
        clock: Callable[[], float],
        *,
        check_keys: Callable[[Iterable[str]], None] = _no_check,
        redact: Callable[[str], str] = _identity,
    ) -> None:
        self._registry = registry
        self._listeners = listeners
        self._clock = clock
        self._check_keys = check_keys
        self._redact = redact

    def run(self, names: Iterable[str]) -> None:
        """Run `names` and what they depend on.

        Planning errors (unknown names, a cycle) raise before any event. A task raising
        `SedaiaBuildError` surfaces as `TaskFailedError`; any other exception propagates
        unchanged. Both emit `TaskFailed` and `RunFinished(False)` first.
        """
        sorter = self._plan(names)
        ready: list[str] = []
        while sorter.is_active():
            for name in sorter.get_ready():
                heapq.heappush(ready, name)
            name = heapq.heappop(ready)
            self._run_task(name)
            sorter.done(name)
        self._emit(RunFinished(True))

    def _plan(self, names: Iterable[str]) -> graphlib.TopologicalSorter[str]:
        graph: dict[str, tuple[str, ...]] = {}
        unknown: set[str] = set()
        pending = list(dict.fromkeys(names))
        while pending:
            name = pending.pop()
            if name in graph or name in unknown:
                continue
            if name not in self._registry:
                unknown.add(name)
                continue
            depends_on = self._registry.get(name).depends_on
            graph[name] = depends_on
            pending.extend(depends_on)
        if unknown:
            listed = ", ".join(repr(name) for name in sorted(unknown))
            raise ConfigurationError(f"unknown tasks: {listed}")
        sorter = graphlib.TopologicalSorter(graph)
        try:
            sorter.prepare()
        except graphlib.CycleError as error:
            cycle: list[str] = error.args[1]
            raise TaskCycleError("task cycle: " + " -> ".join(cycle)) from error
        self._check_keys(
            sorted({key for name in graph for key in self._registry.get(name).requires})
        )
        return sorter

    def _run_task(self, name: str) -> None:
        task = self._registry.get(name)
        self._emit(TaskStarted(name))
        started = self._clock()
        try:
            task.action()
        except SedaiaBuildError as exc:
            message = self._redact(str(exc))
            self._emit(TaskFailed(name, message))
            self._emit(RunFinished(False))
            raise TaskFailedError(name, exc, message) from exc
        except Exception as exc:
            self._emit(TaskFailed(name, self._redact(f"{type(exc).__name__}: {exc}")))
            self._emit(RunFinished(False))
            raise
        self._emit(TaskFinished(name, self._clock() - started))

    def _emit(self, event: TaskEvent) -> None:
        for listener in self._listeners:
            listener(event)
