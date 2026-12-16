import asyncio
import logging
import time
from datetime import UTC, datetime
from unittest.mock import AsyncMock, MagicMock

import discord
import pytest

from zifbot.bot.cogs import tickets
from zifbot.storage import GuildSettings, Storage


def fake_member(member_id: int, name: str = "alice", manage_channels: bool = False, role_ids=(), admin: bool = False):
    member = MagicMock(spec=discord.Member)
    member.id = member_id
    member.bot = False
    member.guild_permissions = MagicMock(administrator=admin)
    member.name = name
    member.mention = f"<@{member_id}>"
    member.__str__.return_value = name  # type: ignore[attr-defined]
    member.roles = [MagicMock(id=role_id) for role_id in role_ids]
    member.manage_channels_for_tests = manage_channels
    return member


def fake_channel(topic: str | None = None, name: str = "ticket", channel_id: int = 100, guild=None, overwrites=None):
    """overwrites: {target: view_channel} for overwrites_for; @everyone is hidden by default, as in a ticket."""
    guild = guild or fake_guild()
    overwrites = {guild.default_role: False, **(overwrites or {})}
    channel = MagicMock(spec=discord.TextChannel)
    channel.overwrites_for = lambda target: MagicMock(view_channel=overwrites.get(target))
    channel.id = channel_id
    channel.topic = topic
    channel.name = name
    channel.mention = f"#{name}"
    channel.guild = guild
    channel.last_message_id = None
    sent_ids = iter(range(9000, 9999))

    async def send(*args, **kwargs):
        message = MagicMock(id=next(sent_ids), created_at=datetime.now(UTC))
        channel.last_message_id = message.id  # what Discord does once the message is posted
        return message

    channel.send = AsyncMock(side_effect=send)
    channel.delete = AsyncMock()
    channel.permissions_for = lambda member: MagicMock(manage_channels=member.manage_channels_for_tests)

    async def history(limit, oldest_first):
        for _ in range(0):
            yield

    channel.history = history
    return channel


def fake_guild(guild_id: int = 1):
    guild = MagicMock(spec=discord.Guild)
    guild.id = guild_id
    guild.name = "Serveur"
    guild.text_channels = []
    guild.default_role = MagicMock()
    guild.me = MagicMock(id=1)
    guild.unavailable = False
    guild.get_role = lambda role_id: MagicMock(id=role_id, mention=f"<@&{role_id}>")
    guild.get_channel = lambda channel_id: next(
        (channel for channel in guild.text_channels if channel.id == channel_id), None
    )

    async def create_text_channel(name, overwrites, category, topic, reason):
        await asyncio.sleep(0.01)  # Discord takes time: a second click arrives meanwhile
        channel = fake_channel(topic, name, channel_id=100 + len(guild.text_channels), guild=guild)
        channel.overwrites_for_tests = overwrites
        guild.text_channels.append(channel)
        return channel

    guild.create_text_channel = AsyncMock(side_effect=create_text_channel)
    return guild


def fake_interaction(guild, member, channel=None):
    interaction = MagicMock()
    interaction.guild = guild
    interaction.user = member
    interaction.channel = channel
    interaction.response.defer = AsyncMock()
    interaction.response.send_message = AsyncMock()
    interaction.response.is_done = MagicMock(return_value=False)
    interaction.followup.send = AsyncMock()
    return interaction


@pytest.fixture
async def storage(tmp_path):
    opened = await Storage.open(tmp_path / "test.db")
    yield opened
    await opened.close()


@pytest.fixture
def cog(storage):
    bot = MagicMock()
    return tickets.Tickets(bot, storage)


# ── Pure helpers ───────────────────────────────────────────────────────
def test_owner_round_trip():
    assert tickets.ticket_owner_id(fake_channel(tickets.owner_topic(fake_member(42)))) == 42
    assert tickets.ticket_owner_id(fake_channel(None)) is None
    assert tickets.ticket_owner_id(fake_channel("Salon général")) is None


def test_find_open_ticket_uses_the_owner_id_not_the_name():
    guild = fake_guild()
    impostor = fake_channel("rien", name="ticket-bob", guild=guild)
    real = fake_channel(tickets.owner_topic(fake_member(42)), name="ticket-autre-nom", guild=guild)
    guild.text_channels = [impostor, real]
    assert tickets.find_open_ticket(guild, fake_member(42)) is real
    assert tickets.find_open_ticket(guild, fake_member(7, name="carol")) is None


