"""Registration layer for the Skin Manager property groups and the properties attached to Blender types."""

import bpy.props as P
import bpy.types as T
from bpy.utils import register_class, unregister_class

from . import state
from .constants import PropertyName
from .state import SkinManagerState
from .state import classes as state_classes

# SkinProfile before SkinManagerState, whose collection holds it.
classes = (*state_classes,)


def register():
    """Register this module's Blender classes, then attach the panel state to the window manager."""
    for cls in classes:
        register_class(cls)
    setattr(T.WindowManager, PropertyName.STATE, P.PointerProperty(type=SkinManagerState))


def unregister():
    """Detach the panel state, unregister this module's Blender classes, and forget cached reads."""
    if hasattr(T.WindowManager, PropertyName.STATE):
        delattr(T.WindowManager, PropertyName.STATE)
    for cls in reversed(classes):
        unregister_class(cls)
    state.reset()
