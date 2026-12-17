"""Operators behind the profile list: add a player, and reload the list.

Both are UI glue. Adding a profile either writes the username to the rig and
hands off to the router (*Change Skin*), which decides whether to load, ask,
or download, or opens *Import Skin File* for that name. Refreshing only reads
the database.
"""

import bpy
import bpy.props as P
import bpy.types as T

from ..properties.constants import PropertyName
from ..properties.state import READ_ERRORS, refresh_profiles
from .base import SkinOperator, call_operator
from .constants import OperatorID


class SkinProfileAdd(SkinOperator, T.Operator):
    """Enter a Minecraft Java Edition username, then download their skin or import one from a file"""

    bl_idname = OperatorID.PROFILE_ADD
    bl_label = "Add Profile"
    bl_options = {"REGISTER", "UNDO"}

    blocked_while_syncing = True

    # Not `username`: that would hide `SkinOperator.username()`.
    player_name: P.StringProperty(
        name="Username",
        description="Minecraft Java Edition username",
        options={"SKIP_SAVE"},
    )
    source: P.EnumProperty(
        name="Source",
        items=(
            ("DOWNLOAD", "Download", "Download the player's current skin from Mojang", "URL", 0),
            ("IMPORT", "Import File", "Import a skin from a PNG file on this computer", "FILEBROWSER", 1),
        ),
        options={"SKIP_SAVE"},
    )

    def invoke(self, context, event):
        # Start from the rig's player, so adding a skin to them is one click.
        found = self.rig_target(context)
        if found is not None:
            rig, target = found
            settings = rig.pose.bones.get(target.username.bone)
            if settings is not None:
                self.player_name = str(settings.get(target.username.key, "")).strip()
        if not bpy.app.online_access:
            self.source = "IMPORT"
        return context.window_manager.invoke_props_dialog(self, title="Add Skin / Profile", confirm_text="Continue")

    def draw(self, context):
        layout = self.layout
        layout.activate_init = True  # Type straight away; Enter confirms.
        layout.prop(self, "player_name")
        row = layout.row()
        row.enabled = bpy.app.online_access
        row.prop(self, "source", expand=True)
        if not bpy.app.online_access:
            layout.label(text="Online Access is off: import a file", icon="INFO")

    def execute(self, context):
        username = self.player_name.strip()
        if not username:
            self.report({"ERROR"}, "Enter a Minecraft Java Edition username first")
            return {"CANCELLED"}
        if self.source == "IMPORT" or not bpy.app.online_access:
            if not call_operator(self, OperatorID.IMPORT_FILE, "INVOKE_DEFAULT", player_name=username):
                return {"CANCELLED"}
            return {"FINISHED"}
        found = self.rig_target(context)
        if found is None:
            return {"CANCELLED"}
        rig, target = found
        settings = self.bone(rig, target, target.username.bone)
        if settings is None:
            return {"CANCELLED"}
        settings[target.username.key] = username
        if not call_operator(self, OperatorID.ROUTER, "INVOKE_DEFAULT"):
            return {"CANCELLED"}
        return {"FINISHED"}


class SkinProfilesRefresh(T.Operator):
    """Reload the list of saved players from the Skin Manager database"""

    bl_idname = OperatorID.PROFILES_REFRESH
    bl_label = "Refresh Profiles"
    bl_options = {"REGISTER"}

    def execute(self, context):
        state = getattr(context.window_manager, PropertyName.STATE)
        try:
            count = refresh_profiles(state)
        except READ_ERRORS as error:
            self.report({"ERROR"}, f"Could not read saved players: {error}")
            return {"CANCELLED"}
        self.report({"INFO"}, f"Found {count} saved players")
        return {"FINISHED"}


classes = (SkinProfileAdd, SkinProfilesRefresh)
