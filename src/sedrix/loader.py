"""Load a project's `build.py`.

Pattern: Adapter (converts a `build.py` module into a `Project`, and its absence or wrong
shape into `ConfigurationError`, so callers never see the module).

`build.py` is compiled from its source bytes on every load, never through a bytecode cache,
so an edit is not hidden by a stale `.pyc` that the file's size and mtime still match.
"""

import importlib.util
import os
import sys
from pathlib import Path

from sedrix.errors import ConfigurationError
from sedrix.project import Project

_MODULE_NAME = "sedrix_project"


def load_project(path: str | os.PathLike[str]) -> Project:
    """Import a project's `build.py` and return its module-level `project`.

    `path` is a project folder (its `build.py` is used) or a `build.py` file. The project
    root is first on `sys.path` while the file runs, so `import build_logic` works, and
    `sys.path` is restored afterwards. The file is compiled from source each time, so no `.pyc`
    is read or written for it. Exceptions raised by `build.py` propagate unchanged.
    """
    given = Path(path)
    build_file = given / "build.py" if given.is_dir() else given
    if not build_file.is_file():
        raise ConfigurationError(f"no build.py in {given}")
    build_file = build_file.resolve()

    spec = importlib.util.spec_from_file_location(_MODULE_NAME, build_file)
    if spec is None or spec.loader is None:
        raise ConfigurationError(f"cannot load {build_file}")
    module = importlib.util.module_from_spec(spec)
    setattr(module, "__cached__", None)

    try:
        source = build_file.read_bytes()
    except OSError as error:
        raise ConfigurationError(f"cannot read {build_file}: {error.strerror or error}") from error
    code = compile(source, str(build_file), "exec", dont_inherit=True)

    saved_path = list(sys.path)
    sys.path.insert(0, str(build_file.parent))
    sys.modules[_MODULE_NAME] = module
    try:
        exec(code, module.__dict__)
    except BaseException:
        sys.modules.pop(_MODULE_NAME, None)
        raise
    finally:
        sys.path[:] = saved_path

    project: object = getattr(module, "project", None)
    if not isinstance(project, Project):
        raise ConfigurationError(f"{build_file} must define a module-level `project = Project(__file__)`")
    return project
