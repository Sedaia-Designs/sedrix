"""State behind the Skin Manager panel: the profile list and the saved-skin picker.

The state lives on the `WindowManager`, so it is never saved in a .blend file.
It mirrors the database and the active rig:

- `profiles` lists the stored players. The panel draws it as a `UIList` and
  keeps it current by calling `schedule_refresh_if_stale` while it draws;
  the refresh itself runs on a timer, because Blender forbids writing
  properties during `draw()`.
- `active_profile` has no stored value. Reading it finds the rig's username in
  `profiles`, and setting it writes that profile's name to the rig, so the
  list always shows the player on the active rig, and the existing operators,
  which read the username from the rig, work unchanged.
- `skin` picks one of the selected player's saved skins for *Apply Skin*.

This module also holds the cached database reads that the panel, the list
and the refresh operator share. It reads the tables through
`core.databases.skins.SkinDatabase` directly instead of through
`operators.base.build_manager`: the operators package imports this module, so
importing it back would be circular.
"""

import os
import sqlite3
from dataclasses import dataclass
from pathlib import Path

import bpy
import bpy.props as P
import bpy.types as T

from ....constants import StorageDir
from ....core.databases.schema import SchemaVersionError
from ....core.databases.skins import Player, SkinDatabase
from ....core.skin_targets import registry as skin_targets
from ....preferences.access import database, database_path, storage_dir
from .constants import PropertyName

# Errors a database read can raise that the panel shows instead of a traceback.
READ_ERRORS = (sqlite3.Error, SchemaVersionError, OSError)


@dataclass(frozen=True, slots=True)
class SavedSkin:
    """One stored skin, as the panel shows it."""

    index: int
    name: str | None
    model: str
    date: str
    path: str
    exists: bool

    @property
    def label(self) -> str:
        """The picker's text: the skin's name, or its number and date if it has none."""
        return f"{self.name or f'#{self.index}  {self.date}'}  ({self.model.title()})"

    @property
    def description(self) -> str:
        return f"#{self.index}, saved {self.date}" + ("" if self.exists else ". The file is missing")


# region Database reads


def _database_stamp() -> int:
    """Return the database file's modification time, which changes on every commit."""
    try:
        return os.stat(database_path()).st_mtime_ns
    except OSError:
        return 0


def _tables(conn: sqlite3.Connection) -> SkinDatabase:
    db = SkinDatabase(conn)
    db.create_schema()
    return db


def read_profiles() -> list[Player]:
    """Return every stored player that has at least one skin, sorted by name."""
    with database().session() as conn:
        db = _tables(conn)
        return [player for player in db.players() if db.latest_skin(player.uuid) is not None]


# Last saved-skin read, reused until the username or the database file
# changes, so the panel does not query SQLite on every redraw.
_skins_cache: dict = {"key": None, "rows": [], "error": "", "items": []}


def saved_skins(username: str) -> tuple[list[SavedSkin], str]:
    """Return the saved skins of the player named `username`, newest first, and an error message."""
    key = (username.strip().lower(), _database_stamp())
    if _skins_cache["key"] != key:
        rows, error = [], ""
        try:
            player_dir = Path(storage_dir(StorageDir.PLAYER_DATA))
            with database().session() as conn:
                db = _tables(conn)
                player = db.find_player(username.strip())
                skins = reversed(db.skins(player.uuid)) if player is not None else ()
                for skin in skins:
                    # Legacy imports store absolute paths, which `/` keeps as they are.
                    path = player_dir / skin.path
                    rows.append(SavedSkin(skin.index, skin.name, skin.model.value, skin.added_at[:10],
                                          str(path), path.is_file()))
        except READ_ERRORS as caught:
            error = str(caught)
        # Blender keeps pointers to enum item strings, so the items must live
        # as long as the rows they describe.
        items = [
            (str(row.index), row.label, row.description, "TEXTURE_DATA" if row.exists else "ERROR", row.index)
            for row in rows
        ]
        _skins_cache.update(key=key, rows=rows, error=error, items=items)
    return _skins_cache["rows"], _skins_cache["error"]


# endregion
# region Active rig


