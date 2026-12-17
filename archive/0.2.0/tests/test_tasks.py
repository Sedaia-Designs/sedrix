"""Tests for `Task`, `TaskRegistry`, `TaskRunner` and the task events."""

import unittest
from collections.abc import Callable, Iterable

from sedrix.errors import (
    ConfigurationError,
    SedrixError,
    TaskCycleError,
    TaskFailedError,
)
from sedrix.tasks import (
    Option,
    RunFinished,
    Task,
    TaskEvent,
    TaskFailed,
    TaskFinished,
    TaskRegistry,
    TaskRunner,
    TaskStarted,
    TaskView,
)


class ScriptedClock:
    def __init__(self, times: Iterable[float]) -> None:
        self._times = iter(times)

    def __call__(self) -> float:
        return next(self._times)


def make_runner(
    tasks: Iterable[Task],
    clock: Callable[[], float] = lambda: 0.0,
) -> tuple[TaskRunner, list[TaskEvent]]:
    registry = TaskRegistry()
    for task in tasks:
        registry.add(task)
    events: list[TaskEvent] = []
    return TaskRunner(registry, [events.append], clock), events


def recorder(log: list[str], name: str) -> Callable[[], None]:
    return lambda: log.append(name)


def started(events: list[TaskEvent]) -> list[str]:
    return [e.name for e in events if isinstance(e, TaskStarted)]


class RegistryTests(unittest.TestCase):
    def test_duplicate_name_is_rejected(self):
        registry = TaskRegistry()
        registry.add(Task("a", lambda: None))
        with self.assertRaisesRegex(ConfigurationError, "'a'"):
            registry.add(Task("a", lambda: None))

    def test_iteration_and_all_are_sorted(self):
        registry = TaskRegistry()
        for name in ("c", "a", "b"):
            registry.add(Task(name, lambda: None))
        self.assertEqual([t.name for t in registry], ["a", "b", "c"])
        self.assertEqual([t.name for t in registry.all()], ["a", "b", "c"])

    def test_get(self):
        registry = TaskRegistry()
        task = Task("a", lambda: None)
        registry.add(task)
        self.assertIs(registry.get("a"), task)
        with self.assertRaises(ConfigurationError):
            registry.get("zzz")


class OrderTests(unittest.TestCase):
    def test_dependencies_run_first(self):
        log: list[str] = []
        runner, _ = make_runner(
            [
                Task("c", recorder(log, "c"), ("b",)),
                Task("b", recorder(log, "b"), ("a",)),
                Task("a", recorder(log, "a")),
            ]
        )
        runner.run(["c"])
        self.assertEqual(log, ["a", "b", "c"])

    def test_only_requested_and_dependencies_run(self):
        log: list[str] = []
        runner, _ = make_runner(
            [
                Task("build", recorder(log, "build"), ("prep",)),
                Task("prep", recorder(log, "prep")),
                Task("other", recorder(log, "other")),
            ]
        )
        runner.run(["build"])
        self.assertEqual(log, ["prep", "build"])

    def test_ties_run_alphabetically(self):
        log: list[str] = []
        runner, _ = make_runner([Task(n, recorder(log, n)) for n in ("z", "m", "a")])
        runner.run(["z", "m", "a"])
        self.assertEqual(log, ["a", "m", "z"])

    def test_ties_among_ready_dependents(self):
        log: list[str] = []
        runner, _ = make_runner(
            [
                Task("root", recorder(log, "root")),
                Task("y", recorder(log, "y"), ("root",)),
                Task("x", recorder(log, "x"), ("root",)),
            ]
        )
        runner.run(["y", "x"])
        self.assertEqual(log, ["root", "x", "y"])

    def test_name_requested_twice_runs_once(self):
        log: list[str] = []
        runner, _ = make_runner([Task("a", recorder(log, "a"))])
        runner.run(["a", "a"])
        self.assertEqual(log, ["a"])


class PlanningErrorTests(unittest.TestCase):
    def test_unknown_names_reported_together_before_any_event(self):
        log: list[str] = []
        runner, events = make_runner(
            [Task("a", recorder(log, "a"), ("zeta", "alpha"))]
        )
        with self.assertRaises(ConfigurationError) as caught:
            runner.run(["a", "missing"])
        self.assertEqual(
            str(caught.exception), "unknown tasks: 'alpha', 'missing', 'zeta'"
        )
        self.assertEqual(events, [])
        self.assertEqual(log, [])

    def test_unregistered_dependency_of_unrequested_task_is_ignored(self):
        log: list[str] = []
        runner, _ = make_runner(
            [Task("a", recorder(log, "a")), Task("b", lambda: None, ("nope",))]
        )
        runner.run(["a"])
        self.assertEqual(log, ["a"])

    def test_two_task_cycle_message(self):
        runner, events = make_runner(
            [Task("a", lambda: None, ("b",)), Task("b", lambda: None, ("a",))]
        )
        with self.assertRaises(TaskCycleError) as caught:
            runner.run(["a"])
        self.assertIn(
            str(caught.exception), ("task cycle: a -> b -> a", "task cycle: b -> a -> b")
        )
        self.assertEqual(events, [])

    def test_three_task_cycle_message(self):
        runner, _ = make_runner(
            [
                Task("a", lambda: None, ("c",)),
                Task("b", lambda: None, ("a",)),
                Task("c", lambda: None, ("b",)),
            ]
        )
        with self.assertRaises(TaskCycleError) as caught:
            runner.run(["a"])
        message = str(caught.exception)
        self.assertTrue(message.startswith("task cycle: "))
        nodes = message.removeprefix("task cycle: ").split(" -> ")
        self.assertEqual(len(nodes), 4)
        self.assertEqual(nodes[0], nodes[-1])
        self.assertEqual(set(nodes), {"a", "b", "c"})


