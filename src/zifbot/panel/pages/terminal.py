import logging
import time

import customtkinter as ctk

from zifbot.bot.controller import BotController, BotNotReadyError
from zifbot.events import BotState
from zifbot.panel import strings
from zifbot.panel import tokens as tk
from zifbot.panel import widgets as w

MAX_LINES = 2000

TAG_COLOURS = {
    "time": tk.MUTED,
    "info": tk.TEXT,
    "success": tk.SUCCESS_TEXT,
    "warning": tk.WARNING_TEXT,
    "error": tk.DANGER_TEXT,
    "input": tk.INPUT_ECHO,
    "source_discord": tk.SOURCE_DISCORD,
    "source_bot": tk.SOURCE_BOT,
    "source_request": tk.SOURCE_REQUEST,
    "source_library": tk.MUTED,
}
SOURCE_LABEL_WIDTH = max(len(label) for label in strings.SOURCE_LABELS.values())


def level_tag(level: int) -> str:
    if level >= logging.ERROR:
        return "error"
    if level >= logging.WARNING:
        return "warning"
    return "info"


class TerminalPage(w.BasePage):
    def __init__(self, master, controller: BotController, on_toggle_bot, **kwargs):
        super().__init__(master, strings.NAV_TERMINAL, strings.TERMINAL_SUBTITLE, **kwargs)
        self.controller = controller
        self.on_toggle_bot = on_toggle_bot

        w.secondary_button(self.header_actions, strings.SHOW_HELP, self.show_help).pack()
        w.label(self, strings.SOURCE_LEGEND, tk.SIZE_SMALL, tk.MUTED, anchor="w", justify="left", wraplength=760).pack(
            fill="x", padx=tk.SPACE_8
        )

        self.output = ctk.CTkTextbox(
            self,
            state="disabled",
            fg_color=tk.TERMINAL,
            text_color=tk.TEXT,  # type: ignore[arg-type]
            font=tk.mono(tk.SIZE_SMALL),
            corner_radius=tk.RADIUS_LARGE,
            border_width=1,
            border_color=tk.BORDER,
            wrap="word",
        )
        self.output.pack(fill="both", expand=True, padx=tk.SPACE_8, pady=(tk.SPACE_4, tk.SPACE_3))
        self.appearance_mode = ""

        row = ctk.CTkFrame(self, fg_color="transparent")
        row.pack(fill="x", padx=tk.SPACE_8, pady=(0, tk.SPACE_6))
        w.label(row, strings.COMMAND_LABEL, tk.SIZE_SMALL, tk.MUTED).pack(side="left", padx=(0, tk.SPACE_2))
        self.entry = ctk.CTkEntry(
            row,
            height=tk.CONTROL_HEIGHT,
            font=tk.mono(tk.SIZE_BODY),
            fg_color=tk.CARD,
            text_color=tk.TEXT,
            border_color=tk.INPUT_BORDER,
            placeholder_text=strings.COMMAND_PLACEHOLDER,
        )
        self.entry.pack(side="left", fill="x", expand=True, padx=(0, tk.SPACE_2))
        self.entry.bind("<Return>", lambda _event: self.submit())
        w.primary_button(row, strings.RUN_COMMAND, self.submit).pack(side="left")

        self.write(strings.TERMINAL_READY)

    def on_shown(self) -> None:
        self.entry.focus()

    def _apply_tag_colours(self) -> None:
        """tkinter tags take one colour, not a light/dark pair: re-pick them when the theme changes."""
        mode = ctk.get_appearance_mode()
        if mode == self.appearance_mode:
            return
        self.appearance_mode = mode
        text_widget = self.output._textbox  # private attribute: customtkinter has no tag API
        for tag, colour in TAG_COLOURS.items():
            text_widget.tag_config(tag, foreground=tk.resolve(colour))

    def write(self, text: str, tag: str = "info", created: float | None = None, source: str = "") -> None:
        self._apply_tag_colours()
        text_widget = self.output._textbox  # private attribute
        self.output.configure(state="normal")
        stamp = time.strftime("%H:%M:%S", time.localtime(created or time.time()))
        text_widget.insert("end", f"{stamp}  ", "time")
        if source in strings.SOURCE_LABELS:
            label = strings.SOURCE_LABELS[source].ljust(SOURCE_LABEL_WIDTH)
            text_widget.insert("end", f"{label}  ", f"source_{source}")
        text_widget.insert("end", strings.LEVEL_PREFIX.get(tag, "") + text + "\n", tag)
        line_count = int(text_widget.index("end-1c").split(".")[0])
        if line_count > MAX_LINES:
            text_widget.delete("1.0", f"{line_count - MAX_LINES}.0")
        self.output.configure(state="disabled")
        self.output.see("end")

    def write_log(self, level: int, message: str, created: float, source: str = "") -> None:
        self.write(message, level_tag(level), created, source)

    def clear(self) -> None:
        self.output.configure(state="normal")
        self.output.delete("1.0", "end")
        self.output.configure(state="disabled")

    def show_help(self) -> None:
        self.write(strings.HELP_TITLE)
        for name, description in strings.HELP_LINES:
            self.write(f"  {name:<8} {description}")

    def submit(self) -> None:
        command = self.entry.get().strip().lower()
        if not command:
            return
        self.entry.delete(0, "end")
        self.write(f"> {command}", "input")
        running = self.controller.is_running()

        if command == "help":
            self.show_help()
        elif command == "clear":
            self.clear()
        elif command == "status":
            self.write(strings.STATE_TITLE[self.controller.state])
        elif command == "start":
            if running:
                self.write(strings.ALREADY_RUNNING, "warning")
            else:
                self.on_toggle_bot()
        elif command == "stop":
            if not running:
                self.write(strings.ALREADY_STOPPED, "warning")
            else:
                self.on_toggle_bot()
        elif command == "sync":
            self._sync()
        else:
            self.write(strings.UNKNOWN_COMMAND.format(command=command), "error")

    def _sync(self) -> None:
        if self.controller.state is not BotState.ONLINE:
            self.write(strings.BOT_NOT_READY, "error")
            return
        try:
            future = self.controller.sync_commands()
        except BotNotReadyError:
            self.write(strings.BOT_NOT_READY, "error")
            return
        w.when_done(
            self,
            future,
            lambda count: self.write(strings.SYNC_DONE.format(count=count), "success"),
            lambda error: self.write(strings.SYNC_FAILED.format(error=error), "error"),
        )
