"""Tests for `Lazy`, `lazy` and `resolve`."""

import dataclasses
import unittest

from sedaia_build.lazy import Lazy, Prop, lazy, resolve
from sedaia_build.project import Project


class Counter:
    def __init__(self, value: object = "value") -> None:
        self.calls = 0
        self.value = value

    def __call__(self) -> object:
        self.calls += 1
        return self.value


class LazyTests(unittest.TestCase):
    def test_resolve_returns_plain_values_unchanged(self):
        for value in ("text", 3, None, [1]):
            with self.subTest(value=value):
                self.assertIs(resolve(value), value)

    def test_resolve_calls_get_on_lazies(self):
        prop: Prop[str] = lazy(lambda: "r7.5")
        self.assertEqual(resolve(prop), "r7.5")

    def test_lazy_returns_a_lazy(self):
        self.assertIsInstance(lazy(lambda: 1), Lazy)

    def test_callable_runs_once_across_get_and_resolve(self):
        counter = Counter()
        value = lazy(counter)
        self.assertEqual(counter.calls, 0)
        self.assertEqual(value.get(), "value")
        self.assertEqual(value.get(), "value")
        self.assertEqual(resolve(value), "value")
        self.assertEqual(counter.calls, 1)

    def test_none_result_is_cached(self):
        counter = Counter(None)
        value = lazy(counter)
        self.assertIsNone(value.get())
        self.assertIsNone(value.get())
        self.assertEqual(counter.calls, 1)

    def test_exception_propagates_and_is_not_cached(self):
        calls: list[int] = []

        def fn() -> str:
            calls.append(1)
            if len(calls) == 1:
                raise ValueError("boom")
            return "ok"

        value = lazy(fn)
        with self.assertRaisesRegex(ValueError, "boom"):
            value.get()
        self.assertEqual(value.get(), "ok")
        self.assertEqual(value.get(), "ok")
        self.assertEqual(len(calls), 2)

    def test_repr_does_not_call_the_callable(self):
        counter = Counter()
        value = lazy(counter)
        self.assertIn("Lazy", repr(value))
        self.assertEqual(counter.calls, 0)


@dataclasses.dataclass
class Release:
    tag: Prop[str] = "none"


class LazyInProjectTests(unittest.TestCase):
    def test_configuring_never_calls_the_callable_until_a_task_resolves_it(self):
        project = Project("build.py")
        counter = Counter("r7.5")
        seen: list[str] = []

        @project.task()
        def publish() -> None:
            seen.append(resolve(project.config(Release).tag))

        with project.configure(Release) as release:
            release.tag = lazy(lambda: str(counter()))
        project.config(Release)
        self.assertEqual(counter.calls, 0)
        project.run("publish")
        self.assertEqual(counter.calls, 1)
        self.assertEqual(seen, ["r7.5"])


if __name__ == "__main__":
    unittest.main()