def rig_settings(context) -> tuple[T.PoseBone, str] | None:
    """Return the active rig's username bone and property key, or `None`."""
    rig = context.active_object
    target = skin_targets.for_rig(rig)
    if target is None:
        return None
    bone = rig.pose.bones.get(target.username.bone)
    return (bone, target.username.key) if bone is not None else None


def rig_username(context) -> str:
    """Return the username stored on the active rig, or an empty string."""
    found = rig_settings(context)
    return str(found[0].get(found[1], "")).strip() if found is not None else ""


# endregion
# region Property callbacks


def _get_active_profile(self) -> int:
    name = rig_username(bpy.context).lower()
    if name:
        for index, profile in enumerate(self.profiles):
            if profile.name.lower() == name:
                return index
    return -1


def _set_active_profile(self, value: int) -> None:
    found = rig_settings(bpy.context)
    if found is None or not 0 <= value < len(self.profiles):
        return
    bone, key = found
    bone[key] = self.profiles[value].name
    self.skin_index = -1  # Show the new player's newest skin.


def _skin_items(self, context):
    saved_skins(rig_username(context))
    return _skins_cache["items"]


def _get_skin(self) -> int:
    rows, _ = saved_skins(rig_username(bpy.context))
    if any(row.index == self.skin_index for row in rows):
        return self.skin_index
    return rows[0].index if rows else 0


def _set_skin(self, value: int) -> None:
    self.skin_index = value


# endregion
# region Property groups


class SkinProfile(T.PropertyGroup):
    """One stored player in the profile list. `name` is the built-in name property."""

    uuid: P.StringProperty(name="UUID")


class SkinManagerState(T.PropertyGroup):
    """The Skin Manager panel's state. See the module docstring."""

    profiles: P.CollectionProperty(type=SkinProfile)
    active_profile: P.IntProperty(
        name="Profile",
        description="Player on the active rig. Selecting a profile sets the rig's username",
        get=_get_active_profile,
        set=_set_active_profile,
    )
    skin_index: P.IntProperty(
        name="Skin Index",
        description="Saved skin chosen in the picker. -1 picks the newest",
        default=-1,
        options={"HIDDEN", "SKIP_SAVE"},
    )
    skin: P.EnumProperty(
        name="Saved Skin",
        description="Saved skin of the selected player to apply",
        items=_skin_items,
        get=_get_skin,
        set=_set_skin,
    )


# endregion
# region Profile list refresh

# Database stamp the profile list was last read at, and the last read error.
_profiles: dict = {"stamp": None, "error": ""}


def refresh_profiles(state: SkinManagerState) -> int:
    """Reload `state.profiles` from the database and return how many there are.

    Raises one of `READ_ERRORS` if the database cannot be read.
    """
    stamp = _database_stamp()
    players = read_profiles()
    state.profiles.clear()
    for player in players:
        item = state.profiles.add()
        item.name = player.name
        item.uuid = player.uuid
    _profiles.update(stamp=stamp, error="")
    return len(players)


def profiles_error() -> str:
    """Return why the last automatic refresh failed, or an empty string."""
    return _profiles["error"]


def _refresh_from_timer() -> None:
    state = getattr(bpy.context.window_manager, PropertyName.STATE, None)
    if state is None:
        return None
    try:
        refresh_profiles(state)
    except READ_ERRORS as error:
        # Remember the stamp anyway, so a broken database is not re-read on every redraw.
        _profiles.update(stamp=_database_stamp(), error=str(error))
    for window in bpy.context.window_manager.windows:
        for area in window.screen.areas:
            area.tag_redraw()
    return None  # Run once.


def schedule_refresh_if_stale() -> None:
    """Refresh the profile list soon if the database changed since it was read. Safe to call in `draw()`."""
    if _profiles["stamp"] != _database_stamp() and not bpy.app.timers.is_registered(_refresh_from_timer):
        bpy.app.timers.register(_refresh_from_timer, first_interval=0.0)


def reset() -> None:
    """Cancel a pending refresh and forget every cached read, such as on unregister."""
    if bpy.app.timers.is_registered(_refresh_from_timer):
        bpy.app.timers.unregister(_refresh_from_timer)
    _profiles.update(stamp=None, error="")
    _skins_cache.update(key=None, rows=[], error="", items=[])


# endregion

classes = (SkinProfile, SkinManagerState)
