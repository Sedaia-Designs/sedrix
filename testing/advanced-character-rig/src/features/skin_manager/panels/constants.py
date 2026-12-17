"""Blender IDs for the Skin Manager panels, and the placement they share."""

from enum import StrEnum

import bpy.types as T

from ....constants import Sidebar
from ....core.ids import ID
from ....core.skin_targets import registry as skin_targets
from ..constants import NAMESPACE


class PanelID(StrEnum):
    """Panel idnames, e.g. `MAIN` -> `SEDAIA_RIGS_SKINS_PT_skin_manager`.

    Values are explicit so renaming a member never changes the public idname.
    """

    MAIN = ID("skin_manager").panel_for(NAMESPACE)


# Sidebar tab the Skin Manager panels appear in. It names no rig, because the
# Skin Manager works on every rig that registers a skin target.
CATEGORY = "Skins"


class SkinPanel(T.Panel):
    """Placement and `poll` shared by the Skin Manager panels."""

    bl_space_type = Sidebar.SPACE
    bl_region_type = Sidebar.REGION
    bl_category = CATEGORY

    @classmethod
    def poll(cls, context):
        """Same check as the operators: a rig whose feature registered a skin target."""
        return skin_targets.for_rig(context.active_object) is not None
