import pytest

from zifbot.storage import GuildSettings, Storage


@pytest.fixture
async def storage(tmp_path):
    opened = await Storage.open(tmp_path / "test.db")
    yield opened
    await opened.close()


async def test_guild_settings_default_and_update(storage):
    assert await storage.guild_settings(1) == GuildSettings(1)
    await storage.save_guild_settings(GuildSettings(1, staff_role_id=10, log_channel_id=20, inactivity_days=3))
    await storage.save_guild_settings(GuildSettings(1, staff_role_id=11, log_channel_id=20, inactivity_days=3))
    assert await storage.guild_settings(1) == GuildSettings(1, staff_role_id=11, log_channel_id=20, inactivity_days=3)


async def test_ticket_numbers_count_per_server(storage):
    assert [await storage.take_ticket_number(1) for _ in range(3)] == [1, 2, 3]
    assert await storage.take_ticket_number(2) == 1


async def test_numbers_survive_settings_changes(storage):
    await storage.take_ticket_number(1)
    await storage.save_guild_settings(GuildSettings(1, staff_role_id=10))
    assert await storage.take_ticket_number(1) == 2


async def test_ticket_life_cycle(storage):
    await storage.add_ticket(guild_id=1, number=7, channel_id=100, owner_id=42, reason="aide")
    ticket = await storage.ticket_by_channel(100)
    assert ticket is not None and (ticket.number, ticket.owner_id, ticket.reason) == (7, 42, "aide")
    await storage.claim(100, 5)
    await storage.mark_warned(100, 123.0, 555)
    ticket = await storage.ticket_by_channel(100)
    assert ticket is not None and (ticket.claimed_by, ticket.warned_at, ticket.warning_message_id) == (5, 123.0, 555)
    assert [found.channel_id for found in await storage.open_tickets_of(1, 42)] == [100]
    await storage.close_ticket(100, closed_by=5, reason="résolu")
    assert await storage.ticket_by_channel(100) is None
    assert await storage.open_tickets_of(1, 42) == []
    assert await storage.open_tickets() == []


async def test_database_from_the_first_ticket_version_is_upgraded(tmp_path):
    import sqlite3

    path = tmp_path / "old.db"
    old = sqlite3.connect(path)
    old.executescript(
        """
        CREATE TABLE tickets (
            ticket_id INTEGER PRIMARY KEY AUTOINCREMENT, guild_id INTEGER NOT NULL, number INTEGER NOT NULL,
            channel_id INTEGER NOT NULL UNIQUE, owner_id INTEGER NOT NULL, reason TEXT NOT NULL DEFAULT '',
            claimed_by INTEGER, status TEXT NOT NULL DEFAULT 'open', created_at REAL NOT NULL, warned_at REAL,
            closed_at REAL, closed_by INTEGER, close_reason TEXT
        );
        INSERT INTO tickets (guild_id, number, channel_id, owner_id, reason, created_at)
            VALUES (1, 1, 100, 42, 'aide', 0);
        PRAGMA user_version = 1;
        """
    )
    old.close()

    storage = await Storage.open(path)
    try:
        ticket = await storage.ticket_by_channel(100)
        assert ticket is not None and ticket.owner_id == 42 and ticket.warning_message_id is None
        await storage.mark_warned(100, 1.0, 555)
    finally:
        await storage.close()
    reopened = await Storage.open(path)  # a second open must not try to add the column again
    await reopened.close()
