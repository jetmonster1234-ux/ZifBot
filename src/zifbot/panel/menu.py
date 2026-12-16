import customtkinter as ctk

from zifbot.events import BotState
from zifbot.panel import strings
from zifbot.panel import tokens as tk
from zifbot.panel import widgets as w

NAVIGATION = (
    ("home", strings.NAV_HOME),
    ("config", strings.NAV_CONFIG),
    ("servers", strings.NAV_SERVERS),
    ("terminal", strings.NAV_TERMINAL),
)

STATE_DOT_COLOUR = {
    BotState.STOPPED: tk.MUTED,
    BotState.CONNECTING: tk.WARNING_TEXT,
    BotState.ONLINE: tk.SUCCESS_TEXT,
    BotState.STOPPING: tk.WARNING_TEXT,
    BotState.ERROR: tk.DANGER_TEXT,
}


class Sidebar(ctk.CTkFrame):
    def __init__(self, master, on_navigate):
        super().__init__(master, width=220, corner_radius=0, fg_color=tk.SIDEBAR)
        self.grid(row=0, column=0, sticky="nsew")
        self.grid_propagate(False)
        self.buttons: dict[str, ctk.CTkButton] = {}

        w.label(self, strings.APP_NAME, tk.SIZE_TITLE, weight="bold", anchor="w").pack(
            fill="x", padx=tk.SPACE_6, pady=(tk.SPACE_6, tk.SPACE_6)
        )
        for page_name, text in NAVIGATION:
            button = w.keyboard_button(
                ctk.CTkButton(
                    self,
                    text=text,
                    anchor="w",
                    height=40,
                    corner_radius=tk.RADIUS_LARGE,
                    font=tk.font(tk.SIZE_BODY),
                    fg_color="transparent",
                    text_color=tk.MUTED,
                    hover_color=tk.CARD,
                    command=lambda name=page_name: on_navigate(name),
                )
            )
            button.pack(fill="x", padx=tk.SPACE_4, pady=2)
            self.buttons[page_name] = button

        # Bot state, for reading only: starting and stopping happen on the home page.
        status_box = ctk.CTkFrame(self, fg_color=tk.CARD, corner_radius=tk.RADIUS_LARGE)
        status_box.pack(side="bottom", fill="x", padx=tk.SPACE_4, pady=tk.SPACE_6)
        self.status_dot = w.label(status_box, "●", tk.SIZE_BODY, tk.MUTED)
        self.status_dot.pack(side="left", padx=(tk.SPACE_3, tk.SPACE_2), pady=tk.SPACE_3)
        self.status_text = w.label(status_box, strings.SIDEBAR_STATE[BotState.STOPPED], tk.SIZE_SMALL)
        self.status_text.pack(side="left", pady=tk.SPACE_3)

    def set_active(self, page_name: str) -> None:
        for name, button in self.buttons.items():
            active = name == page_name
            button.configure(
                fg_color=tk.ACCENT if active else "transparent",
                text_color=tk.ON_FILL if active else tk.MUTED,
                hover_color=tk.ACCENT_HOVER if active else tk.CARD,
            )

    def set_state(self, state: BotState) -> None:
        self.status_dot.configure(text_color=STATE_DOT_COLOUR[state])
        self.status_text.configure(text=strings.SIDEBAR_STATE[state])
