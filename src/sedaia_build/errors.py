"""Errors the tool raises on purpose.

Pattern: none (exception types).
"""

from collections.abc import Sequence


class SedaiaBuildError(Exception):
    """Base for every error the tool raises on purpose.

    Pattern: none (exception type).
    """


class VersionError(SedaiaBuildError):
    """A string is not a semantic version.

    Pattern: none (exception type).
    """


class ConfigurationError(SedaiaBuildError):
    """A project's configuration is invalid.

    Pattern: none (exception type).
    """


class TaskError(SedaiaBuildError):
    """A task could not be registered, planned or run.

    Pattern: none (exception type).
    """


class TaskCycleError(TaskError):
    """The requested tasks depend on each other in a cycle.

    Pattern: none (exception type).
    """


class TaskFailedError(TaskError):
    """A task raised a `SedaiaBuildError`; carries the task name and the cause.

    Pattern: none (exception type).
    """

    def __init__(self, task: str, cause: SedaiaBuildError, message: str | None = None) -> None:
        """`message` replaces `str(cause)` in the text, so a caller can pass a redacted one."""
        super().__init__(f"{task}: {cause if message is None else message}")
        self.task = task
        self.cause = cause


class SecretLeakError(SedaiaBuildError):
    """Something tried to turn a `Secret` into text or data; names the key, never the value.

    Pattern: none (exception type).
    """


class EnvError(SedaiaBuildError):
    """An environment source or a parser failed; names the key, never a secret's value.

    Pattern: none (exception type).
    """


class MissingKeysError(ConfigurationError):
    """Declared environment keys have no value; lists every one by name and description.

    Pattern: none (exception type).
    """

    def __init__(self, keys: Sequence[tuple[str, str]]) -> None:
        listed = ", ".join(f"{key} ({text})" if text else key for key, text in keys)
        super().__init__(f"missing environment keys: {listed}")
        self.keys = tuple(key for key, _ in keys)


class ManifestError(SedaiaBuildError):
    """A manifest file is stale or missing, or could not be read or written.

    Pattern: none (exception type).
    """


class BuildError(SedaiaBuildError):
    """Fetching Blender's build scripts or running a validate or build command failed.

    Pattern: none (exception type).
    """


class ChangelogError(SedaiaBuildError):
    """The changelog file is missing or unreadable, or lacks or empties a needed section.

    Pattern: none (exception type).
    """


class GitError(SedaiaBuildError):
    """A git command failed, or a git rule (release branch, clean tree, free tag) is broken.

    Pattern: none (exception type).
    """


class ReleaseError(SedaiaBuildError):
    """A release rule (notes, artifacts, Blender pin, CI output) is broken, or a plan is malformed.

    Pattern: none (exception type).
    """


class PublishError(SedaiaBuildError):
    """A forge request failed or a publish step could not finish; never carries a secret's value.

    Pattern: none (exception type).
    """