def test_ticket_from_version_0_1_is_found_by_its_name():
    guild = fake_guild()
    legacy = fake_channel(None, name="ticket-alice", guild=guild)
    guild.text_channels = [legacy]
    assert tickets.find_open_ticket(guild, fake_member(42, name="Alice")) is legacy


def test_owner_of_a_0_1_ticket():
    owner = fake_member(42, name="renamed")
    admin = fake_member(1, name="admin", admin=True)
    stranger = fake_member(7, name="carol")
    channel = fake_channel(None, name="ticket-old-name", overwrites={owner: True, admin: True})
    assert tickets.channel_owner_id(channel, owner) == 42  # the only non-admin with access
    assert tickets.channel_owner_id(channel, admin) == tickets.UNKNOWN_OWNER
    assert tickets.channel_owner_id(channel, stranger) == tickets.UNKNOWN_OWNER


def test_a_public_channel_named_ticket_is_not_a_ticket():
    channel = fake_channel(None, name="ticket-infos")
    channel.overwrites_for = lambda target: MagicMock(view_channel=None)
    assert tickets.channel_owner_id(channel, fake_member(42)) is None


def test_channel_name_is_numbered():
    assert tickets.ticket_channel_name(42) == "ticket-0042"


@pytest.mark.parametrize(
    ("member", "staff"),
    [
        (fake_member(7), False),
        (fake_member(7, manage_channels=True), True),
        (fake_member(7, role_ids=(555,)), True),
        (fake_member(7, role_ids=(999,)), False),
    ],
)
def test_staff_and_close_rights(member, staff):
    settings = GuildSettings(1, staff_role_id=555)
    channel = fake_channel(tickets.owner_topic(fake_member(42)))
    assert tickets.is_staff(member, channel, settings) is staff
    assert tickets.can_close_ticket(member, channel, settings, owner_id=42) is staff
    assert tickets.can_close_ticket(fake_member(42), channel, settings, owner_id=42)


# ── Opening ────────────────────────────────────────────────────────────
async def test_double_submit_creates_one_numbered_ticket(cog, storage):
    guild = fake_guild()
    await storage.save_guild_settings(GuildSettings(1, staff_role_id=555))
    member = fake_member(42)
    first, second = fake_interaction(guild, member), fake_interaction(guild, member)

    await asyncio.gather(cog.create_ticket(first, "aide"), cog.create_ticket(second, "aide"))

    assert guild.create_text_channel.await_count == 1
    assert "déjà un ticket" in second.followup.send.await_args.args[0]
    channel = guild.text_channels[0]
    assert channel.name == "ticket-0001"
    assert any(getattr(target, "id", None) == 555 for target in channel.overwrites_for_tests)
    ticket = await storage.ticket_by_channel(channel.id)
    assert ticket is not None and (ticket.owner_id, ticket.reason) == (42, "aide")


async def test_ticket_with_deleted_channel_does_not_block_a_new_one(cog, storage):
    guild = fake_guild()
    await storage.add_ticket(1, 1, channel_id=999, owner_id=42, reason="ancien")  # channel no longer exists
    await cog.create_ticket(fake_interaction(guild, fake_member(42)), "nouveau")
    assert guild.create_text_channel.await_count == 1
    assert await storage.ticket_by_channel(999) is None


# ── Closing and inactivity ─────────────────────────────────────────────
async def test_close_records_and_deletes(cog, storage):
    guild = fake_guild()
    channel = fake_channel(guild=guild)
    guild.text_channels.append(channel)
    await storage.add_ticket(1, 3, channel.id, 42, "aide")
    await cog.close_ticket(channel, closed_by=fake_member(5), reason="résolu")
    channel.delete.assert_awaited_once()
    assert await storage.ticket_by_channel(channel.id) is None


def snowflake_at(timestamp: float) -> int:
    return discord.utils.time_snowflake(datetime.fromtimestamp(timestamp, UTC))


async def inactive_ticket(cog, storage, idle_days: float, inactivity_days: int = 2):
    guild = fake_guild()
    cog.bot.get_guild = lambda guild_id: guild
    channel = fake_channel(guild=guild)
    channel.last_message_id = snowflake_at(time.time() - idle_days * 86400)
    guild.text_channels.append(channel)
    await storage.save_guild_settings(GuildSettings(1, inactivity_days=inactivity_days))
    await storage.add_ticket(1, 1, channel.id, 42, "aide")
    return channel


