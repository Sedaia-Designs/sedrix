"""The list of stored players in the Skin Manager panel."""

import bpy.types as T

from .constants import ListID


class UL_SkinProfiles(T.UIList):
    """Draws `SkinManagerState.profiles`. Selecting a row sets the active rig's username."""

    bl_idname = ListID.PROFILES

    def draw_item(self, context, layout, data, item, icon, active_data, active_propname, index):
        layout.label(text=item.name, icon="TEXTURE_DATA")


classes = (UL_SkinProfiles,)
