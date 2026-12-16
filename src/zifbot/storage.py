"""SQLite storage for per-server ticket settings and tickets. All access goes through the bot's event loop."""

import time
from dataclasses import dataclass
from pathlib import Path

import aiosqlite

from zifbot import paths

DATABASE_FILE_NAME = "zifbot.db"
SCHEMA_VERSION = 2

SCHEMA = """
CREATE TABLE IF NOT EXISTS guild_settings (
    guild_id INTEGER PRIMARY KEY,
    staff_role_id INTEGER,
    category_id INTEGER,
    log_channel_id INTEGER,
    inactivity_days INTEGER NOT NULL DEFAULT 0,
    next_ticket_number INTEGER NOT NULL DEFAULT 1
);
CREATE TABLE IF NOT EXISTS tickets (
    ticket_id INTEGER PRIMARY KEY AUTOINCREMENT,
    guild_id INTEGER NOT NULL,
    number INTEGER NOT NULL,
    channel_id INTEGER NOT NULL UNIQUE,
    owner_id INTEGER NOT NULL,
    reason TEXT NOT NULL DEFAULT '',
    claimed_by INTEGER,
    status TEXT NOT NULL DEFAULT 'open',
    created_at REAL NOT NULL,
    warned_at REAL,
    warning_message_id INTEGER,
    closed_at REAL,
    closed_by INTEGER,
    close_reason TEXT
);
CREATE INDEX IF NOT EXISTS tickets_open_by_owner ON tickets (guild_id, owner_id) WHERE status = 'open';
"""


# Columns added after a table first shipped. CREATE TABLE IF NOT EXISTS skips a table that exists, so a file made
# by an older version gets them here. Checked by name, so a file at any version (or a fresh one) ends up the same.
ADDED_COLUMNS = (("tickets", "warning_message_id", "INTEGER"),)


async def migrate_schema(connection: aiosqlite.Connection) -> None:
    for table, column, column_type in ADDED_COLUMNS:
        async with connection.execute(f"PRAGMA table_info({table})") as cursor:
            existing = {row[1] for row in await cursor.fetchall()}
        if column not in existing:
            await connection.execute(f"ALTER TABLE {table} ADD COLUMN {column} {column_type}")
    await connection.execute(f"PRAGMA user_version = {SCHEMA_VERSION}")


@dataclass(frozen=True)
class GuildSettings:
    guild_id: int
    staff_role_id: int | None = None
    category_id: int | None = None
    log_channel_id: int | None = None
    inactivity_days: int = 0  # 0 = never close for inactivity


@dataclass(frozen=True)
class Ticket:
    ticket_id: int
    guild_id: int
    number: int
    channel_id: int
    owner_id: int
    reason: str
    claimed_by: int | None
    status: str
    created_at: float
    warned_at: float | None
    warning_message_id: int | None = None


def database_path() -> Path:
    return paths.data_dir() / DATABASE_FILE_NAME


