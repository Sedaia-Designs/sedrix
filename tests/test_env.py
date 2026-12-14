"""Tests for environment keys, secrets, their sources, masking, redaction and refusal."""

import copy
import dataclasses
import io
import json
import pickle
import tempfile
import unittest
from collections.abc import Mapping, Sequence
from contextlib import redirect_stdout
from pathlib import Path

from sedaia_build import Env, Project, Secret, bool_flag, resolve
from sedaia_build.env import (
    CommandResult,
    DotEnvSource,
    Environment,
    json_default,
    refuse_secrets,
)
from sedaia_build.errors import (
    ConfigurationError,
    EnvError,
    MissingKeysError,
    SedaiaBuildError,
    SecretLeakError,
    TaskFailedError,
)
from sedaia_build.tasks import TaskEvent

SENTINEL = "s3ntinel-VALUE-9f2c"


class FakeRunner:
    def __init__(self, results: Mapping[str, CommandResult] | None = None) -> None:
        self.results = dict(results or {})
        self.calls: list[list[str]] = []
        self.error: OSError | None = None

    def __call__(self, argv: Sequence[str]) -> CommandResult:
        self.calls.append(list(argv))
        if self.error is not None:
            raise self.error
        return self.results.get(argv[argv.index("-a") + 1], CommandResult(44, ""))


class TempProject(unittest.TestCase):
    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.mask = io.StringIO()

    def make(
        self,
        environ: Mapping[str, str] | None = None,
        platform: str = "linux",
        runner: FakeRunner | None = None,
    ) -> Project:
        return Project(
            self.root / "build.py",
            environ=environ or {},
            platform=platform,
            command_runner=runner or FakeRunner(),
            mask_stream=self.mask,
        )

    def write_dotenv(self, text: str) -> None:
        (self.root / ".env.local").write_text(text, encoding="utf-8")


class DotEnvTests(TempProject):
    def lookup(self, text: str, key: str) -> str | None:
        self.write_dotenv(text)
        return DotEnvSource(self.root / ".env.local").lookup(key)

    def test_missing_file_has_no_keys(self) -> None:
        self.assertIsNone(DotEnvSource(self.root / ".env.local").lookup("A"))

    def test_plain_export_comments_and_blanks(self) -> None:
        text = "# comment\n\nA=1\nexport B=two\n   # indented comment\n  C = spaced  \n"
        self.assertEqual(self.lookup(text, "A"), "1")
        self.assertEqual(self.lookup(text, "B"), "two")
        self.assertEqual(self.lookup(text, "C"), "spaced")

    def test_one_pair_of_quotes_is_removed_and_nothing_else(self) -> None:
        text = "A=\"x y\"\nB='z'\nC=\"'inner'\"\nD=\"open\nE=a$HOME\\n\nF=\n"
        self.assertEqual(self.lookup(text, "A"), "x y")
        self.assertEqual(self.lookup(text, "B"), "z")
        self.assertEqual(self.lookup(text, "C"), "'inner'")
        self.assertEqual(self.lookup(text, "D"), '"open')
        self.assertEqual(self.lookup(text, "E"), "a$HOME\\n")
        self.assertEqual(self.lookup(text, "F"), "")

    def test_malformed_line_names_file_and_number_not_content(self) -> None:
        self.write_dotenv(f"A=1\n\nthis is {SENTINEL} not a pair\n")
        source = DotEnvSource(self.root / ".env.local")
        with self.assertRaises(ConfigurationError) as caught:
            source.lookup("A")
        text = str(caught.exception)
        self.assertIn(".env.local:3", text)
        self.assertNotIn(SENTINEL, text)

    def test_bad_key_is_malformed(self) -> None:
        self.write_dotenv(f"1BAD={SENTINEL}\n")
        with self.assertRaises(ConfigurationError) as caught:
            DotEnvSource(self.root / ".env.local").lookup("A")
        self.assertNotIn(SENTINEL, str(caught.exception))

    def test_file_is_read_on_first_lookup_not_at_declaration(self) -> None:
        project = self.make()
        env = project.env("A", default="d")
        self.write_dotenv("A=late\n")
        self.assertEqual(resolve(env), "late")


