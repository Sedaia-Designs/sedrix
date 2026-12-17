"""Delete the selected profile: everything stored for the player named on the rig.

Nothing is backed up and nothing is downloaded again, so this works offline.
Skins already applied to a rig stay packed in the .blend file.
"""

import bpy.types as T

from .base import REPORTED_ERRORS, SkinOperator, build_manager
from .constants import OperatorID


class SkinPurge(SkinOperator, T.Operator):
    """Delete the selected profile with all its saved skins, capes, and files. Nothing is backed up"""

    bl_idname = OperatorID.PURGE
    bl_label = "Purge Profile"
    # Only the database and files change, so there is nothing for undo to restore.
    bl_options = {"REGISTER"}

    blocked_while_syncing = True

    def invoke(self, context, event):
        return context.window_manager.invoke_confirm(
            self, event, title="Purge Profile?",
            message="All of this player's saved skins and files are deleted. This cannot be undone.",
            confirm_text="Purge", icon="WARNING",
        )

    def execute(self, context):
        manager = build_manager()
        player = self.stored_player(context, manager)
        if player is None:
            return {"CANCELLED"}
        try:
            manager.purge(player.uuid, backup=False)
        except REPORTED_ERRORS as error:
            self.report({"ERROR"}, str(error))
            return {"CANCELLED"}
        self.report({"INFO"}, f"Purged {player.name}'s profile")
        return {"FINISHED"}


classes = (SkinPurge,)
