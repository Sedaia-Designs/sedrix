"""The release plugin: the shared release configuration and the `release-plan` task.

Pattern: Builder (`Release` is configured field by field and validated as it is set, through
`sedrix.config`), Facade (`make_plan` and the `release-plan` task hide the resolving,
the checks and the writing behind one call), and Adapter (`ReleasePlan.to_json` and
`load_plan` convert between the plan and its JSON text, so step 9's publishers read the same
schema and nothing past `load_plan` sees raw JSON). Git is reached only through the injected
`git.Vcs` (Strategy), so tests swap in a fake.
"""

import json
import re
import sys
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath
from typing import TYPE_CHECKING, cast

from sedrix.config import Validated, non_empty_text, setting
from sedrix.env import json_default, refuse_secrets, run_command
from sedrix.errors import ConfigurationError, GitError, ReleaseError
from sedrix.lazy import Lazy, Prop, resolve
from sedrix.plugins import git
from sedrix.plugins.blender import Extension, Toolchain, check_build_blender, package_path
from sedrix.tasks import Option
from sedrix.version import Version

if TYPE_CHECKING:
    from sedrix.project import Project

SCHEMA = 1
PLAN_NAME = "release-plan.json"
GITHUB_OUTPUT = "GITHUB_OUTPUT"
BUILTIN_OUTPUTS = (
    "id",
    "name",
    "version",
    "tag",
    "title",
    "package",
    "prerelease",
    "blender_version",
)

_OUTPUT_NAME = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")
_VERSION = re.compile(r"[0-9]+\.[0-9]+\.[0-9]+")
_PLAN_KEYS = (
    "schema",
    "id",
    "name",
    "version",
    "tag",
    "title",
    "prerelease",
    "blender_version",
    "package",
    "artifacts",
    "notes",
    "outputs",
)


def _text_or_lazy(check: Callable[[str], None]) -> Callable[[object], None]:
    def run(value: object) -> None:
        refuse_secrets(value, "release")
        if isinstance(value, Lazy):
            return
        if not isinstance(value, str):
            raise ValueError("must be a string or a lazy string")
        check(value)

    return run


def _single_line(text: str) -> None:
    if "\n" in text or "\r" in text:
        raise ValueError("must be a single line")
    non_empty_text(text)


def _notes_text(text: str) -> None:
    non_empty_text(text)


def _tag_text(text: str) -> None:
    git.git_name(text)


def _relative_path(text: str) -> None:
    non_empty_text(text)
    path = PurePosixPath(text.replace("\\", "/"))
    if path.is_absolute() or Path(text).is_absolute() or ".." in path.parts:
        raise ValueError("must be a relative path inside the project")


def _artifacts(value: object) -> None:
    refuse_secrets(value, "release")
    if not isinstance(value, list):
        raise ValueError("must be a list")
    for item in cast(list[object], value):
        if isinstance(item, str):
            _relative_path(item)
        elif not isinstance(item, Lazy):
            raise ValueError(f"must hold only paths or lazy paths, found {item!r}")


def _versions(value: object) -> None:
    refuse_secrets(value, "release")
    if not isinstance(value, list):
        raise ValueError("must be a list")
    for item in cast(list[object], value):
        if not isinstance(item, (Version, Lazy)):
            raise ValueError(f"must hold only Versions or lazy Versions, found {item!r}")


def _outputs(value: object) -> None:
    refuse_secrets(value, "release")
    if not isinstance(value, dict):
        raise ValueError("must be a dict")
    for name, item in cast(dict[object, object], value).items():
        if not isinstance(name, str) or not _OUTPUT_NAME.fullmatch(name):
            raise ValueError(f"output names must match [A-Za-z_][A-Za-z0-9_]*, found {name!r}")
        if name in BUILTIN_OUTPUTS:
            raise ValueError(f"output name {name!r} is built in")
        if not isinstance(item, (str, Lazy)):
            raise ValueError(f"output {name!r} must be a string or a lazy string")


