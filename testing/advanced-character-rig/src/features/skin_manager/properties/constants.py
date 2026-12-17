"""Names of the properties the Skin Manager attaches to Blender types."""

from enum import StrEnum

from ....core.ids import ID_PREFIX
from ..constants import NAMESPACE


class PropertyName(StrEnum):
    """Attribute names of attached properties, e.g. `STATE` -> `WindowManager.sedaia_rigs_skins`.

    Values are explicit so renaming a member never changes the attribute scripts read.
    """

    # `WindowManager` pointer to the panel's state: the profile list and the skin picker.
    STATE = f"{ID_PREFIX}_{NAMESPACE.lower()}"
