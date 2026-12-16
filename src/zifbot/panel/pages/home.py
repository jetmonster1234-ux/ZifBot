import time
from collections.abc import Callable
from importlib import resources

import customtkinter as ctk
from PIL import Image

from zifbot.events import BotState
from zifbot.panel import strings
from zifbot.panel import tokens as tk
from zifbot.panel import widgets as w

STATE_TITLE_COLOUR = {
    BotState.STOPPED: tk.MUTED,
    BotState.CONNECTING: tk.WARNING_TEXT,
    BotState.ONLINE: tk.SUCCESS_TEXT,
    BotState.STOPPING: tk.WARNING_TEXT,
    BotState.ERROR: tk.DANGER_TEXT,
}


def format_duration(seconds: int) -> str:
    return f"{seconds // 3600:02d}:{seconds % 3600 // 60:02d}:{seconds % 60:02d}"


class HomePage(w.BasePage):
    def __init__(self, master, on_toggle_bot, on_navigate, on_lock, on_open_app_settings, **kwargs):
        super().__init__(master, strings.NAV_HOME, strings.HOME_SUBTITLE, **kwargs)
        self.started_at: float | None = None
        self.latency_source: Callable[[], int | None] = lambda: None

        assets = resources.files("zifbot.panel") / "assets"
        with (
            resources.as_file(assets / "gear-light.png") as light_path,
            resources.as_file(assets / "gear-dark.png") as dark_path,
        ):
            self.gear_image = ctk.CTkImage(
                light_image=Image.open(light_path).convert("RGBA"),
                dark_image=Image.open(dark_path).convert("RGBA"),
                size=(18, 18),
            )
        w.secondary_button(
            self.header_actions, strings.OPEN_APP_SETTINGS, on_open_app_settings, image=self.gear_image, compound="left"
        ).pack()

        # Bot state and its main action
        status_card = w.card(self)
        status_card.pack(fill="x", padx=tk.SPACE_8, pady=(tk.SPACE_4, tk.SPACE_3))
        left = ctk.CTkFrame(status_card, fg_color="transparent")
        left.pack(side="left", fill="x", expand=True, padx=tk.SPACE_6, pady=tk.SPACE_6)
        self.state_title = w.label(left, "", tk.SIZE_TITLE, weight="bold", anchor="w")
        self.state_title.pack(anchor="w")
        self.state_hint = w.label(left, "", tk.SIZE_SMALL, tk.MUTED, anchor="w", justify="left", wraplength=420)
        self.state_hint.pack(anchor="w", pady=(2, 0))
        self.toggle_button = w.primary_button(status_card, strings.START_BOT, on_toggle_bot, width=180)
        self.toggle_button.pack(side="right", padx=tk.SPACE_6)

        # Figures
        stats = ctk.CTkFrame(self, fg_color="transparent")
        stats.pack(fill="x", padx=tk.SPACE_8, pady=tk.SPACE_1)
        stats.grid_columnconfigure((0, 1, 2, 3), weight=1, uniform="stats")
        self.uptime_value = self._stat(stats, 0, strings.STAT_UPTIME)
        self.latency_value = self._stat(stats, 1, strings.STAT_LATENCY)
        self.servers_value = self._stat(stats, 2, strings.STAT_SERVERS)
        self.commands_value = self._stat(stats, 3, strings.STAT_COMMANDS)

        # Shortcuts
        w.label(self, strings.QUICK_ACCESS, tk.SIZE_SUBTITLE, weight="bold", anchor="w").pack(
            anchor="w", padx=tk.SPACE_8, pady=(tk.SPACE_6, tk.SPACE_2)
        )
        quick = ctk.CTkFrame(self, fg_color="transparent")
        quick.pack(fill="x", padx=tk.SPACE_8)
        w.secondary_button(quick, strings.OPEN_CONFIG, lambda: on_navigate("config")).pack(
            side="left", padx=(0, tk.SPACE_2)
        )
        w.secondary_button(quick, strings.OPEN_TERMINAL, lambda: on_navigate("terminal")).pack(
            side="left", padx=(0, tk.SPACE_2)
        )
        w.secondary_button(quick, strings.LOCK_PANEL, on_lock).pack(side="left")

        self.set_state(BotState.STOPPED, "")
        self.set_guild_count(None)
        self.set_command_count(0)
        self._tick()

    def _stat(self, parent, column: int, title: str) -> ctk.CTkLabel:
        box = w.card(parent)
        box.grid(row=0, column=column, sticky="nsew", padx=(0, tk.SPACE_3) if column < 3 else 0)
        w.label(box, title, tk.SIZE_SMALL, tk.MUTED, anchor="w", justify="left", wraplength=140).pack(
            anchor="w", padx=tk.SPACE_4, pady=(tk.SPACE_4, 0)
        )
        value = w.label(box, strings.NO_VALUE, tk.SIZE_DISPLAY, weight="bold", anchor="w")
        value.pack(anchor="w", padx=tk.SPACE_4, pady=(2, tk.SPACE_4))
        return value

    def set_state(self, state: BotState, detail: str) -> None:
        self.state_title.configure(text=strings.STATE_TITLE[state], text_color=STATE_TITLE_COLOUR[state])
        self.state_hint.configure(text=detail or strings.STATE_HINT[state])
        self.started_at = time.monotonic() if state is BotState.ONLINE else None
        running = state in (BotState.CONNECTING, BotState.ONLINE)
        if running:
            self.toggle_button.configure(
                text=strings.STOP_BOT, fg_color=tk.DANGER_FILL, hover_color=tk.DANGER_FILL_HOVER, state="normal"
            )
        else:
            self.toggle_button.configure(
                text=strings.START_BOT,
                fg_color=tk.ACCENT,
                hover_color=tk.ACCENT_HOVER,
                state="disabled" if state is BotState.STOPPING else "normal",
            )

    def set_guild_count(self, count: int | None) -> None:
        self.servers_value.configure(text=strings.NO_VALUE if count is None else str(count))

    def set_command_count(self, count: int) -> None:
        self.commands_value.configure(text=str(count))

    def _tick(self) -> None:
        if self.started_at is not None:
            self.uptime_value.configure(text=format_duration(int(time.monotonic() - self.started_at)))
        else:
            self.uptime_value.configure(text=strings.NO_VALUE)
        latency = self.latency_source()
        self.latency_value.configure(text=strings.NO_VALUE if latency is None else str(latency))
        self.after(1000, self._tick)
