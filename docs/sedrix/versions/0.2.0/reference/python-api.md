---
title: Python API
description: The classes and functions a build.py, a build_logic package or a plugin uses from Sedrix.
sidebar:
    label: Python API
    order: 3
---

`build.py`, `build_logic/` and plugins use the names the `sedrix` package exports, and the plugin modules in `sedrix.plugins`:

```python
from sedrix import (
    Env, Lazy, Option, Plugin, Project, Prop, Secret, SedrixError, Version,
    bool_flag, lazy, resolve,
)
from sedrix.plugins import blender, changelog, forgejo, git, github, release
```

Sedrix is in initial development: any of these may change in a minor release.

## Project

`Project(build_file)` is one build: its root folder, configuration, tasks and environment. `build.py` creates it as `project = Project(__file__)`, and Sedrix fails to load a `build.py` without a module-level `project`.

| Member                                     | Description                                                                                                                           |
| ------------------------------------------ | ------------------------------------------------------------------------------------------------------------------------------------- |
| `root`                                     | The project folder: the folder holding `build.py`, as an absolute `Path`.                                                             |
| `apply(*plugins)`                          | Apply each plugin. A plugin already applied is skipped, so plugins may apply the plugins they need.                                   |
| `configure(T)`                             | A context manager giving the project's one instance of dataclass `T`, created from its defaults on first use.                         |
| `config(T)`                                | The same instance, without a `with` block. For use in tasks.                                                                          |
| `env(key, *, default, parse, description)` | Declare an environment key; returns an `Env`. See [Environment and secrets](../guides/environment-and-secrets.md). |
| `secret(key, *, description)`              | Declare a secret; returns a `Secret`.                                                                                                 |
| `task(name=None, *, ...)`                  | A decorator that registers a task. See [Add a task](../guides/custom-tasks.md#add-a-task).                         |
| `option(name)`                             | Whether the running task was given flag `--name`. Only while a task runs, and only for flags it declared.                             |
| `tasks`                                    | A read-only view of the registered tasks: `get(name)`, `all()`, `in`, iteration and `len`.                                            |
| `subscribe(listener)`                      | Call `listener` with each task event; returns a function that removes it.                                                             |
| `run(*names, options=None)`                | Run tasks and their dependencies. `options` maps a task name to its flags. The command line calls this.                               |
| `redact(text)`                             | `text` with the value of every secret read so far replaced by `***`.                                                                  |

A configuration type for `configure` must be a dataclass whose fields all have defaults.

## Plugin

`Plugin` is the protocol for plugins: anything with an `apply(project)` method. The built-in plugins are classes with an `apply` classmethod, so the class itself is applied: `project.apply(blender.Toolchain)`.

## Option

`Option(name, description="")` declares a boolean flag a task accepts, given as `--name`. The name is lowercase words joined by `-`, such as `dry-run`; `help` is reserved.

## Version

`Version(text)` is an immutable [semantic version](https://semver.org/spec/v2.0.0.html). Text that is not a semantic version raises `VersionError`.

```python
>>> v = Version("1.3.0-rc.1")
>>> v.is_prerelease, v.display, v.base
(True, '1.3.0 RC1', Version('1.3.0'))
>>> Version("1.3.0-rc.1") < Version("1.3.0")
True
```

| Member          | Description                                                                                         |
| --------------- | --------------------------------------------------------------------------------------------------- |
| `major`, `minor`, `patch` | The numbers.                                                                              |
| `prerelease`    | The pre-release part, `rc.1` in `1.3.0-rc.1`, or `None`.                                            |
| `build`         | The build metadata, `build.5` in `1.3.0+build.5`, or `None`.                                        |
| `is_prerelease` | Whether there is a pre-release part.                                                                |
| `display`       | The version written for people: `1.3.0 RC1`, `2.0.0 Beta 2`, `1.2.3`. Build metadata is dropped.  |
| `base`          | The version without pre-release and build parts.                                                    |
| `str(v)`        | The text the version was made from.                                                                 |

Versions compare and sort by semver precedence. Build metadata is ignored for equality, hashing and ordering.

## Lazy values

Some values can only be worked out when a task runs. A lazy value wraps a function that computes it once, on first use.

| Name          | Description                                                                                                  |
| ------------- | ------------------------------------------------------------------------------------------------------------ |
| `lazy(fn)`    | Wrap a function with no arguments as a `Lazy`. It is called on the first `get()`, and its result kept.       |
| `Lazy[T]`     | The lazy value type. `get()` returns the value. A call that raises is not kept, so the next `get()` tries again. |
| `Prop[T]`     | A type alias for "a `T` or a `Lazy[T]`", for settings that accept either.                                    |
| `resolve(v)`  | `v.get()` for a lazy value, `v` itself otherwise.                                                            |

```python
from sedrix import lazy, resolve

name = lazy(lambda: "sample extension")
resolve(name)       # "sample extension"
resolve("plain")    # "plain"
```

## Env

`project.env(...)` returns an `Env[T]`, a lazy value for an environment key. `get()` or `resolve()` reads it from the first source that has it, then applies `parse`. A key with no value and no default raises `MissingKeysError` naming it; a value `parse` rejects raises `EnvError` naming the key.

| Member        | Description                              |
| ------------- | ---------------------------------------- |
| `key`         | The key's name.                          |
| `description` | The description given when declared.     |
| `has_default` | Whether the key has a default.           |

`bool_flag(text)` is a ready-made `parse` function: `true`, `1`, `yes`, `on` and `false`, `0`, `no`, `off`, in any case.

## Secret

`project.secret(...)` returns a `Secret`.

| Member        | Description                                                                          |
| ------------- | ------------------------------------------------------------------------------------ |
| `key`         | The key's name.                                                                      |
| `description` | The description given when declared.                                                 |
| `reveal()`    | The value. Raises `MissingKeysError` naming the key when no source has it.          |

`str()` and `repr()` give `Secret(KEY=***)`; formatting or pickling a secret raises `SecretLeakError`. A `Secret` is not a lazy value, so `resolve()` never returns its value.

## Errors

Every error Sedrix raises on purpose is a `SedrixError`. The command line prints a `SedrixError` from a task on one line; any other exception ends the run with a traceback. The subclasses live in `sedrix.errors`:

| Error                | Raised when                                                                                      |
| -------------------- | ------------------------------------------------------------------------------------------------ |
| `ConfigurationError` | The project's configuration is invalid: a bad setting, unknown task, bad flag or undeclared key. |
| `MissingKeysError`   | Declared environment keys have no value. A `ConfigurationError`; lists every key.                |
| `VersionError`       | A string is not a semantic version.                                                              |
| `TaskError`          | A task could not be registered, planned or run.                                                  |
| `TaskCycleError`     | Tasks depend on each other in a cycle. A `TaskError`.                                            |
| `TaskFailedError`    | A task raised a `SedrixError`. A `TaskError`; `task` and `cause` hold the task name and error.   |
| `SecretLeakError`    | Something tried to turn a `Secret` into text or data.                                            |
| `EnvError`           | An environment source or a `parse` function failed.                                              |
| `ManifestError`      | The manifest is stale or missing, or could not be read or written.                               |
| `BuildError`         | Fetching Blender's scripts, validating or building failed, or the Blender pin is out of range.   |
| `ChangelogError`     | The changelog file is missing or unreadable, or a section is missing or empty.                   |
| `GitError`           | A git command failed, or the release branch, clean tree or free tag check failed.                |
| `ReleaseError`       | A release rule is broken, or a release plan is malformed.                                        |
| `PublishError`       | A forge request or a publish step failed.                                                        |

Error messages name keys, never secret values.
