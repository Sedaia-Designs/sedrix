"""Registration layer for the Skin Manager feature.

Storage lives in `core.databases.skins`, which needs no Blender.
"""

from . import lists, menus, operators, panels, properties

# Dependency order: properties hold the panel state that lists draw and
# operators refresh, menus call operators, and panels draw all of them.
modules = (properties, operators, menus, lists, panels)


def register():
    """Register this module's Blender classes."""
    for module in modules:
        module.register()


def unregister():
    """Unregister this module's Blender classes."""
    for module in reversed(modules):
        module.unregister()
