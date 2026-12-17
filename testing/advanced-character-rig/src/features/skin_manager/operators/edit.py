"""Rename or delete one saved skin of the player named on the rig.

Both change only the Skin Manager database and player data folder, not the
.blend file, so neither pushes an undo step: undo could not bring the row or
file back.
"""

import bpy.props as P
import bpy.types as T

from .base import REPORTED_ERRORS, SkinOperator, build_manager
from .constants import OperatorID


class SkinRename(SkinOperator, T.Operator):
    """Rename the selected saved skin. An empty name shows its number and date again"""

    bl_idname = OperatorID.RENAME
    bl_label = "Rename Skin"
    bl_options = {"REGISTER"}

    index: P.IntProperty(name="Index", description="Saved skin to rename", min=0)
    new_name: P.StringProperty(name="Name", options={"SKIP_SAVE"})

    def invoke(self, context, event):
        manager = build_manager()
        player = self.stored_player(context, manager)
        if player is None:
            return {"CANCELLED"}
        current = next((skin for skin in manager.saved_skins(player.name) if skin.index == self.index), None)
        if current is None:
            self.report({"ERROR"}, f"No saved skin #{self.index} for {player.name}")
            return {"CANCELLED"}
        self.new_name = current.name or ""
        return context.window_manager.invoke_props_dialog(self, title="Rename Skin", confirm_text="Rename")

    def draw(self, context):
        self.layout.activate_init = True
        self.layout.prop(self, "new_name")

    def execute(self, context):
        manager = build_manager()
        player = self.stored_player(context, manager)
        if player is None:
            return {"CANCELLED"}
        try:
            skin = manager.rename_skin(player.uuid, self.index, self.new_name)
        except REPORTED_ERRORS as error:
            self.report({"ERROR"}, str(error))
            return {"CANCELLED"}
        self.report({"INFO"}, f"Renamed the skin to {skin.name}" if skin.name else "Cleared the skin's name")
        return {"FINISHED"}


class SkinDelete(SkinOperator, T.Operator):
    """Delete the selected saved skin, and its file if no other saved skin uses it"""

    bl_idname = OperatorID.DELETE
    bl_label = "Delete Skin"
    bl_options = {"REGISTER"}

    blocked_while_syncing = True

    index: P.IntProperty(name="Index", description="Saved skin to delete", min=0)

    def invoke(self, context, event):
        return context.window_manager.invoke_confirm(
            self, event, title="Delete Skin?",
            message="Its file is deleted too. A skin already applied to a rig stays packed in the .blend file.",
            confirm_text="Delete", icon="WARNING",
        )

    def execute(self, context):
        manager = build_manager()
        player = self.stored_player(context, manager)
        if player is None:
            return {"CANCELLED"}
        try:
            manager.delete_skin(player.uuid, self.index)
        except REPORTED_ERRORS as error:
            self.report({"ERROR"}, str(error))
            return {"CANCELLED"}
        self.report({"INFO"}, f"Deleted saved skin #{self.index} of {player.name}")
        return {"FINISHED"}


classes = (SkinRename, SkinDelete)
