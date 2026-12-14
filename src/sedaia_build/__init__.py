"""Sedaia Build System: a typed, plugin-extensible build tool for Blender extensions."""

from sedaia_build.env import Env, Secret, bool_flag
from sedaia_build.errors import SedaiaBuildError
from sedaia_build.lazy import Lazy, Prop, lazy, resolve
from sedaia_build.project import Plugin, Project
from sedaia_build.tasks import Option
from sedaia_build.version import Version

__all__ = [
    "Env",
    "Lazy",
    "Option",
    "Plugin",
    "Project",
    "Prop",
    "SedaiaBuildError",
    "Secret",
    "Version",
    "bool_flag",
    "lazy",
    "resolve",
]
