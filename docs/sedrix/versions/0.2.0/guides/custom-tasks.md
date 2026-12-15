---
title: Project tasks and plugins
description: Add a project's own tasks, settings and plugins to Sedrix, and keep build.py to settings.
sidebar:
    order: 5
---

The built-in plugins cover building and releasing an extension. A project adds its own work, such as generating a file or bundling extra data, as tasks, and its own settings as configuration types.

## Keep build.py to settings

`build.py` should read like a list of settings. Put code that computes or decides into a `build_logic/` package next to it:

```text
my-extension/
├── build.py
├── build_logic/
│   └── __init__.py
├── CHANGELOG.md
└── src/
    └── __init__.py
```

While `build.py` runs, the project root is first on Python's import path, so `build.py` can `import build_logic`. Sedrix compiles `build.py` from source on every run and never caches it.

## Add a task

A task is a function with no arguments, registered with `@project.task`:

```python
@project.task(description="Say hello")
def hello() -> None:
    print("hello")
```

The task's name is the function's name with `_` turned into `-`; pass `name=` to choose another. Run it with `uv run sedrix hello`. A task fails by raising an error; raise a `SedrixError` subclass for an expected failure, so Sedrix reports it on one line instead of as a traceback.

`@project.task` takes:

| Argument       | Meaning                                                                                   |
| -------------- | ----------------------------------------------------------------------------------------- |
| `name`         | The task's name. Default: the function's name, with `_` as `-`.                           |
| `description`  | One line shown by `--list` and `TASK --help`.                                             |
| `depends_on`   | Names of tasks that must run first, such as `["build"]`.                                 |
| `options`      | The boolean flags the task accepts, as `Option`s.                                         |
| `env`          | Environment keys the task needs; checked before the run starts.                           |
| `secrets`      | Secrets the task needs; checked before the run starts.                                    |
| `secrets_from` | Configuration types whose `Secret` fields the task needs, checked like `secrets`.         |

### Depend on other tasks

```python
@project.task(depends_on=["build"], description="Copy the package to the shared folder")
def share() -> None:
    ...
```

`uv run sedrix share` runs `manifest`, `validate` and `build` first. A dependency cycle is reported before anything runs.

### Accept flags

```python
from sedrix import Option

@project.task(description="Say hello", options=[Option("loud", "print in upper case")])
def hello() -> None:
    text = "hello"
    print(text.upper() if project.option("loud") else text)
```

```sh
uv run sedrix hello --loud
```

Flag names are lowercase words joined by `-`; `help` is reserved. `project.option(name)` works only while the task runs, and only for flags the running task declared.

## Add settings

A configuration type is a dataclass whose fields all have defaults. `project.configure` creates the project's one instance on first use:

```python
# build_logic/__init__.py
from dataclasses import dataclass, field

@dataclass
class Bundle:
    data_dir: str = "data"
    extra_files: list[str] = field(default_factory=list)
```

```python
# build.py
from build_logic import Bundle

with project.configure(Bundle) as bundle:
    bundle.data_dir = "assets"
```

A task reads it with `project.config(Bundle)`, which returns the same instance without a `with` block.

### Values worked out later

Some values can only be known when a task runs, such as something read from git or from a file the build creates. Wrap them in `lazy(...)`; `resolve(...)` returns a plain value unchanged and calls a lazy one, once:

```python
from sedrix import Prop, lazy, resolve

@dataclass
class Greeting:
    name: Prop[str] = "world"

with project.configure(Greeting) as greeting:
    greeting.name = lazy(lambda: "sample extension")

@project.task(description="Say hello")
def hello() -> None:
    print(f"hello, {resolve(project.config(Greeting).name)}")
```

`Prop[str]` means "a `str` or a lazy `str`". Several built-in settings accept lazy values, such as `release.Release.notes`, `release.Release.artifacts` and `blender.Toolchain.package_name`.

## Write a plugin

A plugin is anything with an `apply(project)` method; a class with a `classmethod` is the usual form. It registers its tasks and declares its keys:

```python
# build_logic/__init__.py
from dataclasses import dataclass

from sedrix import Project, SedrixError
from sedrix.plugins import blender


class ShareError(SedrixError):
    """The package could not be shared."""


@dataclass
class Share:
    folder: str = "shared"

    @classmethod
    def apply(cls, project: Project) -> None:
        project.apply(blender.Toolchain)
        token = project.secret("SHARE_TOKEN", description="Token for the shared folder")

        @project.task(depends_on=["build"], secrets=["SHARE_TOKEN"], description="Share the package")
        def share() -> None:
            config = project.config(cls)
            ...  # use token.reveal() only where the value is sent
```

```python
# build.py
from build_logic import Share

project.apply(Share)

with project.configure(Share) as share:
    share.folder = "builds"
```

`project.apply` applies each plugin once, so a plugin can apply the plugins it relies on, as `Share` applies `blender.Toolchain` here. Declare secrets with `project.secret` and read them only through `reveal()`; see [Environment and secrets](environment-and-secrets.md).

## Watch task events

`project.subscribe(listener)` calls `listener` with each task event: `TaskStarted`, `TaskFinished`, `TaskFailed` and `RunFinished`, from `sedrix.tasks`. It returns a function that removes the listener again. The command line uses this to print its progress lines.