@dataclass
class Release(Validated):
    """What one release is called and ships, edited with `project.configure(release.Release)`.

    Pattern: Builder. `project.apply(release.Release)` applies `blender.Toolchain` and
    `git.Git` and registers the `release-plan` task. `tag` and `title` default (when `None`)
    to `v<version>` and `<name> <version.display>` of `blender.Extension`; `notes` is
    required when the plan is made, typically `changelog.notes(project)`. `artifacts` holds
    project-relative paths or lazy paths (`lazy(lambda: ...)`), which are resolved and checked
    when the plan is made.
    """

    label = "release.Release"

    tag: Prop[str] | None = setting(_text_or_lazy(_tag_text), nullable=True)
    title: Prop[str] | None = setting(_text_or_lazy(_single_line), nullable=True)
    notes: Prop[str] | None = setting(_text_or_lazy(_notes_text), nullable=True)
    artifacts: list[Prop[str]] = setting(_artifacts, default_factory=list)
    versions: list[Prop[Version]] = setting(_versions, default_factory=list)
    outputs: dict[str, Prop[str]] = setting(_outputs, default_factory=dict)

    @classmethod
    def apply(cls, project: "Project") -> None:
        """Apply the toolchain and git plugins and register the `release-plan` task."""
        project.apply(Toolchain, git.Git)
        register_release_tasks(project, vcs=git.GitCli(project.root, run_command))

    def validate(self) -> None:
        """Raise unless the configuration is valid (no secrets, every field still passes)."""
        refuse_secrets(self, "release")
        self.validate_all()


@dataclass(frozen=True)
class ReleasePlan:
    """Everything a release needs, resolved and checked; the contents of `release-plan.json`.

    Pattern: Adapter (`to_json` and `load_plan` convert to and from the JSON schema).
    `package` and `artifacts` are root-relative POSIX paths.
    """

    id: str
    name: str
    version: str
    tag: str
    title: str
    prerelease: bool
    blender_version: str
    package: str
    artifacts: tuple[str, ...]
    notes: str
    outputs: Mapping[str, str] = field(default_factory=lambda: dict[str, str]())

    def to_json(self) -> str:
        """The plan as JSON text (schema 1): indented, UTF-8 friendly, one final newline."""
        refuse_secrets(self, "release-plan")
        data: dict[str, object] = {
            "schema": SCHEMA,
            "id": self.id,
            "name": self.name,
            "version": self.version,
            "tag": self.tag,
            "title": self.title,
            "prerelease": self.prerelease,
            "blender_version": self.blender_version,
            "package": self.package,
            "artifacts": list(self.artifacts),
            "notes": self.notes,
            "outputs": dict(self.outputs),
        }
        return json.dumps(data, indent=2, ensure_ascii=False, default=json_default) + "\n"

    def ci_outputs(self) -> list[tuple[str, str]]:
        """The CI step outputs in order: the built-in ones, then the project's extras."""
        return [
            ("id", self.id),
            ("name", self.name),
            ("version", self.version),
            ("tag", self.tag),
            ("title", self.title),
            ("package", PurePosixPath(self.package).name),
            ("prerelease", "true" if self.prerelease else "false"),
            ("blender_version", self.blender_version),
            *self.outputs.items(),
        ]


def _malformed(reason: str) -> ReleaseError:
    return ReleaseError(f"malformed release plan: {reason}")


def _text(data: Mapping[str, object], key: str) -> str:
    value = data[key]
    if not isinstance(value, str):
        raise _malformed(f"{key!r} must be a string")
    return value