class EnvTests(TempProject):
    def test_process_environment_beats_dotenv_beats_default(self) -> None:
        self.write_dotenv("A=file\nB=file\n")
        project = self.make({"A": "process"})
        self.assertEqual(project.env("A", default="d").get(), "process")
        self.assertEqual(project.env("B", default="d").get(), "file")
        self.assertEqual(project.env("C", default="d").get(), "d")

    def test_default_none_and_inference_shapes(self) -> None:
        project = self.make()
        path: Env[str | None] = project.env("BLENDER_PATH", default=None)
        offline: Env[bool] = project.env("OFFLINE", default=False, parse=bool_flag)
        plain: Env[str] = project.env("PLAIN")
        self.assertIsNone(resolve(path))
        self.assertIs(resolve(offline), False)
        with self.assertRaises(MissingKeysError):
            plain.get()

    def test_parse_applies_to_found_values_only(self) -> None:
        project = self.make({"N": "3"})
        self.assertEqual(project.env("N", parse=int).get(), 3)
        self.assertEqual(project.env("M", default=7, parse=int).get(), 7)

    def test_bool_flag(self) -> None:
        for text in ("true", "TRUE", "1", "yes", "On"):
            self.assertIs(bool_flag(text), True)
        for text in ("false", "False", "0", "no", "OFF"):
            self.assertIs(bool_flag(text), False)
        with self.assertRaises(EnvError):
            bool_flag("maybe")

    def test_bad_flag_error_names_key(self) -> None:
        project = self.make({"OFFLINE": "maybe"})
        with self.assertRaisesRegex(EnvError, "OFFLINE: .*not a flag"):
            project.env("OFFLINE", default=False, parse=bool_flag).get()

    def test_value_error_from_parse_becomes_env_error_without_text(self) -> None:
        project = self.make({"N": "abc"})
        with self.assertRaises(EnvError) as caught:
            project.env("N", parse=int).get()
        self.assertEqual(str(caught.exception), "N: the value could not be parsed")

    def test_env_is_a_lazy_prop(self) -> None:
        self.assertEqual(resolve(self.make({"A": "x"}).env("A")), "x")

    def test_same_declaration_returns_same_object(self) -> None:
        project = self.make()
        first = project.env("A", default="d", description="x")
        self.assertIs(project.env("A", default="d", description="x"), first)
        secret = project.secret("S", description="s")
        self.assertIs(project.secret("S", description="s"), secret)

    def test_conflicting_declarations_raise(self) -> None:
        project = self.make()
        project.env("A", default="d")
        project.secret("S")
        for declare in (
            lambda: project.env("A", default="other"),
            lambda: project.env("A"),
            lambda: project.env("A", default="d", description="more"),
            lambda: project.secret("A"),
            lambda: project.env("S"),
            lambda: project.secret("S", description="changed"),
        ):
            with self.assertRaises(ConfigurationError):
                declare()

    def test_bad_key_name_is_rejected(self) -> None:
        with self.assertRaises(ConfigurationError):
            self.make().env("not a key")