class Storage:
    def __init__(self, connection: aiosqlite.Connection):
        self.connection = connection

    @classmethod
    async def open(cls, path: Path | None = None) -> "Storage":
        connection = await aiosqlite.connect(path or database_path())
        connection.row_factory = aiosqlite.Row
        await connection.executescript(SCHEMA)  # creates what is missing, never changes an existing table
        await migrate_schema(connection)
        await connection.commit()
        return cls(connection)

    async def close(self) -> None:
        await self.connection.close()

    # ── Server settings ────────────────────────────────────────────────
    async def guild_settings(self, guild_id: int) -> GuildSettings:
        async with self.connection.execute(
            "SELECT staff_role_id, category_id, log_channel_id, inactivity_days FROM guild_settings WHERE guild_id = ?",
            (guild_id,),
        ) as cursor:
            row = await cursor.fetchone()
        if row is None:
            return GuildSettings(guild_id)
        return GuildSettings(guild_id, row[0], row[1], row[2], row[3])

    async def save_guild_settings(self, settings: GuildSettings) -> None:
        await self.connection.execute(
            """
            INSERT INTO guild_settings (guild_id, staff_role_id, category_id, log_channel_id, inactivity_days)
            VALUES (?, ?, ?, ?, ?)
            ON CONFLICT (guild_id) DO UPDATE SET
                staff_role_id = excluded.staff_role_id,
                category_id = excluded.category_id,
                log_channel_id = excluded.log_channel_id,
                inactivity_days = excluded.inactivity_days
            """,
            (
                settings.guild_id,
                settings.staff_role_id,
                settings.category_id,
                settings.log_channel_id,
                settings.inactivity_days,
            ),
        )
        await self.connection.commit()

    async def take_ticket_number(self, guild_id: int) -> int:
        """Reserve the server's next ticket number, atomically."""
        await self.connection.execute("INSERT OR IGNORE INTO guild_settings (guild_id) VALUES (?)", (guild_id,))
        async with self.connection.execute(
            "UPDATE guild_settings SET next_ticket_number = next_ticket_number + 1 WHERE guild_id = ? "
            "RETURNING next_ticket_number - 1",
            (guild_id,),
        ) as cursor:
            row = await cursor.fetchone()
        await self.connection.commit()
        if row is None:  # cannot happen: the row was inserted just above
            raise RuntimeError(f"Compteur de tickets introuvable pour le serveur {guild_id}.")
        return int(row[0])

    # ── Tickets ────────────────────────────────────────────────────────
    async def add_ticket(self, guild_id: int, number: int, channel_id: int, owner_id: int, reason: str) -> None:
        await self.connection.execute(
            "INSERT INTO tickets (guild_id, number, channel_id, owner_id, reason, created_at) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            (guild_id, number, channel_id, owner_id, reason, time.time()),
        )
        await self.connection.commit()

    async def _one(self, query: str, parameters: tuple) -> Ticket | None:
        async with self.connection.execute(query, parameters) as cursor:
            row = await cursor.fetchone()
        return _ticket(row) if row else None

    async def ticket_by_channel(self, channel_id: int) -> Ticket | None:
        return await self._one("SELECT * FROM tickets WHERE channel_id = ? AND status = 'open'", (channel_id,))

    async def open_tickets_of(self, guild_id: int, owner_id: int) -> list[Ticket]:
        async with self.connection.execute(
            "SELECT * FROM tickets WHERE guild_id = ? AND owner_id = ? AND status = 'open'", (guild_id, owner_id)
        ) as cursor:
            return [_ticket(row) for row in await cursor.fetchall()]

    async def open_tickets(self) -> list[Ticket]:
        async with self.connection.execute("SELECT * FROM tickets WHERE status = 'open'") as cursor:
            return [_ticket(row) for row in await cursor.fetchall()]

    async def claim(self, channel_id: int, member_id: int) -> None:
        await self.connection.execute("UPDATE tickets SET claimed_by = ? WHERE channel_id = ?", (member_id, channel_id))
        await self.connection.commit()

    async def mark_warned(self, channel_id: int, warned_at: float | None, warning_message_id: int | None) -> None:
        await self.connection.execute(
            "UPDATE tickets SET warned_at = ?, warning_message_id = ? WHERE channel_id = ?",
            (warned_at, warning_message_id, channel_id),
        )
        await self.connection.commit()

    async def close_ticket(self, channel_id: int, closed_by: int | None, reason: str) -> None:
        await self.connection.execute(
            "UPDATE tickets SET status = 'closed', closed_at = ?, closed_by = ?, close_reason = ? WHERE channel_id = ?",
            (time.time(), closed_by, reason, channel_id),
        )
        await self.connection.commit()


def _ticket(row) -> Ticket:
    return Ticket(
        ticket_id=row["ticket_id"],
        guild_id=row["guild_id"],
        number=row["number"],
        channel_id=row["channel_id"],
        owner_id=row["owner_id"],
        reason=row["reason"],
        claimed_by=row["claimed_by"],
        status=row["status"],
        created_at=row["created_at"],
        warned_at=row["warned_at"],
        warning_message_id=row["warning_message_id"],
    )
