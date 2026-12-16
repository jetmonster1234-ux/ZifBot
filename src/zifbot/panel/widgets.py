"""Shared building blocks: pages, cards, buttons and dialogs, all reachable from the keyboard."""

import concurrent.futures
from collections.abc import Callable
from typing import Any

import customtkinter as ctk

from zifbot.panel import strings
from zifbot.panel import tokens as tk

FUTURE_POLL_MILLISECONDS = 100


class BotStoppedError(Exception):
    """A request to the bot was cancelled because the bot stopped."""


# ── Keyboard access ────────────────────────────────────────────────────
# customtkinter draws buttons and switches on a canvas that never takes focus. These helpers make the
# canvas a Tab stop, draw a 2 px focus ring while it has keyboard focus, and activate it with Space or Enter.


def _focus_bindings(canvas: Any, on_focus: Callable[[bool], None], activate: Callable[[], Any], keys) -> None:
    canvas.configure(takefocus=1)
    canvas.bind("<FocusIn>", lambda _event: on_focus(True), add="+")
    canvas.bind("<FocusOut>", lambda _event: on_focus(False), add="+")
    for key in keys:
        canvas.bind(key, lambda _event: activate(), add="+")


def keyboard_button(button: ctk.CTkButton) -> ctk.CTkButton:
    """2 px ring in FOCUS_RING while the button has keyboard focus; Space or Enter clicks it."""
    original_border = button.cget("border_width")

    def on_focus(focused: bool):
        if focused:
            button.configure(border_width=2, border_color=tk.FOCUS_RING)
        else:
            button.configure(border_width=original_border)

    def activate():
        if button.cget("state") != "disabled":
            button.invoke()

    _focus_bindings(button._canvas, on_focus, activate, ("<space>", "<Return>", "<KP_Enter>"))  # private attribute
    return button


def _underline_on_focus(widget: Any, size: int) -> Callable[[bool], None]:
    """Switches and menus have no border: underline their text and colour it while focused."""
    plain, underlined = tk.font(size), tk.font(size)
    underlined.configure(underline=True)

    def on_focus(focused: bool):
        widget.configure(font=underlined if focused else plain)

    return on_focus


def keyboard_switch(switch: ctk.CTkSwitch) -> ctk.CTkSwitch:
    on_focus = _underline_on_focus(switch, tk.SIZE_BODY)
    _focus_bindings(switch._canvas, on_focus, switch.toggle, ("<space>",))  # private attribute
    return switch


def keyboard_option_menu(menu: ctk.CTkOptionMenu) -> ctk.CTkOptionMenu:
    on_focus = _underline_on_focus(menu, tk.SIZE_BODY)
    _focus_bindings(menu._canvas, on_focus, menu._open_dropdown_menu, ("<space>", "<Return>"))  # private attribute
    return menu


# ── Buttons ────────────────────────────────────────────────────────────
def _button(master, text: str, command, fg_color, hover_color, text_color, bold: bool, **kwargs) -> ctk.CTkButton:
    options: dict[str, Any] = dict(
        font=tk.font(tk.SIZE_BODY, "bold" if bold else "normal"),
        fg_color=fg_color,
        hover_color=hover_color,
        text_color=text_color,
        corner_radius=tk.RADIUS_LARGE,
        height=tk.CONTROL_HEIGHT,
    )
    options.update(kwargs)
    return keyboard_button(ctk.CTkButton(master, text=text, command=command, **options))


def primary_button(master, text: str, command, **kwargs) -> ctk.CTkButton:
    """The one main action of a view."""
    return _button(master, text, command, tk.ACCENT, tk.ACCENT_HOVER, tk.ON_FILL, True, **kwargs)


def secondary_button(master, text: str, command, **kwargs) -> ctk.CTkButton:
    return _button(master, text, command, tk.CARD_HOVER, tk.BORDER, tk.TEXT, False, **kwargs)


def danger_button(master, text: str, command, **kwargs) -> ctk.CTkButton:
    return _button(master, text, command, tk.DANGER_FILL, tk.DANGER_FILL_HOVER, tk.ON_FILL, True, **kwargs)


def switch(master, text: str, **kwargs) -> ctk.CTkSwitch:
    return keyboard_switch(
        ctk.CTkSwitch(master, text=text, font=tk.font(), text_color=tk.TEXT, progress_color=tk.ACCENT, **kwargs)
    )


# ── Layout ─────────────────────────────────────────────────────────────
def card(master, **kwargs) -> ctk.CTkFrame:
    return ctk.CTkFrame(
        master, fg_color=tk.CARD, corner_radius=tk.RADIUS_LARGE, border_width=1, border_color=tk.BORDER, **kwargs
    )


