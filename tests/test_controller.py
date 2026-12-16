import asyncio
import queue
import time
from typing import ClassVar

import discord
import pytest

from zifbot.bot import controller as controller_module
from zifbot.bot.controller import BotController, BotNotReadyError
from zifbot.events import BotState, GuildCountEvent, StateEvent
from zifbot.settings import Settings


class FakeGuild:
    def __init__(self, guild_id: int, name: str):
        self.id, self.name, self.member_count, self.icon = guild_id, name, 5, None
        self.left = False

    async def leave(self):
        self.left = True


class FakeClient:
    """Stands in for ZifBot. `behaviour` says what start() does."""

    created: ClassVar[list["FakeClient"]] = []

    def __init__(self, listener, settings, behaviour="online", connect_seconds=0.05):
        FakeClient.created.append(self)
        self.listener, self.behaviour, self.connect_seconds = listener, behaviour, connect_seconds
        self.ready = False
        self.closed = asyncio.Event()
        self.guild_list = [FakeGuild(1, "Bravo"), FakeGuild(2, "alpha")]
        self.latency = 0.05

    async def __aenter__(self):
        return self

    async def __aexit__(self, *exception):
        await self.close()

    async def start(self, token):
        if self.behaviour == "login_failure":
            raise discord.LoginFailure("bad token")
        if self.behaviour == "crash":
            raise RuntimeError("boom")
        try:
            await asyncio.wait_for(self.closed.wait(), self.connect_seconds)
            return  # closed while connecting
        except TimeoutError:
            pass
        self.ready = True
        self.listener.on_ready(len(self.guild_list))
        await self.closed.wait()

    async def close(self):
        self.ready = False
        self.closed.set()

    def is_ready(self):
        return self.ready

    @property
    def guilds(self):
        return list(self.guild_list)

    def get_guild(self, guild_id):
        return next((guild for guild in self.guild_list if guild.id == guild_id), None)

    async def sync_commands(self):
        return 1


def make_controller(behaviour="online", token: str | None = "token", settings=None, connect_seconds=0.05):
    FakeClient.created = []
    events: queue.Queue = queue.Queue()
    created = BotController(
        events,
        settings_loader=lambda: settings or Settings(),
        token_loader=lambda: token,
        client_factory=lambda listener, settings: FakeClient(listener, settings, behaviour, connect_seconds),  # type: ignore[arg-type]
    )
    return created, events


def states(events: queue.Queue) -> list[BotState]:
    found = []
    while not events.empty():
        event = events.get_nowait()
        if isinstance(event, StateEvent):
            found.append(event.state)
    return found


def wait_for(condition, timeout=3.0):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        if condition():
            return
        time.sleep(0.01)
    raise AssertionError("condition not met in time")


@pytest.fixture(autouse=True)
def fast_restarts(monkeypatch):
    monkeypatch.setattr(controller_module, "RESTART_DELAY_SECONDS", 0.01)


def test_start_goes_online_then_stops():
    controller, events = make_controller()
    controller.start()
    wait_for(lambda: controller.state is BotState.ONLINE)
    assert controller.latency_ms == 50
    assert controller.shutdown()
    assert controller.state is BotState.STOPPED
    assert states(events) == [BotState.CONNECTING, BotState.ONLINE, BotState.STOPPING, BotState.STOPPED]


def test_guild_count_is_reported():
    controller, events = make_controller()
    controller.start()
    wait_for(lambda: controller.state is BotState.ONLINE)
    controller.shutdown()
    counts = [event.count for event in list(events.queue) if isinstance(event, GuildCountEvent)]
    assert counts == [2]


def test_stop_while_connecting_is_not_lost():
    controller, _events = make_controller(connect_seconds=5)
    controller.start()
    wait_for(lambda: FakeClient.created)  # the client exists, still connecting
    started = time.monotonic()
    assert controller.shutdown(timeout=2)
    assert time.monotonic() - started < 2
    assert controller.state is BotState.STOPPED


def test_stop_before_the_loop_exists():
    controller, _events = make_controller()
    controller.start()
    controller.stop()  # immediately: the bot thread may not have built its loop yet
    assert controller.shutdown(timeout=2)
    assert controller.state is BotState.STOPPED


def test_crash_restarts_then_gives_up():
    controller, _events = make_controller(behaviour="crash")
    controller.start()
    wait_for(lambda: not controller.is_running())
    assert len(FakeClient.created) == controller_module.MAX_RESTARTS + 1
    assert controller.state is BotState.ERROR


def test_crash_without_auto_restart_stops_once():
    controller, _events = make_controller(behaviour="crash", settings=Settings(auto_restart=False))
    controller.start()
    wait_for(lambda: not controller.is_running())
    assert len(FakeClient.created) == 1
    assert controller.state is BotState.ERROR


def test_refused_token_does_not_restart():
    controller, _events = make_controller(behaviour="login_failure")
    controller.start()
    wait_for(lambda: not controller.is_running())
    assert len(FakeClient.created) == 1
    assert controller.state is BotState.ERROR


def test_missing_token():
    controller, _events = make_controller(token=None)
    controller.start()
    wait_for(lambda: not controller.is_running())
    assert FakeClient.created == []
    assert controller.state is BotState.ERROR


def test_actions_need_a_connected_bot():
    controller, _events = make_controller()
    with pytest.raises(BotNotReadyError):
        controller.list_guilds()


def test_list_and_leave_guilds():
    controller, _events = make_controller()
    controller.start()
    wait_for(lambda: controller.state is BotState.ONLINE)
    guilds = controller.list_guilds().result(timeout=2)
    assert [guild.name for guild in guilds] == ["alpha", "Bravo"]  # sorted, case ignored
    assert controller.leave_guild(1).result(timeout=2) is True
    assert controller.leave_guild(99).result(timeout=2) is False
    assert controller.sync_commands().result(timeout=2) == 1
    controller.shutdown()


def test_ready_after_stop_does_not_show_online():
    controller, events = make_controller()
    controller._stop_requested.set()
    controller.on_ready(3)
    assert controller.state is BotState.STOPPED
    assert events.empty()


def test_unexpected_error_still_ends_in_a_final_state():
    def broken_token_loader():
        raise ValueError("odd keyring backend")

    controller, _events = make_controller()
    controller.token_loader = broken_token_loader
    controller.start()
    wait_for(lambda: not controller.is_running())
    assert controller.state is BotState.ERROR


def test_request_cancelled_by_a_stop_reaches_the_error_path():
    controller, _events = make_controller()
    controller.start()
    wait_for(lambda: controller.state is BotState.ONLINE)

    async def never_ends(client):
        await asyncio.Event().wait()

    future = controller._submit(never_ends)
    controller.shutdown()
    assert future.cancelled()


def test_invite_link_has_the_ticket_permissions_and_commands():
    from urllib.parse import parse_qs, urlparse

    import discord

    from zifbot.bot.client import INVITE_PERMISSIONS, invite_url

    query = parse_qs(urlparse(invite_url(123456789)).query)
    assert query["client_id"] == ["123456789"]
    assert set(query["scope"][0].split()) == {"bot", "applications.commands"}
    permissions = discord.Permissions(int(query["permissions"][0]))
    assert permissions == INVITE_PERMISSIONS
    assert permissions.manage_channels and permissions.manage_roles and not permissions.administrator


def test_no_invite_link_while_offline():
    controller, _events = make_controller()
    assert controller.invite_url is None