class SecretTests(TempProject):
    def test_str_and_repr_are_masked(self) -> None:
        secret = self.make({"T": SENTINEL}).secret("T")
        secret.reveal()
        self.assertEqual(str(secret), "Secret(T=***)")
        self.assertEqual(repr(secret), "Secret(T=***)")
        self.assertEqual(f"{secret!s} {secret!r}", "Secret(T=***) Secret(T=***)")
        self.assertEqual("%s" % secret, "Secret(T=***)")

    def test_format_and_fstring_raise(self) -> None:
        secret = self.make({"T": SENTINEL}).secret("T")
        with self.assertRaisesRegex(SecretLeakError, "T"):
            f"{secret}"
        with self.assertRaises(SecretLeakError):
            format(secret, "")
        with self.assertRaises(SecretLeakError):
            "{}".format(secret)

    def test_reveal_resolves_once_and_caches(self) -> None:
        runner = FakeRunner({"T": CommandResult(0, SENTINEL + "\n")})
        secret = self.make(platform="darwin", runner=runner).secret("T")
        self.assertEqual(secret.reveal(), SENTINEL)
        self.assertEqual(secret.reveal(), SENTINEL)
        self.assertEqual(len(runner.calls), 1)

    def test_secret_is_not_resolvable(self) -> None:
        secret = self.make({"T": SENTINEL}).secret("T")
        self.assertNotIsInstance(secret, Env)
        self.assertIs(resolve(secret), secret)  # type: ignore[arg-type]

    def test_missing_secret_error_names_key(self) -> None:
        secret = self.make().secret("T", description="the token")
        with self.assertRaisesRegex(MissingKeysError, r"missing environment keys: T \(the token\)"):
            secret.reveal()

    def test_pickle_raises_naming_key_only(self) -> None:
        secret = self.make({"T": SENTINEL}).secret("T")
        secret.reveal()
        for protocol in range(pickle.HIGHEST_PROTOCOL + 1):
            with self.subTest(protocol=protocol):
                with self.assertRaises(SecretLeakError) as caught:
                    pickle.dumps(secret, protocol)
                self.assertIn("T", str(caught.exception))
                self.assertNotIn(SENTINEL, str(caught.exception))
        with self.assertRaises(SecretLeakError):
            secret.__reduce__()

    def test_copy_and_deepcopy_return_the_same_secret(self) -> None:
        secret = self.make({"T": SENTINEL}).secret("T")
        self.assertIs(copy.copy(secret), secret)
        self.assertIs(copy.deepcopy(secret), secret)

    def test_copied_dataclass_shares_the_secret(self) -> None:
        secret = self.make({"T": SENTINEL}).secret("T")
        holder = Holder("n", secret)
        self.assertIs(copy.copy(holder).token, secret)
        self.assertIs(copy.deepcopy(holder).token, secret)

    def test_secret_has_no_dict(self) -> None:
        secret = self.make().secret("T")
        self.assertFalse(hasattr(secret, "__dict__"))


class KeychainTests(TempProject):
    def test_found_strips_one_trailing_newline(self) -> None:
        runner = FakeRunner({"T": CommandResult(0, f"{SENTINEL}\n\n")})
        project = self.make(platform="darwin", runner=runner)
        self.assertEqual(project.secret("T").reveal(), SENTINEL + "\n")

    def test_argv_holds_key_and_no_value(self) -> None:
        runner = FakeRunner({"T": CommandResult(0, SENTINEL)})
        self.make(platform="darwin", runner=runner).secret("T").reveal()
        self.assertEqual(
            runner.calls,
            [["security", "find-generic-password", "-s", "sedaia-build", "-a", "T", "-w"]],
        )
        self.assertNotIn(SENTINEL, " ".join(runner.calls[0]))

    def test_not_found_is_missing(self) -> None:
        project = self.make(platform="darwin")
        with self.assertRaises(MissingKeysError):
            project.secret("T").reveal()

    def test_other_failure_names_key_only(self) -> None:
        runner = FakeRunner({"T": CommandResult(1, SENTINEL)})
        project = self.make(platform="darwin", runner=runner)
        with self.assertRaises(EnvError) as caught:
            project.secret("T").reveal()
        self.assertIn("T", str(caught.exception))
        self.assertNotIn(SENTINEL, str(caught.exception))

    def test_oserror_becomes_env_error(self) -> None:
        runner = FakeRunner()
        runner.error = FileNotFoundError(f"{SENTINEL} no such file")
        project = self.make(platform="darwin", runner=runner)
        with self.assertRaises(EnvError) as caught:
            project.secret("T").reveal()
        self.assertNotIn(SENTINEL, str(caught.exception))

    def test_skipped_off_darwin_and_for_env_keys(self) -> None:
        runner = FakeRunner({"T": CommandResult(0, SENTINEL)})
        project = self.make(platform="linux", runner=runner)
        with self.assertRaises(MissingKeysError):
            project.secret("T").reveal()
        mac = self.make(platform="darwin", runner=runner)
        with self.assertRaises(MissingKeysError):
            mac.env("T").get()
        self.assertEqual(runner.calls, [])

    def test_sources_come_before_keychain(self) -> None:
        runner = FakeRunner({"T": CommandResult(0, "keychain")})
        project = self.make({"T": "process"}, platform="darwin", runner=runner)
        self.assertEqual(project.secret("T").reveal(), "process")
        self.assertEqual(runner.calls, [])