def label(master, text: str, size: int = tk.SIZE_BODY, colour=tk.TEXT, weight: str = "normal", **kwargs):
    return ctk.CTkLabel(master, text=text, font=tk.font(size, weight), text_color=colour, **kwargs)


def labelled_entry(master, text: str, show: str | None = None, placeholder: str = "", **kwargs) -> ctk.CTkEntry:
    """A visible label above the field: a placeholder is never the label."""
    label(master, text, tk.SIZE_SMALL, tk.MUTED, anchor="w").pack(fill="x", pady=(tk.SPACE_4, tk.SPACE_1))
    entry = ctk.CTkEntry(
        master,
        height=tk.CONTROL_HEIGHT,
        font=tk.font(),
        text_color=tk.TEXT,
        fg_color=tk.SURFACE,
        border_color=tk.INPUT_BORDER,
        placeholder_text=placeholder,
        show=show,
        **kwargs,
    )
    entry.pack(fill="x")
    return entry


class BasePage(ctk.CTkFrame):
    """A page: title and subtitle, placed in the main column. The header's right side takes page actions."""

    def __init__(self, master, title: str, subtitle: str = "", **kwargs):
        super().__init__(master, corner_radius=0, fg_color=tk.SURFACE, **kwargs)
        self.app = master
        self.grid(row=0, column=1, sticky="nsew")

        self.header = ctk.CTkFrame(self, fg_color="transparent")
        self.header.pack(fill="x", padx=tk.SPACE_8, pady=(tk.SPACE_6, tk.SPACE_2))
        titles = ctk.CTkFrame(self.header, fg_color="transparent")
        titles.pack(side="left", fill="x", expand=True)
        label(titles, title, tk.SIZE_DISPLAY, weight="bold", anchor="w").pack(anchor="w")
        if subtitle:
            label(titles, subtitle, tk.SIZE_SMALL, tk.MUTED, anchor="w").pack(anchor="w", pady=(2, 0))
        self.header_actions = ctk.CTkFrame(self.header, fg_color="transparent")
        self.header_actions.pack(side="right")

    def on_shown(self) -> None:
        """Called each time the page comes to the front."""


# ── Dialogs ────────────────────────────────────────────────────────────
def confirm(master, title: str, message: str, confirm_text: str, on_confirm: Callable[[], None]) -> ctk.CTkToplevel:
    """Ask before an irreversible action. Cancel has focus: Enter, Escape or closing the window cancels."""
    dialog = ctk.CTkToplevel(master, fg_color=tk.SURFACE)
    dialog.title(title)
    dialog.resizable(False, False)
    dialog.transient(master.winfo_toplevel())
    previous_focus = master.focus_get()

    label(dialog, title, tk.SIZE_TITLE, weight="bold", anchor="w").pack(
        fill="x", padx=tk.SPACE_6, pady=(tk.SPACE_6, tk.SPACE_2)
    )
    label(dialog, message, justify="left", anchor="w", wraplength=400).pack(fill="x", padx=tk.SPACE_6)

    def close():
        dialog.grab_release()
        dialog.destroy()
        if previous_focus is not None and previous_focus.winfo_exists():
            previous_focus.focus_set()

    def accept():
        close()
        on_confirm()

    row = ctk.CTkFrame(dialog, fg_color="transparent")
    row.pack(fill="x", padx=tk.SPACE_6, pady=tk.SPACE_6)
    danger_button(row, confirm_text, accept).pack(side="right")
    cancel_button = secondary_button(row, strings.CANCEL, close)
    cancel_button.pack(side="right", padx=(0, tk.SPACE_2))

    dialog.bind("<Escape>", lambda _event: close())
    dialog.protocol("WM_DELETE_WINDOW", close)

    def take_focus():
        dialog.grab_set()
        cancel_button._canvas.focus_set()  # private attribute

    dialog.after(100, take_focus)
    return dialog


# ── Futures from the bot thread ────────────────────────────────────────
def when_done(widget, future: concurrent.futures.Future, on_result: Callable[[Any], None], on_error) -> None:
    """Call back on the panel thread once a future from the bot thread finishes."""

    def check():
        if not widget.winfo_exists():
            return
        if not future.done():
            widget.after(FUTURE_POLL_MILLISECONDS, check)
            return
        if future.cancelled():  # the bot stopped while the request ran
            on_error(BotStoppedError("Le bot s'est arrêté pendant la demande."))
            return
        error = future.exception()
        if error is not None:
            on_error(error)
        else:
            on_result(future.result())

    widget.after(FUTURE_POLL_MILLISECONDS, check)
