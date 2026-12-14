"""Project-specific build logic for the sample extension."""

from dataclasses import dataclass

from sedrix import Prop, SedrixError


@dataclass
class Greeting:
    """Who the sample build greets."""

    name: Prop[str] = "world"


class SampleError(SedrixError):
    """Raised by the sample's failing task."""
