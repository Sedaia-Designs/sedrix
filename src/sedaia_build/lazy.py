"""Values computed on first use.

Pattern: none (small value type).
"""

from collections.abc import Callable
from typing import final, override

_UNSET = object()


@final
class Lazy[T]:
    """A zero-argument callable whose result is computed once, on `get()`.

    Pattern: none (small value type). A failing callable is not cached, so the
    next `get()` calls it again.
    """

    __slots__ = ("_fn", "_value")

    def __init__(self, fn: Callable[[], T]) -> None:
        self._fn = fn
        self._value: object = _UNSET

    def get(self) -> T:
        """Return the value, calling the wrapped callable on the first call only."""
        if self._value is _UNSET:
            self._value = self._fn()
        return self._value  # pyright: ignore[reportReturnType]

    @override
    def __repr__(self) -> str:
        state = "pending" if self._value is _UNSET else "resolved"
        return f"<Lazy {state}>"


def lazy[T](fn: Callable[[], T]) -> Lazy[T]:
    """Wrap `fn` so it runs once, when a task first resolves it."""
    return Lazy(fn)


type Prop[T] = T | Lazy[T]


def resolve[T](value: Prop[T]) -> T:
    """Return `value`, calling `get()` if it is a `Lazy`."""
    if isinstance(value, Lazy):
        return value.get()  # pyright: ignore[reportUnknownVariableType]
    return value
