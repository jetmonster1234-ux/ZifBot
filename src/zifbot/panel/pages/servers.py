import io
import webbrowser

import customtkinter as ctk
from PIL import Image

from zifbot.bot.controller import BotController, BotNotReadyError
from zifbot.events import BotState, GuildInfo
from zifbot.panel import strings
from zifbot.panel import tokens as tk
from zifbot.panel import widgets as w

ICON_SIZE = 40


class ServerCard(ctk.CTkFrame):
    def __init__(self, master, guild: GuildInfo, on_leave):
        super().__init__(
            master, fg_color=tk.CARD, corner_radius=tk.RADIUS_LARGE, border_width=1, border_color=tk.BORDER
        )
        self.icon_image = None
        if guild.icon_png:
            image = Image.open(io.BytesIO(guild.icon_png)).convert("RGBA")
            self.icon_image = ctk.CTkImage(light_image=image, dark_image=image, size=(ICON_SIZE, ICON_SIZE))
        icon = ctk.CTkLabel(
            self,
            text="" if self.icon_image else guild.name[:1].upper(),
            image=self.icon_image,
            width=ICON_SIZE,
            height=ICON_SIZE,
            fg_color=tk.CARD_HOVER,
            corner_radius=tk.RADIUS_LARGE,
            font=tk.font(tk.SIZE_SUBTITLE, "bold"),
            text_color=tk.TEXT,
        )
        icon.pack(side="left", padx=tk.SPACE_4, pady=tk.SPACE_3)

        texts = ctk.CTkFrame(self, fg_color="transparent")
        texts.pack(side="left", fill="x", expand=True, pady=tk.SPACE_3)
        w.label(texts, guild.name, tk.SIZE_BODY, weight="bold", anchor="w").pack(anchor="w")
        members = (
            strings.MEMBER_COUNT.format(count=guild.member_count)
            if guild.member_count is not None
            else strings.MEMBER_COUNT_UNKNOWN
        )
        details = ctk.CTkLabel(
            texts,
            text=strings.SERVER_DETAILS.format(guild_id=guild.guild_id, members=members),
            font=tk.mono(tk.SIZE_SMALL),
            text_color=tk.MUTED,
            anchor="w",
        )
        details.pack(anchor="w")

        w.danger_button(self, strings.LEAVE_SERVER, lambda: on_leave(guild)).pack(side="right", padx=tk.SPACE_4)


class ServersPage(w.BasePage):
    def __init__(self, master, controller: BotController, log, on_navigate, **kwargs):
        super().__init__(master, strings.NAV_SERVERS, strings.SERVERS_SUBTITLE, **kwargs)
        self.controller = controller
        self.log = log
        self.on_navigate = on_navigate
        self.loading = False

        self.invite_button = w.secondary_button(self.header_actions, strings.INVITE_BOT, self.open_invite)
        self.invite_button.pack(side="left", padx=(0, tk.SPACE_2))
        self.refresh_button = w.secondary_button(self.header_actions, strings.REFRESH_SERVERS, self.refresh)
        self.refresh_button.pack(side="left")

        self.feedback = w.label(self, "", tk.SIZE_SMALL, tk.SUCCESS_TEXT, anchor="w", justify="left", wraplength=560)
        self.feedback.pack(anchor="w", padx=tk.SPACE_8)

        self.list_frame = ctk.CTkScrollableFrame(self, fg_color="transparent")
        self.list_frame.pack(fill="both", expand=True, padx=tk.SPACE_8, pady=(tk.SPACE_2, tk.SPACE_6))

    def on_shown(self) -> None:
        self.refresh()

    def on_state(self, state: BotState) -> None:
        self.refresh()

    def _clear(self) -> None:
        for child in self.list_frame.winfo_children():
            child.destroy()

    def _message(self, text: str, colour=tk.MUTED, action_text: str | None = None, action=None) -> None:
        """One state of the list (offline, loading, empty, error), each with its next step."""
        self._clear()
        box = ctk.CTkFrame(self.list_frame, fg_color="transparent")
        box.pack(fill="x", pady=tk.SPACE_6)
        w.label(box, text, tk.SIZE_BODY, colour, anchor="w", justify="left", wraplength=520).pack(anchor="w")
        if action_text and action:
            w.secondary_button(box, action_text, action).pack(anchor="w", pady=(tk.SPACE_3, 0))

    def open_invite(self) -> None:
        url = self.controller.invite_url
        if url is None:
            self._feedback(strings.SERVERS_OFFLINE, tk.DANGER_TEXT)
            return
        self.clipboard_clear()
        self.clipboard_append(url)
        opened = webbrowser.open(url)
        self._feedback((strings.INVITE_OPENED if opened else strings.INVITE_COPIED).format(url=url), tk.SUCCESS_TEXT)

    def refresh(self) -> None:
        self.invite_button.configure(state="normal" if self.controller.state is BotState.ONLINE else "disabled")
        if self.loading:
            return
        if self.controller.state is not BotState.ONLINE:
            self._message(strings.SERVERS_OFFLINE, action_text=strings.GO_HOME, action=lambda: self.on_navigate("home"))
            return
        try:
            future = self.controller.list_guilds()
        except BotNotReadyError:
            self._message(strings.SERVERS_OFFLINE, action_text=strings.GO_HOME, action=lambda: self.on_navigate("home"))
            return
        self.loading = True
        self.refresh_button.configure(state="disabled")
        self._message(strings.SERVERS_LOADING)
        w.when_done(self, future, self._show_guilds, self._show_error)

    def _done_loading(self) -> None:
        self.loading = False
        self.refresh_button.configure(state="normal")

    def _show_guilds(self, guilds: list[GuildInfo]) -> None:
        self._done_loading()
        if not guilds:
            self._message(strings.SERVERS_EMPTY, action_text=strings.INVITE_BOT, action=self.open_invite)
            return
        self._clear()
        for guild in guilds:
            ServerCard(self.list_frame, guild, self.ask_leave).pack(fill="x", pady=(0, tk.SPACE_2))

    def _show_error(self, error: BaseException) -> None:
        self._done_loading()
        self._message(strings.SERVERS_ERROR.format(error=error), tk.DANGER_TEXT, strings.RETRY, self.refresh)

    def ask_leave(self, guild: GuildInfo) -> None:
        w.confirm(
            self,
            strings.LEAVE_SERVER_TITLE.format(name=guild.name),
            strings.LEAVE_SERVER_MESSAGE.format(name=guild.name),
            strings.LEAVE_SERVER_CONFIRM,
            lambda: self._leave(guild),
        )

    def _leave(self, guild: GuildInfo) -> None:
        try:
            future = self.controller.leave_guild(guild.guild_id)
        except BotNotReadyError as error:
            self._feedback(strings.LEAVE_SERVER_FAILED.format(name=guild.name, error=error), tk.DANGER_TEXT)
            return

        def done(left: bool) -> None:
            text = (strings.LEFT_SERVER if left else strings.LEAVE_SERVER_GONE).format(name=guild.name)
            self._feedback(text, tk.SUCCESS_TEXT)
            self.log(text)
            self.refresh()

        def failed(error: BaseException) -> None:
            self._feedback(strings.LEAVE_SERVER_FAILED.format(name=guild.name, error=error), tk.DANGER_TEXT)

        w.when_done(self, future, done, failed)

    def _feedback(self, text: str, colour) -> None:
        self.feedback.configure(text=text, text_color=colour)