class EventTests(unittest.TestCase):
    def test_events_in_order_with_scripted_clock(self):
        runner, events = make_runner(
            [Task("b", lambda: None, ("a",)), Task("a", lambda: None)],
            ScriptedClock([10.0, 10.5, 20.0, 22.25]),
        )
        runner.run(["b"])
        self.assertEqual(
            events,
            [
                TaskStarted("a"),
                TaskFinished("a", 0.5),
                TaskStarted("b"),
                TaskFinished("b", 2.25),
                RunFinished(True),
            ],
        )

    def test_sedrix_error_stops_run_and_becomes_task_failed_error(self):
        log: list[str] = []
        cause = SedrixError("boom")

        def fail() -> None:
            raise cause

        runner, events = make_runner(
            [
                Task("a", fail),
                Task("b", recorder(log, "b"), ("a",)),
            ],
            ScriptedClock([1.0]),
        )
        with self.assertRaises(TaskFailedError) as caught:
            runner.run(["b"])
        self.assertEqual(caught.exception.task, "a")
        self.assertIs(caught.exception.cause, cause)
        self.assertIs(caught.exception.__cause__, cause)
        self.assertEqual(log, [])
        self.assertEqual(
            events, [TaskStarted("a"), TaskFailed("a", "boom"), RunFinished(False)]
        )

    def test_other_exception_propagates_unchanged(self):
        def fail() -> None:
            _ = 1 / 0

        runner, events = make_runner([Task("a", fail)], ScriptedClock([1.0]))
        with self.assertRaises(ZeroDivisionError):
            runner.run(["a"])
        self.assertEqual(
            events,
            [
                TaskStarted("a"),
                TaskFailed("a", "ZeroDivisionError: division by zero"),
                RunFinished(False),
            ],
        )

    def test_listeners_called_in_subscription_order(self):
        calls: list[str] = []
        registry = TaskRegistry()
        registry.add(Task("a", lambda: None))
        runner = TaskRunner(
            registry,
            [lambda e: calls.append(f"first {type(e).__name__}"),
             lambda e: calls.append(f"second {type(e).__name__}")],
            lambda: 0.0,
        )
        runner.run(["a"])
        self.assertEqual(calls[:2], ["first TaskStarted", "second TaskStarted"])
        self.assertEqual(calls[-2:], ["first RunFinished", "second RunFinished"])


class RequirementHookTests(unittest.TestCase):
    def test_check_keys_gets_planned_requirements_before_any_event(self) -> None:
        registry = TaskRegistry()
        registry.add(Task("a", lambda: None, requires=("Z", "K")))
        registry.add(Task("b", lambda: None, depends_on=("a",), requires=("K",)))
        registry.add(Task("c", lambda: None, requires=("NOT_PLANNED",)))
        events: list[TaskEvent] = []
        seen: list[list[str]] = []
        runner = TaskRunner(
            registry, [events.append], lambda: 0.0, check_keys=lambda keys: seen.append(list(keys))
        )
        runner.run(["b"])
        self.assertEqual(seen, [["K", "Z"]])

    def test_config_keys_hook_adds_keys_for_planned_tasks_only(self) -> None:
        class A: ...

        class B: ...

        registry = TaskRegistry()
        registry.add(Task("a", lambda: None, requires=("K",), secrets_from=(A,)))
        registry.add(Task("b", lambda: None, secrets_from=(B,)))
        seen: list[list[str]] = []
        runner = TaskRunner(
            registry,
            [],
            lambda: 0.0,
            check_keys=lambda keys: seen.append(list(keys)),
            config_keys=lambda kind: [f"{kind.__name__}_TOKEN"],
        )
        runner.run(["a"])
        self.assertEqual(seen, [["A_TOKEN", "K"]])

    def test_check_keys_failure_stops_before_events(self) -> None:
        def refuse(keys: Iterable[str]) -> None:
            raise ConfigurationError("no")

        registry = TaskRegistry()
        registry.add(Task("a", lambda: None))
        events: list[TaskEvent] = []
        runner = TaskRunner(registry, [events.append], lambda: 0.0, check_keys=refuse)
        with self.assertRaises(ConfigurationError):
            runner.run(["a"])
        self.assertEqual(events, [])

    def test_redact_applies_to_events_and_failed_error(self) -> None:
        def sedrix() -> None:
            raise SedrixError("bad hunter2")

        def other() -> None:
            raise ValueError("bad hunter2")

        registry = TaskRegistry()
        registry.add(Task("s", sedrix))
        registry.add(Task("o", other))
        events: list[TaskEvent] = []
        runner = TaskRunner(
            registry, [events.append], lambda: 0.0, redact=lambda t: t.replace("hunter2", "***")
        )
        with self.assertRaises(TaskFailedError) as caught:
            runner.run(["s"])
        self.assertEqual(str(caught.exception), "s: bad ***")
        self.assertEqual(str(caught.exception.cause), "bad hunter2")
        with self.assertRaises(ValueError):
            runner.run(["o"])
        failures = [e.message for e in events if isinstance(e, TaskFailed)]
        self.assertEqual(failures, ["bad ***", "ValueError: bad ***"])

    def test_task_failed_error_default_text_is_the_cause(self) -> None:
        self.assertEqual(str(TaskFailedError("t", SedrixError("x"))), "t: x")


