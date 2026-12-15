"""Tasks, their registry and the runner that executes them.

Pattern: Observer (`TaskRunner` is the producer; listeners are plain callbacks and the
runner never imports them). `Task` and the events are dataclasses.
"""

import graphlib
import heapq
import re
from collections.abc import Callable, Iterable, Iterator, Mapping, Sequence
from dataclasses import dataclass

from sedrix.errors import (
    ConfigurationError,
    SedrixError,
    TaskCycleError,
    TaskFailedError,
)


_OPTION_NAME = re.compile(r"[a-z][a-z0-9]*(-[a-z0-9]+)*")


@dataclass(frozen=True)
class Option:
    """A boolean flag a task accepts, given on the command line as `--name`.

    The name is lowercase words joined by `-`; anything else raises `ConfigurationError`.
    `help` is reserved for per-task help.
    """

    name: str
    description: str = ""

    def __post_init__(self) -> None:
        if self.name == "help":
            raise ConfigurationError(
                "invalid option name 'help': reserved for per-task help"
            )
        if not _OPTION_NAME.fullmatch(self.name):
            raise ConfigurationError(
                f"invalid option name {self.name!r}: use lowercase words joined by '-'"
            )


def unknown_tasks_message(names: Iterable[str]) -> str:
    """The error text for task names that are not registered, sorted and quoted."""
    listed = ", ".join(repr(name) for name in sorted(names))
    return f"unknown tasks: {listed}"


@dataclass(frozen=True)
class Task:
    """A named zero-argument action and the names of the tasks it needs first."""

    name: str
    action: Callable[[], None]
    depends_on: tuple[str, ...] = ()
    description: str = ""
    requires: tuple[str, ...] = ()
    options: tuple[Option, ...] = ()
    secrets_from: tuple[type, ...] = ()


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


def _no_config_keys(kind: type) -> Iterable[str]:
    del kind
    return ()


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


class TaskView:
    """A read-only view of a `TaskRegistry`: lookup and listing, no registering.

    Pattern: Facade (a narrow, read-only face on the registry). Plugins register tasks
    only through `Project.task`.
    """

    def __init__(self, registry: TaskRegistry) -> None:
        self._registry = registry

    def get(self, name: str) -> Task:
        """Return the task called `name`; raises `ConfigurationError` if there is none."""
        return self._registry.get(name)

    def all(self) -> list[Task]:
        """Every task, sorted by name."""
        return self._registry.all()

    def __contains__(self, name: object) -> bool:
        return name in self._registry

    def __iter__(self) -> Iterator[Task]:
        return iter(self._registry)

    def __len__(self) -> int:
        return len(self._registry)


class TaskRunner:
    """Runs requested tasks and their dependencies, announcing each step to listeners.

    Pattern: Observer (producer). Tasks run one at a time; among those ready, the
    smallest name goes first, so runs are deterministic. `check_keys` receives every
    environment key the planned tasks need (it raises if any is missing) and `redact`
    cleans error text before it reaches an event or a `TaskFailedError`; both are injected
    so this module never imports the environment. `config_keys` turns a configuration type
    named in a task's `secrets_from` into the keys of the `Secret` fields it holds (it raises
    `ConfigurationError` for a type that is not a dataclass); it runs at planning. An exception that is not a
    `SedrixError` still propagates with its own traceback, unredacted.
    """

    def __init__(
        self,
        registry: TaskRegistry,
        listeners: Sequence[TaskListener],
        clock: Callable[[], float],
        *,
        check_keys: Callable[[Iterable[str]], None] = _no_check,
        redact: Callable[[str], str] = _identity,
        config_keys: Callable[[type], Iterable[str]] = _no_config_keys,
    ) -> None:
        self._registry = registry
        self._listeners = listeners
        self._clock = clock
        self._check_keys = check_keys
        self._redact = redact
        self._config_keys = config_keys
        self._current: tuple[str, frozenset[str]] | None = None

    def option(self, name: str) -> bool:
        """Whether the running task was given flag `name`.

        Raises `ConfigurationError` outside a run or for a flag the running task did not
        declare.
        """
        if self._current is None:
            raise ConfigurationError("options can only be read while a task runs")
        task_name, given = self._current
        if name not in {option.name for option in self._registry.get(task_name).options}:
            raise ConfigurationError(f"task {task_name!r} does not declare option {name!r}")
        return name in given

    def run(
        self, names: Iterable[str], options: Mapping[str, Iterable[str]] | None = None
    ) -> None:
        """Run `names` and what they depend on, giving each task its flags from `options`.

        Planning errors (unknown names, a cycle, bad flags) raise before any event. A task raising
        `SedrixError` surfaces as `TaskFailedError`; any other exception propagates
        unchanged. Both emit `TaskFailed` and `RunFinished(False)` first.
        """
        requested = tuple(dict.fromkeys(names))
        flags = {task: frozenset(given) for task, given in (options or {}).items()}
        sorter = self._plan(requested, flags)
        ready: list[str] = []
        while sorter.is_active():
            for name in sorter.get_ready():
                heapq.heappush(ready, name)
            name = heapq.heappop(ready)
            self._run_task(name, flags.get(name, frozenset()))
            sorter.done(name)
        self._emit(RunFinished(True))

    def _plan(
        self, names: Sequence[str], flags: Mapping[str, frozenset[str]]
    ) -> graphlib.TopologicalSorter[str]:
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
            raise ConfigurationError(unknown_tasks_message(unknown))
        sorter = graphlib.TopologicalSorter(graph)
        try:
            sorter.prepare()
        except graphlib.CycleError as error:
            cycle: list[str] = error.args[1]
            raise TaskCycleError("task cycle: " + " -> ".join(cycle)) from error
        self._check_flags(names, flags)
        keys: set[str] = set()
        for name in graph:
            task = self._registry.get(name)
            keys.update(task.requires)
            for kind in task.secrets_from:
                keys.update(self._config_keys(kind))
        self._check_keys(sorted(keys))
        return sorter

    def _check_flags(self, names: Sequence[str], flags: Mapping[str, frozenset[str]]) -> None:
        problems: list[str] = []
        for task in sorted(flags):
            if not flags[task]:
                continue
            if task not in names:
                problems.extend(f"{task} --{flag} (task not requested)" for flag in sorted(flags[task]))
                continue
            declared = {option.name for option in self._registry.get(task).options}
            problems.extend(
                f"{task} --{flag} (not declared)" for flag in sorted(flags[task] - declared)
            )
        if problems:
            raise ConfigurationError("invalid task flags: " + ", ".join(problems))

    def _run_task(self, name: str, given: frozenset[str]) -> None:
        task = self._registry.get(name)
        self._emit(TaskStarted(name))
        started = self._clock()
        self._current = (name, given)
        try:
            task.action()
        except SedrixError as exc:
            message = self._redact(str(exc))
            self._emit(TaskFailed(name, message))
            self._emit(RunFinished(False))
            raise TaskFailedError(name, exc, message) from exc
        except Exception as exc:
            self._emit(TaskFailed(name, self._redact(f"{type(exc).__name__}: {exc}")))
            self._emit(RunFinished(False))
            raise
        finally:
            self._current = None
        self._emit(TaskFinished(name, self._clock() - started))

    def _emit(self, event: TaskEvent) -> None:
        for listener in self._listeners:
            listener(event)
