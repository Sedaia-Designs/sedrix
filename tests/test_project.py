"""Tests for `Project` and the `Plugin` protocol."""

import dataclasses
import tempfile
import unittest
from pathlib import Path

from sedaia_build.errors import ConfigurationError
from sedaia_build.project import Plugin, Project
from sedaia_build.tasks import RunFinished, TaskEvent, TaskFinished, TaskStarted


@dataclasses.dataclass
class Settings:
    name: str = "x"
    tags: list[str] = dataclasses.field(default_factory=lambda: [])


@dataclasses.dataclass
class Required:
    title: str
    count: int
    optional: int = 0


class ClassPlugin:
    applied = 0

    @classmethod
    def apply(cls, project: Project) -> None:
        cls.applied += 1


class InstancePlugin:
    def __init__(self) -> None:
        self.applied = 0

    def apply(self, project: Project) -> None:
        self.applied += 1


class UnhashablePlugin:
    __hash__ = None  # pyright: ignore[reportAssignmentType]

    def __init__(self) -> None:
        self.applied = 0

    def __eq__(self, other: object) -> bool:
        return True

    def apply(self, project: Project) -> None:
        self.applied += 1


class Outer:
    log: list[str] = []

    @classmethod
    def apply(cls, project: Project) -> None:
        cls.log.append("outer")
        project.apply(Inner)


class Inner:
    @classmethod
    def apply(cls, project: Project) -> None:
        Outer.log.append("inner")


class PingPlugin:
    count = 0

    @classmethod
    def apply(cls, project: Project) -> None:
        cls.count += 1
        project.apply(PongPlugin)


class PongPlugin:
    count = 0

    @classmethod
    def apply(cls, project: Project) -> None:
        cls.count += 1
        project.apply(PingPlugin)


# Both forms must type-check as `Plugin` under Pyright.
class_form: Plugin = ClassPlugin
instance_form: Plugin = InstancePlugin()


def make_project() -> Project:
    return Project("/tmp/some/build.py")


class RootTests(unittest.TestCase):
    def test_root_is_resolved_parent_of_build_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            build = Path(tmp) / "sub" / ".." / "build.py"
            self.assertEqual(Project(build).root, Path(tmp).resolve())
            self.assertEqual(Project(str(build)).root, Path(tmp).resolve())


class ConfigureTests(unittest.TestCase):
    def test_configure_and_config_share_one_instance(self):
        project = make_project()
        with project.configure(Settings) as first:
            pass
        with project.configure(Settings) as second:
            pass
        self.assertIs(first, second)
        self.assertIs(project.config(Settings), first)

    def test_field_edits_persist(self):
        project = make_project()
        with project.configure(Settings) as settings:
            settings.name = "edited"
            settings.tags.append("a")
        self.assertEqual(project.config(Settings).name, "edited")
        self.assertEqual(project.config(Settings).tags, ["a"])

    def test_config_creates_on_first_use(self):
        self.assertEqual(make_project().config(Settings), Settings())

    def test_non_dataclass_is_rejected(self):
        project = make_project()
        with self.assertRaisesRegex(ConfigurationError, "dataclass"):
            with project.configure(dict):
                pass
        with self.assertRaises(ConfigurationError):
            project.config(int)

    def test_configure_rejects_at_the_call_before_any_with(self):
        with self.assertRaises(ConfigurationError):
            make_project().configure(Required)

    def test_non_class_is_rejected(self):
        project = make_project()
        with self.assertRaises(ConfigurationError):
            project.config(Settings())  # pyright: ignore[reportArgumentType, reportUnknownVariableType]

    def test_required_fields_are_rejected_naming_them(self):
        project = make_project()
        with self.assertRaises(ConfigurationError) as caught:
            with project.configure(Required):
                pass
        message = str(caught.exception)
        self.assertIn("Required", message)
        self.assertIn("title", message)
        self.assertIn("count", message)
        self.assertNotIn("optional", message)

    def test_body_exceptions_propagate_untouched(self):
        project = make_project()
        with self.assertRaises(KeyError):
            with project.configure(Settings):
                raise KeyError("k")