if __name__ == "__main__":
    unittest.main()


class OptionTests(unittest.TestCase):
    def test_valid_names(self) -> None:
        for name in ["check", "dry-run", "py3", "a-1"]:
            self.assertEqual(Option(name).name, name)

    def test_invalid_names_are_rejected(self) -> None:
        for name in ["", "Check", "dry_run", "-x", "x-", "a--b", "1a", "--check", "a b"]:
            with self.subTest(name=name), self.assertRaises(ConfigurationError):
                Option(name)

    def test_help_is_reserved_but_h_is_allowed(self) -> None:
        with self.assertRaises(ConfigurationError) as caught:
            Option("help")
        self.assertEqual(
            str(caught.exception), "invalid option name 'help': reserved for per-task help"
        )
        self.assertEqual(Option("h").name, "h")


def flagged(log: list[str], runner_box: list[TaskRunner], name: str, *flags: str) -> Task:
    def action() -> None:
        for flag in flags:
            log.append(f"{name}:{flag}={runner_box[0].option(flag)}")

    return Task(name, action, options=tuple(Option(flag) for flag in flags))


class OptionRunTests(unittest.TestCase):
    def build(self, *tasks: Task) -> tuple[TaskRunner, list[TaskEvent]]:
        runner, events = make_runner(tasks)
        return runner, events

    def test_flag_set_and_unset(self) -> None:
        log: list[str] = []
        box: list[TaskRunner] = []
        runner, _ = self.build(flagged(log, box, "a", "x", "y"))
        box.append(runner)
        runner.run(["a"], {"a": ["x"]})
        self.assertEqual(log, ["a:x=True", "a:y=False"])

    def test_dependency_does_not_see_requesters_flag(self) -> None:
        log: list[str] = []
        box: list[TaskRunner] = []
        dep = flagged(log, box, "dep", "x")
        top = Task("top", flagged(log, box, "top", "x").action, ("dep",), options=(Option("x"),))
        runner, _ = self.build(dep, top)
        box.append(runner)
        runner.run(["top"], {"top": ["x"]})
        self.assertEqual(log, ["dep:x=False", "top:x=True"])

    def test_option_outside_a_run_and_undeclared(self) -> None:
        runner, _ = self.build(Task("a", lambda: None))
        with self.assertRaises(ConfigurationError):
            runner.option("x")
        seen: list[Exception] = []

        def action() -> None:
            try:
                runner.option("x")
            except ConfigurationError as error:
                seen.append(error)

        runner2, _ = self.build(Task("a", action))
        runner = runner2
        runner.run(["a"])
        self.assertEqual(len(seen), 1)
        with self.assertRaises(ConfigurationError):
            runner.option("x")

    def test_bad_flags_reported_together_before_any_event(self) -> None:
        a = Task("a", lambda: None, options=(Option("x"),))
        runner, events = self.build(a, Task("b", lambda: None), Task("c", lambda: None))
        with self.assertRaises(ConfigurationError) as caught:
            runner.run(["a", "b"], {"a": ["x", "y"], "b": ["z"], "c": ["w"]})
        self.assertEqual(
            str(caught.exception),
            "invalid task flags: a --y (not declared), b --z (not declared), "
            "c --w (task not requested)",
        )
        self.assertEqual(events, [])

    def test_flags_for_a_dependency_only_are_not_requested(self) -> None:
        a = Task("a", lambda: None, options=(Option("x"),))
        runner, events = self.build(a, Task("b", lambda: None, ("a",)))
        with self.assertRaises(ConfigurationError):
            runner.run(["b"], {"a": ["x"]})
        self.assertEqual(events, [])


class TaskViewTests(unittest.TestCase):
    def test_view_reads_but_cannot_add(self) -> None:
        registry = TaskRegistry()
        registry.add(Task("b", lambda: None))
        registry.add(Task("a", lambda: None))
        view = TaskView(registry)
        self.assertEqual([t.name for t in view], ["a", "b"])
        self.assertEqual([t.name for t in view.all()], ["a", "b"])
        self.assertEqual(len(view), 2)
        self.assertIn("a", view)
        self.assertNotIn("z", view)
        self.assertEqual(view.get("a").name, "a")
        with self.assertRaises(ConfigurationError):
            view.get("z")
        self.assertFalse(hasattr(view, "add"))
