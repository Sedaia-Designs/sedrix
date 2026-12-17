"""Store a skin texture from a local PNG file, then optionally apply it to the rig."""

from pathlib import Path

import bpy.props as P
import bpy.types as T

from ....core.databases.skins import SkinModel
from .base import REPORTED_ERRORS, SkinOperator, build_manager, call_operator
from .constants import OperatorID

MODEL_ITEMS = (
    (SkinModel.CLASSIC.value, "Classic", "Wide arms, like Steve"),
    (SkinModel.SLIM.value, "Slim", "Narrow arms, like Alex"),
)


class SkinImportFile(SkinOperator, T.Operator):
    """Import a skin texture from a PNG file on this computer. Works offline"""

    bl_idname = OperatorID.IMPORT_FILE
    bl_label = "Import Skin File"
    bl_options = {"REGISTER", "UNDO"}

    blocked_while_syncing = True

    filepath: P.StringProperty(name="File", subtype="FILE_PATH", options={"SKIP_SAVE"})
    filter_glob: P.StringProperty(default="*.png", options={"HIDDEN"})
    player_name: P.StringProperty(
        name="Username",
        description="Player to add the skin to. A name that is not saved yet gets an offline profile",
        options={"SKIP_SAVE"},
    )
    model: P.EnumProperty(name="Arm Model", description="Arm width the skin is drawn for", items=MODEL_ITEMS)
    label: P.StringProperty(
        name="Name",
        description="Display name of the skin. Leave empty to use the file name",
        options={"SKIP_SAVE"},
    )
    apply: P.BoolProperty(name="Apply to Rig", description="Apply the skin to the active rig after importing",
                          default=True)

    def invoke(self, context, event):
        if not self.player_name:
            found = self.rig_target(context)
            if found is not None:
                rig, target = found
                settings = rig.pose.bones.get(target.username.bone)
                if settings is not None:
                    self.player_name = str(settings.get(target.username.key, "")).strip()
        context.window_manager.fileselect_add(self)
        return {"RUNNING_MODAL"}

    def draw(self, context):
        layout = self.layout
        layout.use_property_split = True
        layout.use_property_decorate = False
        layout.prop(self, "player_name")
        layout.prop(self, "label")
        layout.prop(self, "model", expand=True)
        layout.prop(self, "apply")

    def execute(self, context):
        found = self.rig_target(context)
        if found is None:
            return {"CANCELLED"}
        rig, target = found
        name = self.player_name.strip()
        if not name:
            self.report({"ERROR"}, "Enter a Minecraft username first")
            return {"CANCELLED"}
        if not self.filepath or not Path(self.filepath).is_file():
            self.report({"ERROR"}, "Choose a PNG skin file to import")
            return {"CANCELLED"}
        # Before changing anything, so a broken rig is not left half-updated.
        settings = self.bone(rig, target, target.username.bone) if self.apply else None
        if self.apply and settings is None:
            return {"CANCELLED"}

        try:
            result = build_manager().import_file(name, Path(self.filepath), SkinModel(self.model), self.label or None)
        except REPORTED_ERRORS as error:
            self.report({"ERROR"}, str(error))
            return {"CANCELLED"}

        if result.already_stored:
            self.report({"INFO"}, f"{result.player.name} already has this skin saved")
        elif result.created_profile:
            self.report({"INFO"}, f"Created an offline profile for {result.player.name}. "
                                  "It merges into the real player when they are downloaded")
        else:
            self.report({"INFO"}, f"Added the skin to {result.player.name}")

        if settings is not None:
            settings[target.username.key] = result.player.name
            if not call_operator(self, OperatorID.LOAD, index=result.skin.index):
                return {"CANCELLED"}
        return {"FINISHED"}


classes = (SkinImportFile,)