class MaskingTests(TempProject):
    def test_masks_under_ci_flags_once_per_secret(self) -> None:
        for flag in ("GITHUB_ACTIONS", "FORGEJO_ACTIONS"):
            self.mask.truncate(0)
            self.mask.seek(0)
            project = self.make({"T": f"{SENTINEL}\n\nline2", flag: "true"})
            secret = project.secret("T")
            secret.reveal()
            secret.reveal()
            self.assertEqual(
                self.mask.getvalue(), f"::add-mask::{SENTINEL}\n::add-mask::line2\n"
            )

    def test_no_mask_without_flags_or_with_empty_flag(self) -> None:
        for environ in ({"T": SENTINEL}, {"T": SENTINEL, "GITHUB_ACTIONS": ""}):
            project = self.make(environ)
            project.secret("T").reveal()
        self.assertEqual(self.mask.getvalue(), "")

    def test_empty_value_is_not_masked(self) -> None:
        self.make({"T": "", "GITHUB_ACTIONS": "true"}).secret("T").reveal()
        self.assertEqual(self.mask.getvalue(), "")

    def test_plan_time_check_masks_and_reveal_does_not_repeat(self) -> None:
        project = self.make({"T": SENTINEL, "CI_X": "1", "GITHUB_ACTIONS": "true"})
        secret = project.secret("T")

        @project.task(secrets=["T"])
        def go() -> None:
            secret.reveal()

        project.run("go")
        self.assertEqual(self.mask.getvalue(), f"::add-mask::{SENTINEL}\n")

    def test_env_listing_does_not_mask(self) -> None:
        project = self.make({"T": SENTINEL, "GITHUB_ACTIONS": "true"})
        project.secret("T")
        with redirect_stdout(io.StringIO()):
            project.run("env")
        self.assertEqual(self.mask.getvalue(), "")


@dataclasses.dataclass
class Forge:
    name: str = "forge"
    token: Secret | None = None
    nested: list[Secret] = dataclasses.field(default_factory=lambda: [])


class SecretsFromTests(TempProject):
    def register(self, project: Project, events: list[TaskEvent] | None = None) -> list[str]:
        ran: list[str] = []
        if events is not None:
            project.subscribe(events.append)

        @project.task(secrets_from=[Forge])
        def publish() -> None:
            ran.append("publish")

        @project.task(secrets_from=[Forge])
        def other() -> None:
            ran.append("other")

        @project.task(depends_on=["publish"])
        def top() -> None:
            ran.append("top")

        return ran

    def test_unset_secret_fails_planning_before_events(self) -> None:
        project = self.make()
        project.config(Forge).token = project.secret("FORGE_TOKEN", description="the token")
        events: list[TaskEvent] = []
        ran = self.register(project, events)
        with self.assertRaises(MissingKeysError) as caught:
            project.run("publish")
        self.assertEqual(caught.exception.keys, ("FORGE_TOKEN",))
        self.assertEqual(events, [])
        self.assertEqual(ran, [])

    def test_set_secret_passes(self) -> None:
        project = self.make({"FORGE_TOKEN": SENTINEL})
        project.config(Forge).token = project.secret("FORGE_TOKEN")
        ran = self.register(project)
        project.run("top")
        self.assertEqual(ran, ["publish", "top"])

    def test_token_reassigned_after_registration_is_checked(self) -> None:
        project = self.make({"SECOND": SENTINEL})
        first = project.secret("FIRST")
        second = project.secret("SECOND")
        project.config(Forge).token = first
        ran = self.register(project)
        project.config(Forge).token = second
        project.run("publish")
        self.assertEqual(ran, ["publish"])
        project.config(Forge).token = first
        with self.assertRaisesRegex(MissingKeysError, "FIRST"):
            project.run("publish")

    def test_tasks_outside_the_graph_are_not_checked(self) -> None:
        project = self.make()
        project.config(Forge).token = project.secret("FORGE_TOKEN")
        project.task(name="plain")(lambda: None)
        self.register(project)
        project.run("plain")

    def test_only_direct_secret_fields_count(self) -> None:
        project = self.make()
        project.config(Forge).nested = [project.secret("NESTED")]
        ran = self.register(project)
        project.run("publish")
        self.assertEqual(ran, ["publish"])

    def test_missing_keys_listed_together_with_requirements(self) -> None:
        project = self.make()
        project.config(Forge).token = project.secret("FORGE_TOKEN")
        project.secret("OTHER")

        @project.task(secrets=["OTHER"], secrets_from=[Forge])
        def both() -> None:
            raise AssertionError("must not run")

        with self.assertRaises(MissingKeysError) as caught:
            project.run("both")
        self.assertEqual(caught.exception.keys, ("FORGE_TOKEN", "OTHER"))

    def test_non_dataclass_type_is_a_configuration_error(self) -> None:
        project = self.make()

        @project.task(secrets_from=[int])
        def go() -> None:
            raise AssertionError("must not run")

        with self.assertRaises(ConfigurationError):
            project.run("go")


