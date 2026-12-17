"""Blender IDs for the Skin Manager UI lists."""

from enum import StrEnum

from ....core.ids import ID
from ..constants import NAMESPACE


class ListID(StrEnum):
    """UI list idnames, e.g. `PROFILES` -> `SEDAIA_RIGS_SKINS_UL_profiles`.

    Values are explicit so renaming a member never changes the public idname.
    """

    PROFILES = ID("profiles").list_for(NAMESPACE)  # Stored players, in the main panel.
