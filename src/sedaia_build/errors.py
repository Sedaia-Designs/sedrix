"""Errors the tool raises on purpose.

Pattern: none (exception types).
"""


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

    def __init__(self, task: str, cause: SedaiaBuildError) -> None:
        super().__init__(f"{task}: {cause}")
        self.task = task
        self.cause = cause