class RequirementTests(TempProject):
    def test_all_missing_keys_reported_together_before_any_event(self) -> None:
        project = self.make()
        project.secret("FORGEJO_TOKEN", description="Forgejo token with repo write access")
        project.env("BLENDER_PATH")
        project.env("HAS_DEFAULT", default=None)
        events: list[TaskEvent] = []
        project.subscribe(events.append)

        @project.task(env=["BLENDER_PATH", "HAS_DEFAULT"], secrets=["FORGEJO_TOKEN"])
        def go() -> None:
            raise AssertionError("must not run")

        with self.assertRaises(MissingKeysError) as caught:
            project.run("go")
        self.assertEqual(
            str(caught.exception),
            "missing environment keys: BLENDER_PATH, "
            "FORGEJO_TOKEN (Forgejo token with repo write access)",
        )
        self.assertEqual(caught.exception.keys, ("BLENDER_PATH", "FORGEJO_TOKEN"))
        self.assertEqual(events, [])

    def test_undeclared_requirement_is_a_configuration_error(self) -> None:
        project = self.make()

        @project.task(secrets=["NOPE"])
        def go() -> None:
            pass

        with self.assertRaisesRegex(ConfigurationError, "undeclared environment keys: NOPE"):
            project.run("go")

    def test_only_planned_tasks_are_checked_including_dependencies(self) -> None:
        project = self.make()
        project.secret("A")
        project.secret("B")
        ran: list[str] = []

        @project.task(secrets=["A"])
        def needs_a() -> None:
            ran.append("a")

        @project.task(secrets=["B"])
        def needs_b() -> None:
            ran.append("b")

        @project.task(depends_on=["needs-a"])
        def top() -> None:
            ran.append("top")

        with self.assertRaisesRegex(MissingKeysError, "A") as caught:
            project.run("top")
        self.assertNotIn("B", caught.exception.keys)
        with self.assertRaises(MissingKeysError):
            project.run("needs-b")
        self.assertEqual(ran, [])

    def test_satisfied_requirements_run(self) -> None:
        self.write_dotenv(f"T={SENTINEL}\n")
        project = self.make()
        secret = project.secret("T")
        seen: list[str] = []

        @project.task(secrets=["T"])
        def go() -> None:
            seen.append(secret.reveal())

        project.run("go")
        self.assertEqual(seen, [SENTINEL])


