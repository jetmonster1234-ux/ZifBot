"""Runs the bot in a background thread and is the only way the panel talks to it.

Every call here is safe from the panel thread. Results come back as futures, and everything the bot
does (state changes, logs, command use) arrives as events in the queue given at construction.
"""

import asyncio
import concurrent.futures
import contextlib
import enum
import logging
import queue
import threading
import time
from collections.abc import Callable, Coroutine
from typing import Any

import discord

from zifbot import logging_setup, token_store
from zifbot.bot.client import BotListener, ClientFactory, ZifBot, create_client, invite_url
from zifbot.events import BotState, CommandUsedEvent, GuildCountEvent, GuildInfo, StateEvent
from zifbot.settings import Settings, load_settings

logger = logging.getLogger(__name__)

MAX_RESTARTS = 3
RESTART_DELAY_SECONDS = 5
HEALTHY_RUN_SECONDS = 10 * 60  # a run this long resets the restart counter
SHUTDOWN_TIMEOUT_SECONDS = 5


class BotNotReadyError(Exception):
    """The bot is not connected, so it cannot do what was asked."""


class _RunOutcome(enum.Enum):
    STOPPED = "stopped"
    LOGIN_FAILED = "login_failed"
    CRASHED = "crashed"


class BotController(BotListener):
    def __init__(
        self,
        events: queue.Queue,
        settings_loader: Callable[[], Settings] = load_settings,
        token_loader: Callable[[], str | None] = token_store.get_token,
        client_factory: ClientFactory = create_client,
    ):
        self.events = events
        self.settings_loader = settings_loader
        self.token_loader = token_loader
        self.client_factory = client_factory
        self._state = BotState.STOPPED
        self._state_lock = threading.Lock()
        self._stop_requested = threading.Event()
        self._thread: threading.Thread | None = None
        self._loop: asyncio.AbstractEventLoop | None = None
        self._client: ZifBot | None = None
        self._close_task: asyncio.Task | None = None

    # ── State ──────────────────────────────────────────────────────────
    @property
    def state(self) -> BotState:
        with self._state_lock:
            return self._state

    def _set_state(self, state: BotState, detail: str = "") -> None:
        with self._state_lock:
            self._state = state
        self.events.put(StateEvent(state, detail))

    @property
    def latency_ms(self) -> int | None:
        client = self._client
        if client is None or not client.is_ready():
            return None
        latency = client.latency
        return None if latency != latency else round(latency * 1000)  # NaN before the first heartbeat

    @property
    def invite_url(self) -> str | None:
        """Invite link built from the connected bot's application id; None until it is online."""
        client = self._client
        if client is None or not client.is_ready() or client.application_id is None:
            return None
        return invite_url(client.application_id)

    # ── BotListener: called on the bot thread ──────────────────────────
    def on_ready(self, guild_count: int) -> None:
        if self._stop_requested.is_set():
            return  # a READY that arrived after stop(): the panel must keep showing "stopping"
        self._set_state(BotState.ONLINE)
        self.events.put(GuildCountEvent(guild_count))

    def on_guild_count(self, guild_count: int) -> None:
        self.events.put(GuildCountEvent(guild_count))

    def on_command_used(self, command_name: str) -> None:
        self.events.put(CommandUsedEvent(command_name))

    # ── Start and stop ─────────────────────────────────────────────────
    def is_running(self) -> bool:
        return self._thread is not None and self._thread.is_alive()

    def start(self) -> None:
        if self.is_running():
            return
        self._stop_requested.clear()
        self._thread = threading.Thread(target=self._run, name="zifbot-bot", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        """Ask the bot to stop. Works at any moment, including while it connects."""
        if not self.is_running():
            return
        self._stop_requested.set()  # set before reading the loop: _session checks it after publishing the loop
        self._set_state(BotState.STOPPING)
        loop, client = self._loop, self._client
        if loop is not None and client is not None and not loop.is_closed():
            with contextlib.suppress(RuntimeError):  # the loop closed in between: the bot is already stopping
                loop.call_soon_threadsafe(self._close_client, client)

    def shutdown(self, timeout: float = SHUTDOWN_TIMEOUT_SECONDS) -> bool:
        """Stop and wait for the bot thread. Returns False when it did not finish in time."""
        self.stop()
        thread = self._thread
        if thread is not None:
            thread.join(timeout)
            return not thread.is_alive()
        return True

    def _close_client(self, client: ZifBot) -> None:
        self._close_task = asyncio.get_running_loop().create_task(client.close())

    # ── The bot thread ─────────────────────────────────────────────────
    def _run(self) -> None:
        final_state, final_detail = BotState.ERROR, "Erreur inattendue du bot."
        try:
            final_state, final_detail = self._run_until_stopped()
        except Exception:
            logger.exception("Erreur inattendue du bot.")
        finally:
            logger.info("Bot arrêté.")
            self._set_state(final_state, final_detail)

    def _run_until_stopped(self) -> tuple[BotState, str]:
        restarts = 0
        final_state, final_detail = BotState.STOPPED, ""
        while not self._stop_requested.is_set():
            settings = self.settings_loader()
            logging_setup.set_discord_verbose(settings.verbose_logs)
            try:
                token = self.token_loader()
            except token_store.TokenStoreError as error:
                logger.error("%s", error)
                final_state, final_detail = BotState.ERROR, str(error)
                break
            if not token:
                message = "Aucun token. Renseignez-le dans Configuration, ou dans la variable DISCORD_TOKEN."
                logger.error(message)
                final_state, final_detail = BotState.ERROR, message
                break

            if self._stop_requested.is_set():
                break
            self._set_state(BotState.CONNECTING)
            logger.info("Démarrage du bot…")
            run_started = time.monotonic()
            outcome = self._run_once(token, settings)

            if self._stop_requested.is_set() or outcome is _RunOutcome.STOPPED:
                break
            if outcome is _RunOutcome.LOGIN_FAILED:
                final_state, final_detail = BotState.ERROR, "Connexion refusée par Discord."
                break
            if time.monotonic() - run_started > HEALTHY_RUN_SECONDS:
                restarts = 0
            if not settings.auto_restart:
                final_state, final_detail = BotState.ERROR, "Le bot s'est arrêté sur une erreur."
                break
            restarts += 1
            if restarts > MAX_RESTARTS:
                logger.error("Trop de redémarrages (%d), abandon.", MAX_RESTARTS)
                final_state, final_detail = BotState.ERROR, "Trop de redémarrages."
                break
            logger.warning("Redémarrage dans %d s (%d/%d)…", RESTART_DELAY_SECONDS, restarts, MAX_RESTARTS)
            if self._stop_requested.wait(RESTART_DELAY_SECONDS):
                break
        return final_state, final_detail

    def _run_once(self, token: str, settings: Settings) -> _RunOutcome:
        try:
            asyncio.run(self._session(token, settings))
            return _RunOutcome.STOPPED
        except discord.LoginFailure:
            logger.error("Token refusé par Discord. Vérifiez-le dans Configuration.")
            return _RunOutcome.LOGIN_FAILED
        except discord.PrivilegedIntentsRequired:
            logger.error("Discord refuse un intent privilégié : activez-le dans le portail développeur.")
            return _RunOutcome.LOGIN_FAILED
        except Exception:
            logger.exception("Le bot s'est arrêté sur une erreur.")
            return _RunOutcome.CRASHED
        finally:
            self._loop = None
            self._client = None
            self._close_task = None

    async def _session(self, token: str, settings: Settings) -> None:
        client = self.client_factory(self, settings)
        self._client = client
        self._loop = asyncio.get_running_loop()
        if self._stop_requested.is_set():  # stop() ran before the loop was published
            await client.close()
            return
        async with client:
            await client.start(token)

    # ── Actions from the panel ─────────────────────────────────────────
    def _submit[T](self, make_coroutine: Callable[[ZifBot], Coroutine[Any, Any, T]]) -> concurrent.futures.Future[T]:
        loop, client = self._loop, self._client
        if loop is None or client is None or not client.is_ready():
            raise BotNotReadyError("Le bot n'est pas connecté.")
        coroutine = make_coroutine(client)
        try:
            return asyncio.run_coroutine_threadsafe(coroutine, loop)
        except RuntimeError as error:  # the loop closed between the check and the call
            coroutine.close()
            raise BotNotReadyError("Le bot n'est pas connecté.") from error

    def list_guilds(self) -> concurrent.futures.Future[list[GuildInfo]]:
        async def icon_png(guild: discord.Guild) -> bytes | None:
            if guild.icon is None:
                return None
            try:
                return await guild.icon.with_size(64).with_format("png").read()
            except (discord.HTTPException, discord.NotFound):
                return None

        async def collect(client: ZifBot) -> list[GuildInfo]:
            guilds = sorted(client.guilds, key=lambda guild: guild.name.casefold())
            icons = await asyncio.gather(*(icon_png(guild) for guild in guilds))
            return [
                GuildInfo(guild_id=guild.id, name=guild.name, member_count=guild.member_count, icon_png=icon)
                for guild, icon in zip(guilds, icons, strict=True)
            ]

        return self._submit(collect)

    def leave_guild(self, guild_id: int) -> concurrent.futures.Future[bool]:
        async def leave(client: ZifBot) -> bool:
            guild = client.get_guild(guild_id)
            if guild is None:
                return False
            await guild.leave()
            return True

        return self._submit(leave)

    def sync_commands(self) -> concurrent.futures.Future[int]:
        async def sync(client: ZifBot) -> int:
            return await client.sync_commands()

        return self._submit(sync)
