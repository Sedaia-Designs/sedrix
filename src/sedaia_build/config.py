"""A base for configuration dataclasses that validate each value as it is set.

Pattern: Builder. A configuration object starts from working defaults, a `build.py` sets
fields step by step, and each setter checks its value at once, so the error points at the
`build.py` line that set it. Lists can still be edited in place, so `validate_all` runs every
check again before the configuration is used.
"""

import dataclasses
from collections.abc import Callable
from dataclasses import dataclass
from functools import cache
from typing import Any, ClassVar, cast, override

from sedaia_build.errors import ConfigurationError

type Check = Callable[[object], None]
"""Inspects one value and raises `ValueError` with the reason when it is not acceptable."""

_SPEC_KEY = "sedaia_build.setting"


@dataclass(frozen=True)
class _Spec:
    check: Check
    required: bool
    nullable: bool


def setting(
    check: Check,
    *,
    required: bool = False,
    nullable: bool = False,
    default: object = dataclasses.MISSING,
    default_factory: Callable[[], object] | Any = dataclasses.MISSING,
) -> Any:
    """A dataclass field whose value `check` validates whenever it is set.

    A `required` field starts as `None` and must be set before the configuration is used.
    A `nullable` field accepts `None` as "unset". `None` never reaches `check`.
    """
    spec = _Spec(check, required, nullable or required)
    kwargs: dict[str, Any] = {"metadata": {_SPEC_KEY: spec}}
    if required or (nullable and default is dataclasses.MISSING):
        kwargs["default"] = None
    elif default_factory is not dataclasses.MISSING:
        kwargs["default_factory"] = default_factory
    else:
        kwargs["default"] = default
    return dataclasses.field(**kwargs)


@cache
def _specs(kind: type) -> dict[str, _Spec]:
    if not dataclasses.is_dataclass(kind):
        return {}
    found: dict[str, _Spec] = {}
    for field in dataclasses.fields(kind):
        spec = field.metadata.get(_SPEC_KEY)
        if isinstance(spec, _Spec):
            found[field.name] = spec
    return found


def non_empty_text(value: object) -> None:
    """A `str` with something other than whitespace in it."""
    if not isinstance(value, str):
        raise ValueError("must be a string")
    if not value.strip():
        raise ValueError("must not be empty")


def text_list(value: object) -> None:
    """A `list` of `str`."""
    if not isinstance(value, list):
        raise ValueError("must be a list")
    for item in cast(list[object], value):
        if not isinstance(item, str):
            raise ValueError(f"must hold only strings, found {item!r}")


class Validated:
    """Base for configuration dataclasses declared with `setting(...)` fields.

    Pattern: Builder (see the module docstring).
    """

    label: ClassVar[str] = ""
    """The name used in error messages; defaults to the class name."""

    @override
    def __setattr__(self, name: str, value: object) -> None:
        spec = _specs(type(self)).get(name)
        if spec is not None:
            self._check_field(name, spec, value)
        super().__setattr__(name, value)

    def validate_all(self) -> None:
        """Check every field's current value again, catching in-place edits of lists."""
        for name, spec in _specs(type(self)).items():
            self._check_field(name, spec, getattr(self, name))

    def missing_required(self) -> list[str]:
        """The required fields still `None`, in declaration order."""
        return [
            name
            for name, spec in _specs(type(self)).items()
            if spec.required and getattr(self, name) is None
        ]

    def _check_field(self, name: str, spec: _Spec, value: object) -> None:
        if value is None:
            if not spec.nullable:
                raise ConfigurationError(f"{self._name()}.{name}: must not be None")
            return
        try:
            spec.check(value)
        except ValueError as error:
            raise ConfigurationError(f"{self._name()}.{name}: {error} (got {value!r})") from None

    def _name(self) -> str:
        return self.label or type(self).__qualname__