async def test_inactive_ticket_is_warned_then_closed(cog, storage):
    channel = await inactive_ticket(cog, storage, idle_days=3)
    now = time.time()
    await cog._check_ticket_activity(await storage.ticket_by_channel(channel.id), now)
    channel.send.assert_awaited_once()
    assert "24 h" in channel.send.await_args.args[0]

    # The warning is the last message; nobody answers for 24 h. A pass in between keeps the warning,
    # even with a local clock behind Discord's.
    await cog._check_ticket_activity(await storage.ticket_by_channel(channel.id), now - 60)
    ticket = await storage.ticket_by_channel(channel.id)
    assert ticket is not None and ticket.warned_at is not None
    later = now + tickets.INACTIVITY_WARNING_SECONDS + 1
    await cog._check_ticket_activity(await storage.ticket_by_channel(channel.id), later)
    channel.delete.assert_awaited_once()


async def test_answer_after_warning_keeps_the_ticket(cog, storage):
    channel = await inactive_ticket(cog, storage, idle_days=3)
    now = time.time()
    await cog._check_ticket_activity(await storage.ticket_by_channel(channel.id), now)
    channel.last_message_id = snowflake_at(now + 3600)  # the member answered after the warning
    await cog._check_ticket_activity(await storage.ticket_by_channel(channel.id), now + 7200)
    ticket = await storage.ticket_by_channel(channel.id)
    assert ticket is not None and ticket.warned_at is None
    channel.delete.assert_not_awaited()


async def test_recent_ticket_is_left_alone(cog, storage):
    channel = await inactive_ticket(cog, storage, idle_days=1)
    await cog._check_ticket_activity(await storage.ticket_by_channel(channel.id), time.time())
    channel.send.assert_not_awaited()


async def test_no_auto_close_when_disabled(cog, storage):
    channel = await inactive_ticket(cog, storage, idle_days=30, inactivity_days=0)
    await cog._check_ticket_activity(await storage.ticket_by_channel(channel.id), time.time())
    channel.send.assert_not_awaited()


async def test_unavailable_server_keeps_its_tickets(cog, storage):
    channel = await inactive_ticket(cog, storage, idle_days=30)
    channel.guild.unavailable = True
    channel.guild.text_channels.clear()  # what Discord sends during an outage
    await cog._check_ticket_activity(await storage.ticket_by_channel(channel.id), time.time())
    assert await storage.ticket_by_channel(channel.id) is not None


async def test_two_closes_at_once_delete_once(cog, storage):
    guild = fake_guild()
    channel = fake_channel(guild=guild)
    await storage.add_ticket(1, 3, channel.id, 42, "aide")
    await asyncio.gather(
        cog.close_ticket(channel, closed_by=fake_member(5), reason="a"),
        cog.close_ticket(channel, closed_by=None, reason="b"),
    )
    channel.delete.assert_awaited_once()


async def test_the_bot_cannot_be_removed_from_a_ticket(cog, storage):
    guild = fake_guild()
    channel = fake_channel(guild=guild)
    channel.set_permissions = AsyncMock()
    await storage.add_ticket(1, 3, channel.id, 42, "aide")
    staff = fake_member(5, manage_channels=True)
    bot_member = fake_member(1, name="zifbot")
    interaction = fake_interaction(guild, staff, channel)
    await cog.remove_member.callback(cog, interaction, bot_member)
    channel.set_permissions.assert_not_awaited()


async def test_ticket_creation_tells_who_does_what(cog, storage, caplog):
    caplog.set_level(logging.INFO, logger="zifbot.trace")
    guild = fake_guild()
    await cog.create_ticket(fake_interaction(guild, fake_member(42)), "aide")
    steps = [(record.name.rsplit(".", 1)[-1], record.getMessage()) for record in caplog.records]
    sources = [source for source, _message in steps]
    assert sources.index("request") < sources.index("discord")  # the bot asks, then Discord confirms
    messages = " | ".join(message for _source, message in steps)
    for expected in ("numéro 1 réservé", "crée le salon ticket-0001", "salon #ticket-0001 créé", "enregistré en base"):
        assert expected in messages
