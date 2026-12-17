"""Schema versioning shared by every table set in the extension's database.

Each feature (skins now, rigs later) owns a set of tables and records its own
schema version as one row of ``schema_versions``, keyed by the feature's
schema name. Features upgrade independently, and an older extension never
writes to tables laid out by a newer one.

Pattern: none. These are stateless functions over a connection that every
table-set Facade calls; wrapping them in a class would add a layer without
adding behaviour.
"""

import sqlite3
from collections.abc import Iterable, Mapping

_VERSIONS_TABLE = """
CREATE TABLE IF NOT EXISTS schema_versions (
    name    TEXT PRIMARY KEY,
    version INTEGER NOT NULL
)
"""


class SchemaVersionError(RuntimeError):
    """Raised when the database was written by a newer schema than this code knows."""


def schema_version(conn: sqlite3.Connection, name: str) -> int | None:
    """Return the recorded version of schema `name`, or `None` if it was never created."""
    try:
        row = conn.execute(
            "SELECT version FROM schema_versions WHERE name = ?", (name,)
        ).fetchone()
    except sqlite3.OperationalError:  # `schema_versions` does not exist yet.
        return None
    return row[0] if row else None


def schema_versions(conn: sqlite3.Connection) -> dict[str, int]:
    """Return every recorded schema version, by schema name, or `{}` if none were created."""
    try:
        rows = conn.execute("SELECT name, version FROM schema_versions ORDER BY name").fetchall()
    except sqlite3.OperationalError:  # `schema_versions` does not exist yet.
        return {}
    return {name: version for name, version in rows}


def apply_schema(conn: sqlite3.Connection, name: str, version: int,
                 statements: Iterable[str],
                 migrations: Mapping[int, Iterable[str]] | None = None) -> None:
    """Create or upgrade schema `name` and record it as `version`.

    `statements` must be idempotent (``CREATE ... IF NOT EXISTS``), because
    they run every time, and they create the newest layout. Each runs on its
    own with ``execute``, since ``executescript`` would commit the caller's
    open transaction.

    `migrations` maps a version to the statements that upgrade it to the next
    one. When the database holds an older version, every step from it up to
    `version` runs, in order, before `statements`, inside the caller's
    transaction, so a failed step leaves the old layout untouched. A fresh
    database runs no migrations, because `statements` already create the
    newest layout.

    Raises `SchemaVersionError` if the database already holds a newer version
    of `name`, or an older one with no migration path.
    """
    conn.execute(_VERSIONS_TABLE)
    found = schema_version(conn, name)
    if found is not None and found > version:
        raise SchemaVersionError(
            f"The '{name}' tables use schema {found}, but this version of the "
            f"extension only supports up to {version}. Update the extension."
        )

    if found is not None and found < version:
        steps = migrations or {}
        missing = [step for step in range(found, version) if step not in steps]
        if missing:
            raise SchemaVersionError(
                f"The '{name}' tables use schema {found}, and there is no "
                f"migration from version {missing[0]} to {missing[0] + 1}."
            )
        for step in range(found, version):
            for statement in steps[step]:
                conn.execute(statement)

    for statement in statements:
        conn.execute(statement)

    if found is None:
        conn.execute(
            "INSERT INTO schema_versions (name, version) VALUES (?, ?)", (name, version)
        )
    elif found < version:
        conn.execute("UPDATE schema_versions SET version = ? WHERE name = ?", (version, name))