class ApplyTests(unittest.TestCase):
    def test_apply_is_idempotent(self):
        project = make_project()
        instance = InstancePlugin()
        project.apply(instance, instance)
        project.apply(instance)
        self.assertEqual(instance.applied, 1)

    def test_class_and_instance_plugins(self):
        project = make_project()
        ClassPlugin.applied = 0
        instance = InstancePlugin()
        project.apply(ClassPlugin, instance)
        project.apply(ClassPlugin)
        self.assertEqual(ClassPlugin.applied, 1)
        self.assertEqual(instance.applied, 1)

    def test_identity_not_equality(self):
        project = make_project()
        a, b = UnhashablePlugin(), UnhashablePlugin()
        project.apply(a, b, a)
        self.assertEqual((a.applied, b.applied), (1, 1))

    def test_plugin_applying_another(self):
        Outer.log = []
        project = make_project()
        project.apply(Outer, Inner)
        self.assertEqual(Outer.log, ["outer", "inner"])

    def test_plugins_applying_each_other_terminate(self):
        PingPlugin.count = PongPlugin.count = 0
        make_project().apply(PingPlugin)
        self.assertEqual((PingPlugin.count, PongPlugin.count), (1, 1))


class TaskTests(unittest.TestCase):
    def test_default_name_replaces_underscores(self):
        project = make_project()

        @project.task()
        def build_extension() -> None: ...

        self.assertEqual([t.name for t in project.tasks], ["build-extension", "env"])

    def test_explicit_name_description_and_depends_on(self):
        project = make_project()

        @project.task("pack", depends_on=["a", "b"], description="Pack it")
        def anything() -> None: ...

        task = project.tasks.get("pack")
        self.assertEqual(task.description, "Pack it")
        self.assertEqual(task.depends_on, ("a", "b"))

    def test_decorator_returns_function_unchanged(self):
        project = make_project()

        def fn() -> None: ...

        self.assertIs(project.task()(fn), fn)

    def test_duplicate_task_name_is_rejected(self):
        project = make_project()

        @project.task()
        def same() -> None: ...

        with self.assertRaises(ConfigurationError):
            project.task("same")(lambda: None)


class RunTests(unittest.TestCase):
    def test_run_end_to_end(self):
        times = iter([0.0, 1.0, 5.0, 8.0])
        project = Project("build.py", clock=lambda: next(times))
        log: list[str] = []

        @project.task()
        def prepare() -> None:
            log.append("prepare")

        @project.task(depends_on=["prepare"])
        def package() -> None:
            log.append(project.config(Settings).name)

        with project.configure(Settings) as settings:
            settings.name = "configured"
        events: list[TaskEvent] = []
        project.subscribe(events.append)
        project.run("package")
        self.assertEqual(log, ["prepare", "configured"])
        self.assertEqual(
            events,
            [
                TaskStarted("prepare"),
                TaskFinished("prepare", 1.0),
                TaskStarted("package"),
                TaskFinished("package", 3.0),
                RunFinished(True),
            ],
        )

    def test_unsubscribe_and_order(self):
        project = make_project()
        project.task("t")(lambda: None)
        calls: list[str] = []
        project.subscribe(lambda e: calls.append("one"))
        unsubscribe = project.subscribe(lambda e: calls.append("two"))
        project.subscribe(lambda e: calls.append("three"))
        project.run("t")
        self.assertEqual(calls[:3], ["one", "two", "three"])
        unsubscribe()
        unsubscribe()
        calls.clear()
        project.run("t")
        self.assertNotIn("two", calls)
        self.assertEqual(calls[:2], ["one", "three"])


if __name__ == "__main__":
    unittest.main()