def load_plan(text: str) -> ReleasePlan:
    """Read a plan from JSON text; anything else than schema 1 raises `ReleaseError`."""
    try:
        loaded: object = json.loads(text)
    except ValueError as error:
        raise _malformed(f"not JSON ({error})") from None
    if not isinstance(loaded, dict):
        raise _malformed("the top level must be an object")
    data = cast(dict[str, object], loaded)
    if data.get("schema") != SCHEMA or isinstance(data.get("schema"), bool):
        raise _malformed(f"unsupported schema {data.get('schema')!r}, expected {SCHEMA}")
    if set(data) != set(_PLAN_KEYS):
        missing = [key for key in _PLAN_KEYS if key not in data]
        extra = sorted(set(data) - set(_PLAN_KEYS))
        raise _malformed(f"missing keys {missing}, unknown keys {extra}")
    prerelease = data["prerelease"]
    if not isinstance(prerelease, bool):
        raise _malformed("'prerelease' must be true or false")
    artifacts = data["artifacts"]
    if not isinstance(artifacts, list) or not all(
        isinstance(item, str) for item in cast(list[object], artifacts)
    ):
        raise _malformed("'artifacts' must be a list of strings")
    outputs = data["outputs"]
    if not isinstance(outputs, dict) or not all(
        isinstance(key, str) and isinstance(item, str)
        for key, item in cast(dict[object, object], outputs).items()
    ):
        raise _malformed("'outputs' must be an object of strings")
    return ReleasePlan(
        id=_text(data, "id"),
        name=_text(data, "name"),
        version=_text(data, "version"),
        tag=_text(data, "tag"),
        title=_text(data, "title"),
        prerelease=prerelease,
        blender_version=_text(data, "blender_version"),
        package=_text(data, "package"),
        artifacts=tuple(cast(list[str], artifacts)),
        notes=_text(data, "notes"),
        outputs=dict(cast(dict[str, str], outputs)),
    )


def _check_artifacts(root: Path, artifacts: Sequence[str], package: Path) -> list[str]:
    """Check each artifact and return the root-relative POSIX paths; names must be unique."""
    real_root = root.resolve()
    shown: list[str] = []
    seen: dict[str, str] = {package.name: package.relative_to(real_root).as_posix()}
    for item in artifacts:
        relative = PurePosixPath(item.replace("\\", "/"))
        path = root / relative
        if not path.resolve().is_relative_to(real_root):
            raise ReleaseError(
                f"release.Release.artifacts: {item!r} must resolve inside the project"
            )
        if not path.is_file():
            raise ReleaseError(f"release.Release.artifacts: {item!r} is not a file")
        text = relative.as_posix()
        earlier = seen.get(path.name)
        if earlier is not None:
            raise ReleaseError(
                f"release.Release.artifacts: {text!r} and {earlier!r} share the file name "
                f"{path.name!r}; names must be unique, package included"
            )
        seen[path.name] = text
        shown.append(text)
    return shown


def make_plan(project: "Project") -> ReleasePlan:
    """Resolve and check everything except git, and return the plan.

    Lazies are resolved here, never while `build.py` runs. Raises `ConfigurationError` for
    invalid or missing configuration, `BuildError` when the pinned build Blender is outside the
    manifest's range, `ReleaseError` for a broken release rule and `SecretLeakError` if a
    `Secret` is anywhere in the release.
    """
    extension = project.config(Extension)
    extension.validate()
    toolchain = project.config(Toolchain)
    toolchain.validate()
    config = project.config(Release)
    config.validate()
    version = cast(Version, extension.version)

    tag = resolve(config.tag) if config.tag is not None else f"v{version}"
    title = (
        resolve(config.title)
        if config.title is not None
        else f"{extension.name} {version.display}"
    )
    notes = resolve(config.notes) if config.notes is not None else None
    extra_versions = [resolve(item) for item in config.versions]
    extras = {name: resolve(item) for name, item in config.outputs.items()}
    artifact_paths = [resolve(item) for item in config.artifacts]
    refuse_secrets([tag, title, notes, extra_versions, extras, artifact_paths], "release-plan")

    if notes is None:
        raise ConfigurationError(
            f"{config.label}.notes: not set; assign notes, such as changelog.notes(project)"
        )
    resolved: list[tuple[str, object, Callable[[str], None]]] = [
        ("tag", tag, _tag_text),
        ("title", title, _single_line),
        ("notes", notes, _notes_text),
    ]
    for name, value, check in resolved:
        if not isinstance(value, str):
            raise ConfigurationError(f"{config.label}.{name}: must resolve to a string")
        try:
            check(value)
        except ValueError as error:
            raise ConfigurationError(f"{config.label}.{name}: {error} (got {value!r})") from None
    for item in cast(list[object], extra_versions):
        if not isinstance(item, Version):
            raise ConfigurationError(f"{config.label}.versions: must resolve to Versions")
    for name, value in cast(dict[str, object], extras).items():
        if not isinstance(value, str):
            raise ConfigurationError(f"{config.label}.outputs[{name!r}]: must resolve to a string")

    checked_artifacts: list[str] = []
    for value in cast(list[object], artifact_paths):
        if not isinstance(value, str):
            raise ConfigurationError(f"{config.label}.artifacts: must resolve to strings")
        try:
            _relative_path(value)
        except ValueError as error:
            raise ConfigurationError(f"{config.label}.artifacts: {error} (got {value!r})") from None
        checked_artifacts.append(value)

    blender = check_build_blender(toolchain, extension)
    package = package_path(project.root, toolchain, extension)
    artifacts = _check_artifacts(project.root, checked_artifacts, package)

    plan = ReleasePlan(
        id=cast(str, extension.id),
        name=cast(str, extension.name),
        version=str(version),
        tag=tag,
        title=title,
        prerelease=version.is_prerelease or any(item.is_prerelease for item in extra_versions),
        blender_version=blender,
        package=package.relative_to(project.root.resolve()).as_posix(),
        artifacts=tuple(artifacts),
        notes=notes,
        outputs=extras,
    )
    for name, value in plan.ci_outputs():
        if "\n" in value or "\r" in value:
            raise ReleaseError(f"CI output {name!r} must not contain a line break")
    return plan