class EnvTaskTests(TempProject):
    def run_env(self, project: Project) -> str:
        out = io.StringIO()
        with redirect_stdout(out):
            project.run("env")
        return out.getvalue()

    def test_listing_is_sorted_and_has_no_values(self) -> None:
        self.write_dotenv(f"FILE_KEY={SENTINEL}\n")
        project = self.make({"ENV_KEY": SENTINEL})
        project.secret("ZED", description="a secret")
        project.env("ENV_KEY", description="from process")
        project.env("FILE_KEY")
        project.env("DEFAULTED", default="d", description="has default")
        project.env("GONE")
        output = self.run_env(project)
        self.assertEqual(
            output,
            "DEFAULTED  env     default      has default\n"
            "ENV_KEY    env     environment  from process\n"
            "FILE_KEY   env     .env.local\n"
            "GONE       env     missing\n"
            "ZED        secret  missing      a secret\n",
        )
        self.assertNotIn(SENTINEL, output)

    def test_secret_source_is_reported(self) -> None:
        runner = FakeRunner({"T": CommandResult(0, SENTINEL)})
        project = self.make(platform="darwin", runner=runner)
        project.secret("T")
        self.assertIn("keychain", self.run_env(project))

    def test_keychain_failure_shows_error_and_listing_continues(self) -> None:
        runner = FakeRunner({"T": CommandResult(1, SENTINEL)})
        project = self.make({"A": "x"}, platform="darwin", runner=runner)
        project.secret("T")
        project.env("A")
        output = self.run_env(project)
        self.assertEqual(output, "A  env     environment\nT  secret  error\n")
        self.assertNotIn(SENTINEL, output)

    def test_no_keys(self) -> None:
        self.assertEqual(self.run_env(self.make()), "no environment keys declared\n")

    def test_env_task_is_registered_with_description(self) -> None:
        task = self.make().tasks.get("env")
        self.assertEqual(task.description, "List environment keys and secrets")


@dataclasses.dataclass
class Holder:
    name: str
    token: object


class RefusalTests(TempProject):
    def test_clean_data_passes(self) -> None:
        refuse_secrets({"a": [1, ("x", {2})], "b": Holder("n", None)}, "plan")

    def test_nested_secret_is_found_with_path(self) -> None:
        secret = self.make().secret("FORGEJO_TOKEN")
        cases = {
            "notes.token": {"notes": {"token": secret}},
            "a[1]": {"a": [0, secret]},
            "a[0].b": {"a": ({"b": secret},)},
            "h.token": {"h": Holder("n", secret)},
            "s[*]": {"s": frozenset({secret})},
            "x.<key>": {"x": {secret: 1}},
        }
        for path, data in cases.items():
            with self.assertRaises(SecretLeakError) as caught:
                refuse_secrets(data, "release-plan")
            self.assertEqual(
                str(caught.exception), f"release-plan: secret FORGEJO_TOKEN at {path}"
            )

    def test_top_level_and_cycles(self) -> None:
        secret = self.make().secret("T")
        with self.assertRaisesRegex(SecretLeakError, "T at \\(top level\\)"):
            refuse_secrets(secret, "w")
        loop: list[object] = []
        loop.append(loop)
        refuse_secrets(loop, "w")

    def test_json_default(self) -> None:
        secret = self.make({"T": SENTINEL}).secret("T")
        secret.reveal()
        with self.assertRaises(SecretLeakError) as caught:
            json.dumps({"a": secret}, default=json_default)
        self.assertNotIn(SENTINEL, str(caught.exception))
        with self.assertRaises(TypeError):
            json.dumps({"a": object()}, default=json_default)
        self.assertEqual(json.dumps({"a": 1}, default=json_default), '{"a": 1}')


class RedactionTests(TempProject):
    def test_redact_replaces_longest_first_and_skips_unresolved(self) -> None:
        project = self.make({"A": "abc", "B": "abcdef", "C": ""})
        for key in ("A", "B", "C"):
            project.secret(key).reveal()
        project.secret("D")
        self.assertEqual(project.redact("x abcdef y abc z"), "x *** y *** z")

    def test_failures_are_redacted_in_events_and_errors(self) -> None:
        project = self.make({"T": SENTINEL})
        secret = project.secret("T")
        events: list[TaskEvent] = []
        project.subscribe(events.append)

        @project.task(secrets=["T"])
        def bad() -> None:
            raise SedaiaBuildError(f"upload rejected {secret.reveal()}")

        with self.assertRaises(TaskFailedError) as caught:
            project.run("bad")
        self.assertEqual(str(caught.exception), "bad: upload rejected ***")
        self.assertIsInstance(caught.exception.cause, SedaiaBuildError)
        self.assertNotIn(SENTINEL, repr(events))

    def test_non_sedaia_errors_are_redacted_in_events(self) -> None:
        project = self.make({"T": SENTINEL})
        secret = project.secret("T")
        events: list[TaskEvent] = []
        project.subscribe(events.append)

        @project.task(secrets=["T"])
        def bad() -> None:
            raise ValueError(f"oops {secret.reveal()}")

        with self.assertRaises(ValueError):
            project.run("bad")
        self.assertIn("ValueError: oops ***", repr(events))
        self.assertNotIn(SENTINEL, repr(events))


