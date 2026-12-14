"""Project-specific build logic for the sample extension."""

from dataclasses import dataclass

from sedaia_build import Prop, SedaiaBuildError


@dataclass
class Greeting:
    """Who the sample build greets."""

    name: Prop[str] = "world"


class SampleError(SedaiaBuildError):
    """Raised by the sample's failing task."""
