# region Imports
from importlib import reload

# endregion


# region Core UI
if "preferences" in locals():
    reload(preferences)
else:
    from . import preferences
# endregion


# region Utilities
if "operators" in locals():
    reload(operators)
else:
    from . import operators

if "panels" in locals():
    reload(panels)
else:
    from . import panels
# endregion


# region Features
if "features" in locals():
    reload(features)
else:
    from . import features
# endregion


# region Auto-Import Rig UIs

# TODO: Can be used later to facilitate Rig Plugins, allowing other rigs to make use of SACR's utilities.
# def get_all_submodules(directory):
#     return list(iter_submodules(directory, __package__))
#
#
# def iter_submodules(path, package_name):
#     for name in sorted(iter_submodule_names(path)):
#         yield import_module(f".{name}", package_name)
#
#
# def iter_submodule_names(path, root="rig_ui."):
#     for _, module_name, is_package in pkgutil.iter_modules([str(path)]):
#         if is_package:
#             sub_path = f"{root}/{module_name}."
#             sub_root = f"{root}.{module_name}."
#             yield from iter_submodule_names(sub_path, sub_root)
#         else:
#             yield root + module_name


# endregion
# region Registering
modules = (
    # Core UI
    preferences,

    # Utilities
    operators,
    panels,

    # Features
    features,
)
# rig_modules = get_all_submodules(f"{Path(__file__).parent}/rig_ui/")


def register():
    for mod in modules:
        if hasattr(mod, "register"):
            mod.register()

    # for rMod in rig_modules:
    #     if hasattr(rMod, "register"):
    #         rMod.register()


def unregister():
    for mod in reversed(modules):
        if hasattr(mod, "unregister"):
            mod.unregister()

    # for rMod in reversed(rig_modules):
    #     if hasattr(rMod, "unregister"):
    #         rMod.unregister()


if __name__ == "__main__":
    register()