class SentinelTests(TempProject):
    """The sentinel value, placed in each source in turn, never shows up in output."""

    def scenarios(self) -> list[tuple[str, Project, FakeRunner]]:
        result: list[tuple[str, Project, FakeRunner]] = []
        runner = FakeRunner()
        result.append(("environment", self.make({"T": SENTINEL}), runner))
        self.write_dotenv(f"T={SENTINEL}\n")
        result.append(("dotenv", self.make(), runner))
        (self.root / ".env.local").unlink()
        mac = FakeRunner({"T": CommandResult(0, SENTINEL + "\n")})
        result.append(("keychain", self.make(platform="darwin", runner=mac), mac))
        return result

    def test_sentinel_never_appears_except_the_mask_line(self) -> None:
        for label, project, _ in self.scenarios():
            with self.subTest(source=label):
                if label == "dotenv":
                    self.write_dotenv(f"T={SENTINEL}\n")
                secret = project.secret("T", description="the token")
                events: list[TaskEvent] = []
                project.subscribe(events.append)
                texts: list[str] = [str(secret), repr(secret)]

                for attempt in (
                    lambda: f"{secret}",
                    lambda: format(secret),
                    lambda: refuse_secrets({"x": [secret]}, "plan"),
                    lambda: json.dumps([secret], default=json_default),
                    lambda: project.secret("T", description="other"),
                    lambda: project.env("T"),
                ):
                    with self.assertRaises(SedaiaBuildError) as caught:
                        attempt()
                    texts.append(str(caught.exception))

                @project.task(secrets=["T"])
                def fail() -> None:
                    raise SedaiaBuildError(f"server said {secret.reveal()}")

                @project.task(secrets=["T"])
                def crash() -> None:
                    raise RuntimeError(secret.reveal())

                for name in ("fail", "crash"):
                    out = io.StringIO()
                    with redirect_stdout(out):
                        try:
                            project.run(name)
                        except (TaskFailedError, RuntimeError) as error:
                            if isinstance(error, TaskFailedError):
                                texts.append(str(error))
                        project.run("env")
                    texts.append(out.getvalue())
                texts.append(repr(events))
                texts.append(project.redact(f"leak {SENTINEL}"))
                for text in texts:
                    self.assertNotIn(SENTINEL, text)
                self.assertEqual(self.mask.getvalue(), "")

    def test_sentinel_in_mask_line_only_under_ci(self) -> None:
        project = self.make({"T": SENTINEL, "GITHUB_ACTIONS": "true"})
        project.secret("T").reveal()
        self.assertEqual(self.mask.getvalue(), f"::add-mask::{SENTINEL}\n")

    def test_missing_and_keychain_failure_errors_hold_no_value(self) -> None:
        for runner in (FakeRunner({"T": CommandResult(9, SENTINEL)}), FakeRunner()):
            project = self.make({"OTHER": SENTINEL}, platform="darwin", runner=runner)
            project.secret("T")

            @project.task(secrets=["T"])
            def go() -> None:
                pass

            with self.assertRaises(SedaiaBuildError) as caught:
                project.run("go")
            self.assertNotIn(SENTINEL, str(caught.exception))

    def test_environment_is_constructible_directly(self) -> None:
        environment = Environment(self.root, environ={"T": SENTINEL}, platform="linux")
        self.assertIsInstance(environment.secret("T", description=""), Secret)


if __name__ == "__main__":
    unittest.main()
