"""The panel window: pages, lock, and the link to the bot controller."""

import gc
import logging
import queue
from importlib import resources

import customtkinter as ctk
from PIL import Image, ImageTk

from zifbot import logging_setup, migrate
from zifbot.bot.controller import BotController
from zifbot.events import BotState, CommandUsedEvent, GuildCountEvent, LogEvent, StateEvent
from zifbot.panel import strings
from zifbot.panel import tokens as tk
from zifbot.panel import widgets as w
from zifbot.panel.app_settings import AppSettingsDialog, apply_panel_settings
from zifbot.panel.lock import LockScreen
from zifbot.panel.menu import Sidebar
from zifbot.panel.pages.config import ConfigPage
from zifbot.panel.pages.home import HomePage
from zifbot.panel.pages.servers import ServersPage
from zifbot.panel.pages.terminal import TerminalPage
from zifbot.settings import load_settings

logger = logging.getLogger("zifbot.panel")

EVENT_POLL_MILLISECONDS = 100
GARBAGE_COLLECT_MILLISECONDS = 1000
MINIMUM_WIDTH, MINIMUM_HEIGHT = 900, 600


class PanelApp(ctk.CTk):
    def __init__(self, controller: BotController | None = None, events: queue.Queue | None = None):
        super().__init__(fg_color=tk.SURFACE)
        self.events: queue.Queue = events or queue.Queue()
        logging_setup.setup_logging(panel_events=self.events)
        self.controller = controller or BotController(self.events)
        apply_panel_settings(self, load_settings())

        self.title(strings.APP_TITLE)
        self.geometry(f"{MINIMUM_WIDTH}x{MINIMUM_HEIGHT}")
        self.minsize(MINIMUM_WIDTH, MINIMUM_HEIGHT)
        self.grid_rowconfigure(0, weight=1)
        self.grid_columnconfigure(1, weight=1)
        self._set_icon()

        self.unlocked_once = False
        self.current_page = "home"
        self.command_count = 0
        self.app_settings_dialog: AppSettingsDialog | None = None

        self.sidebar = Sidebar(self, on_navigate=self.show)
        self.home = HomePage(
            self,
            on_toggle_bot=self.toggle_bot,
            on_navigate=self.show,
            on_lock=self.lock,
            on_open_app_settings=self.open_app_settings,
        )
        self.home.latency_source = lambda: self.controller.latency_ms
        self.config_page = ConfigPage(self, log=self.log)
        self.servers = ServersPage(self, controller=self.controller, log=self.log, on_navigate=self.show)
        self.terminal = TerminalPage(self, controller=self.controller, on_toggle_bot=self.toggle_bot)
        self.pages: dict[str, w.BasePage] = {
            "home": self.home,
            "config": self.config_page,
            "servers": self.servers,
            "terminal": self.terminal,
        }

        self.protocol("WM_DELETE_WINDOW", self.on_close)
        self.after(EVENT_POLL_MILLISECONDS, self._drain_events)
        # Tk objects (fonts, images) must be freed on this thread. The cycle collector runs on whichever thread
        # happens to allocate, the bot thread included, where freeing a Tk font waits for this thread: a deadlock
        # whenever this thread waits for the bot (closing the window). So cycles are collected here only.
        gc.disable()
        self.after(GARBAGE_COLLECT_MILLISECONDS, self._collect_garbage)
        for message in migrate.migrate_legacy_files():
            logger.info(message)
        self.lock()

    def _set_icon(self) -> None:
        icon_file = resources.files("zifbot.panel") / "assets" / "logo.png"
        with resources.as_file(icon_file) as icon_path:
            self.icon_photo = ImageTk.PhotoImage(Image.open(icon_path))
        self.iconphoto(True, self.icon_photo)  # type: ignore[arg-type]

    # ── Lock ───────────────────────────────────────────────────────────
    def lock(self) -> None:
        """Hide every page, so nothing behind the lock screen can be reached with Tab."""
        self.sidebar.grid_remove()
        for page in self.pages.values():
            page.grid_remove()
        LockScreen(self, on_unlocked=self.on_unlocked).show()

    def on_unlocked(self) -> None:
        self.sidebar.grid()
        for page in self.pages.values():
            page.grid()
        self.show(self.current_page)
        if not self.unlocked_once:
            self.unlocked_once = True
            if load_settings().auto_start:
                self.controller.start()

    # ── Navigation and log ─────────────────────────────────────────────
    def show(self, page_name: str) -> None:
        self.current_page = page_name
        page = self.pages[page_name]
        page.tkraise()
        self.sidebar.set_active(page_name)
        page.on_shown()

    def log(self, text: str) -> None:
        logger.info(text)

    def open_app_settings(self) -> None:
        if self.app_settings_dialog is not None and self.app_settings_dialog.winfo_exists():
            self.app_settings_dialog.focus_force()
            return
        self.app_settings_dialog = AppSettingsDialog(self, on_close=lambda: None)

    # ── Bot ────────────────────────────────────────────────────────────
    def toggle_bot(self) -> None:
        if self.controller.state in (BotState.CONNECTING, BotState.ONLINE):
            self.controller.stop()
        elif not self.controller.is_running():
            self.command_count = 0
            self.home.set_command_count(0)
            self.controller.start()

    def _collect_garbage(self) -> None:
        gc.collect()
        self.after(GARBAGE_COLLECT_MILLISECONDS, self._collect_garbage)

    def _drain_events(self) -> None:
        while True:
            try:
                event = self.events.get_nowait()
            except queue.Empty:
                break
            try:
                self._handle(event)
            except Exception:
                logger.exception("Erreur d'affichage d'un évènement du bot.")
        self.after(EVENT_POLL_MILLISECONDS, self._drain_events)

    def _handle(self, event) -> None:
        if isinstance(event, LogEvent):
            self.terminal.write_log(event.level, event.message, event.created, event.source)
        elif isinstance(event, StateEvent):
            self.home.set_state(event.state, event.detail)
            self.sidebar.set_state(event.state)
            if event.state is not BotState.ONLINE:
                self.home.set_guild_count(None)
            if self.current_page == "servers" or event.state is not BotState.ONLINE:
                self.servers.on_state(event.state)
        elif isinstance(event, GuildCountEvent):
            self.home.set_guild_count(event.count)
            if self.current_page == "servers":
                self.servers.refresh()
        elif isinstance(event, CommandUsedEvent):
            self.command_count += 1
            self.home.set_command_count(self.command_count)

    def on_close(self) -> None:
        self.withdraw()  # disappear at once; the bot gets a few seconds to disconnect cleanly
        if not self.controller.shutdown():
            logger.warning("Le bot ne s'est pas arrêté à temps.")
        self.destroy()
        gc.enable()


def main() -> None:
    PanelApp().mainloop()


if __name__ == "__main__":
    main()
