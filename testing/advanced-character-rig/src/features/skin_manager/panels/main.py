"""The Skin Manager sidebar panel.

Laid out after the SR GUI 4.0.0 Alpha 3 "Skins" panel: a list of saved
profiles with add, refresh, purge, and check-for-new-skin buttons beside it,
then a box for the selected profile with a saved-skin picker, rename and
delete buttons, *Apply Skin*, preview and import buttons, and the rig's sync
options. While a background download
runs, a progress bar appears under the list.

Selecting a profile writes its name to the rig's username, so every button
runs the same operators as before. See `properties.state`.
"""

import bpy

from ....constants import StorageDir
from ....core.skin_manager import sync_progress
from ....core.skin_targets import registry as skin_targets
from ....operators.constants import OperatorID as SharedOperatorID
from ....preferences.access import storage_dir
from ..lists.constants import ListID
from ..operators.constants import OperatorID
from ..properties import state as skin_state
from ..properties.constants import PropertyName
from .constants import PanelID, SkinPanel

# Rows the profile list shows when it is short, and once it holds more than that.
LIST_ROWS = 3
LIST_ROWS_LONG = 5


class PT_SkinManager(SkinPanel):
    bl_idname = PanelID.MAIN
    bl_label = "Skin Manager"
    bl_order = 0

    def draw_header(self, context):
        self.layout.label(text="", icon="TEXTURE_DATA")

    def draw(self, context):
        layout = self.layout
        rig = context.active_object
        target = skin_targets.for_rig(rig)
        if target is None:
            return
        bones = rig.pose.bones
        if bones.get(target.username.bone) is None:
            layout.label(text=f"Missing bone '{target.username.bone}'", icon="ERROR")
            return

        state = getattr(context.window_manager, PropertyName.STATE)
        skin_state.schedule_refresh_if_stale()
        username = skin_state.rig_username(context)
        rows, error = skin_state.saved_skins(username) if username else ([], "")

        # Profile list
        layout.label(text="Select Profile:")
        row = layout.row()
        rows_shown = LIST_ROWS_LONG if len(state.profiles) > LIST_ROWS else LIST_ROWS
        row.template_list(ListID.PROFILES, "", state, "profiles", state, "active_profile", rows=rows_shown)

        side = row.column(align=True)
        side.operator(OperatorID.PROFILE_ADD, icon="ADD", text="")
        side.operator(OperatorID.PROFILES_REFRESH, icon="FILE_REFRESH", text="")
        if rows:
            side.separator()
            side.operator(OperatorID.PURGE, icon="TRASH", text="")
            if bpy.app.online_access:
                side.operator(OperatorID.ADD, icon="IMPORT", text="")

        if list_error := skin_state.profiles_error():
            layout.label(text="Could not read saved players", icon="ERROR")
            layout.label(text=list_error)

        if sync_progress.running:
            col = layout.column(align=True)
            col.progress(factor=sync_progress.fraction, type="BAR", text=sync_progress.text)
            col.label(text="Press Esc to cancel", icon="INFO")

        # Selected profile
        box = layout.box()
        if not username:
            box.label(text="Add or select a profile", icon="INFO")
        elif error:
            box.label(text="Could not read saved skins", icon="ERROR")
            box.label(text=error)
        elif not rows:
            box.label(text=f"{username} is not saved yet", icon="USER")
            row = box.row(align=True)
            row.operator(OperatorID.ROUTER, text="Get Skin", icon="URL")
            row.operator(OperatorID.IMPORT_FILE, text="Import File", icon="FILEBROWSER")
        else:
            self.draw_profile(box, state, username, rows)

        self.draw_options(box, bones, target)

        layout.operator(SharedOperatorID.FILE_OPEN, text="Open Player Data", icon="FILEBROWSER").path = (
            storage_dir(StorageDir.PLAYER_DATA)
        )

    @staticmethod
    def draw_profile(box, state, username: str, rows: list) -> None:
        """Draw the saved-skin picker and the buttons that act on the chosen skin."""
        box.label(text=f"Selected Profile: {username}", icon="USER")
        chosen = int(state.skin)
        selected = next((saved for saved in rows if saved.index == chosen), rows[0])

        col = box.column(align=True)
        row = col.row(align=True)
        row.prop(state, "skin", text="")
        row.operator(OperatorID.RENAME, text="", icon="GREASEPENCIL").index = selected.index
        row.operator(OperatorID.DELETE, text="", icon="TRASH").index = selected.index
        apply = col.row(align=True)
        apply.enabled = selected.exists
        apply.operator(OperatorID.LOAD, text="Apply Skin", icon="CHECKMARK").index = selected.index

        row = col.row(align=True)
        preview = row.row(align=True)
        preview.enabled = selected.exists
        preview.operator(SharedOperatorID.FILE_OPEN, text="Preview Skin", icon="IMAGE_DATA").path = selected.path
        row.operator(OperatorID.IMPORT_FILE, text="Import File", icon="FILEBROWSER")

        if not selected.exists:
            box.label(text="This skin's file is missing", icon="ERROR")
            box.label(text="Check for New Skin restores the current skin")

    @staticmethod
    def draw_options(box, bones, target) -> None:
        """Draw the rig's sync options, if its skin target has any."""
        options = []
        if target.arm_type is not None:
            options.append((target.arm_type.toggle, "Sync Arm Type"))
        if target.sync_name is not None:
            options.append((target.sync_name, "Set Rig Name to Username"))
        if not options:
            return
        col = box.column(align=True)
        for prop, text in options:
            bone = bones.get(prop.bone)
            if bone is None:
                col.label(text=f"Missing bone '{prop.bone}'", icon="ERROR")
            else:
                col.prop(bone, f'["{prop.key}"]', text=text)


classes = (PT_SkinManager,)