def write_ci_outputs(path: Path, plan: ReleasePlan) -> None:
    """Append the plan's `key=value` lines to the CI outputs file at `path` (UTF-8)."""
    pairs = plan.ci_outputs()
    refuse_secrets(pairs, "ci outputs")
    for name, value in pairs:
        if "\n" in value or "\r" in value:
            raise ReleaseError(f"CI output {name!r} must not contain a line break")
    text = "".join(f"{name}={value}\n" for name, value in pairs)
    try:
        with path.open("a", encoding="utf-8", newline="\n") as handle:
            handle.write(text)
    except OSError as error:
        raise ReleaseError(f"cannot write CI outputs: {error.strerror or error}") from None


def register_release_tasks(project: "Project", vcs: git.Vcs) -> None:
    """Register the `release-plan` task on `project`; every git question goes to `vcs`."""
    output_file = project.env(
        GITHUB_OUTPUT,
        default=None,
        description="File that CI steps append outputs to (used by release-plan --github-output)",
    )

    @project.task(
        "release-plan",
        description="Check the release and write the release plan",
        options=[
            Option("github-output", f"append the CI step outputs to the file in {GITHUB_OUTPUT}"),
            Option("dry-run", "check and print the plan, write nothing, and warn about git"),
        ],
    )
    def release_plan() -> None:
        dry_run = project.option("dry-run")
        wants_outputs = project.option("github-output")
        plan = make_plan(project)
        json_text = plan.to_json()
        outputs_path: Path | None = None
        if wants_outputs and not dry_run:
            value = resolve(output_file)
            if not value:
                raise ReleaseError(f"{GITHUB_OUTPUT} is not set, so --github-output has no file")
            outputs_path = Path(value)

        checks: tuple[Callable[[], None], ...] = (
            lambda: git.check_release_branch(project, vcs),
            lambda: git.check_clean(project, vcs),
            lambda: git.check_tag_free(project, plan.tag, vcs),
        )
        for check in checks:
            try:
                check()
            except GitError as error:
                if not dry_run:
                    raise
                print(f"warning: {error}", file=sys.stderr)

        if dry_run:
            if wants_outputs:
                print("--dry-run given: ignoring --github-output, nothing is written", file=sys.stderr)
            print(json_text, end="")
            return

        relative = PurePosixPath(plan.package).parent / PLAN_NAME
        shown = relative.as_posix()
        folder = project.root.resolve() / relative.parent
        try:
            folder.mkdir(parents=True, exist_ok=True)
            (project.root.resolve() / relative).write_bytes(json_text.encode("utf-8"))
        except OSError as error:
            raise ReleaseError(f"cannot write {shown}: {error.strerror or error}") from None
        print(f"wrote {shown}")
        if outputs_path is not None:
            write_ci_outputs(outputs_path, plan)
            print(f"appended CI outputs to {GITHUB_OUTPUT}")
        print(f"{plan.title} -> tag {plan.tag}, package {PurePosixPath(plan.package).name}")
        print(f"pre-release: {'yes' if plan.prerelease else 'no'}")

