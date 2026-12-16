import dataclasses

import customtkinter as ctk

from zifbot import logging_setup, token_store
from zifbot.panel import strings
from zifbot.panel import tokens as tk
from zifbot.panel import widgets as w
from zifbot.settings import load_settings, save_settings


class ConfigPage(w.BasePage):
    def __init__(self, master, log, **kwargs):
        super().__init__(master, strings.NAV_CONFIG, strings.CONFIG_SUBTITLE, **kwargs)
        self.log = log

        form = w.card(self)
        form.pack(fill="x", padx=tk.SPACE_8, pady=(tk.SPACE_4, tk.SPACE_3))
        fields = ctk.CTkFrame(form, fg_color="transparent")
        fields.pack(fill="x", padx=tk.SPACE_6, pady=(tk.SPACE_1, tk.SPACE_6))

        self.token_entry = w.labelled_entry(fields, strings.TOKEN_LABEL, show="•")
        token_row = ctk.CTkFrame(fields, fg_color="transparent")
        token_row.pack(fill="x", pady=(tk.SPACE_1, 0))
        self.token_status = w.label(token_row, "", tk.SIZE_SMALL, tk.MUTED, anchor="w", justify="left")
        self.token_status.pack(side="left", fill="x", expand=True)
        self.show_token = w.switch(token_row, strings.SHOW_TOKEN, command=self._toggle_token_visibility)
        self.show_token.pack(side="right")

        self.activity_entry = w.labelled_entry(fields, strings.ACTIVITY_LABEL, placeholder=strings.ACTIVITY_PLACEHOLDER)

        self.auto_start = w.switch(fields, strings.AUTO_START)
        self.auto_start.pack(anchor="w", pady=(tk.SPACE_6, tk.SPACE_2))
        self.auto_restart = w.switch(fields, strings.AUTO_RESTART)
        self.auto_restart.pack(anchor="w", pady=tk.SPACE_2)
        self.verbose_logs = w.switch(fields, strings.VERBOSE_LOGS)
        self.verbose_logs.pack(anchor="w", pady=tk.SPACE_2)
        self.ticket_transcripts = w.switch(fields, strings.TICKET_TRANSCRIPTS)
        self.ticket_transcripts.pack(anchor="w", pady=(tk.SPACE_2, 0))
        w.label(fields, strings.TICKET_TRANSCRIPTS_HINT, tk.SIZE_SMALL, tk.MUTED, anchor="w", justify="left").pack(
            anchor="w", padx=(52, 0)
        )

        buttons = ctk.CTkFrame(self, fg_color="transparent")
        buttons.pack(fill="x", padx=tk.SPACE_8)
        w.primary_button(buttons, strings.SAVE_CONFIG, self.save).pack(side="left", padx=(0, tk.SPACE_2))
        w.secondary_button(buttons, strings.REVERT_CONFIG, self.fill_form).pack(side="left", padx=(0, tk.SPACE_2))
        w.secondary_button(buttons, strings.CLEAR_TOKEN, self.clear_token).pack(side="left")

        self.feedback = w.label(self, "", tk.SIZE_SMALL, tk.SUCCESS_TEXT, anchor="w", justify="left", wraplength=560)
        self.feedback.pack(anchor="w", padx=tk.SPACE_8, pady=tk.SPACE_3)

        self.fill_form()

    def _toggle_token_visibility(self) -> None:
        self.token_entry.configure(show="" if self.show_token.get() else "•")

    def _refresh_token_status(self) -> None:
        if token_store.token_from_environment():
            text = strings.TOKEN_FROM_ENVIRONMENT
        else:
            try:
                text = strings.TOKEN_STORED if token_store.stored_token() else strings.TOKEN_MISSING
            except token_store.TokenStoreError as error:
                text = str(error)
        self.token_status.configure(text=text)

    def fill_form(self) -> None:
        settings = load_settings()
        self.token_entry.delete(0, "end")  # a stored token is never shown again
        self.activity_entry.delete(0, "end")
        self.activity_entry.insert(0, settings.activity)
        for switch, value in (
            (self.auto_start, settings.auto_start),
            (self.auto_restart, settings.auto_restart),
            (self.verbose_logs, settings.verbose_logs),
            (self.ticket_transcripts, settings.ticket_transcripts),
        ):
            (switch.select if value else switch.deselect)()
        self._refresh_token_status()
        self.feedback.configure(text="")

    def _show_error(self, text: str) -> None:
        self.feedback.configure(text=text, text_color=tk.DANGER_TEXT)

    def _show_success(self, text: str) -> None:
        self.feedback.configure(text=text, text_color=tk.SUCCESS_TEXT)

    def save(self) -> None:
        new_token = self.token_entry.get().strip()
        if new_token and not token_store.looks_like_token(new_token):
            self._show_error(strings.TOKEN_FORMAT_WRONG)
            return
        settings = dataclasses.replace(
            load_settings(),  # keeps the panel preferences, which this page does not show
            activity=self.activity_entry.get().strip(),
            auto_start=bool(self.auto_start.get()),
            auto_restart=bool(self.auto_restart.get()),
            verbose_logs=bool(self.verbose_logs.get()),
            ticket_transcripts=bool(self.ticket_transcripts.get()),
        )
        try:
            save_settings(settings)
            if new_token:
                token_store.set_token(new_token)
        except OSError as error:
            self._show_error(strings.SAVE_FAILED.format(error=error))
            return
        except token_store.TokenStoreError as error:
            self._show_error(strings.TOKEN_NOT_SAVED.format(error=error))
            return
        logging_setup.set_discord_verbose(settings.verbose_logs)  # takes effect now, even with the bot running
        self.token_entry.delete(0, "end")
        self._refresh_token_status()
        self._show_success(strings.CONFIG_SAVED)
        self.log(strings.CONFIG_SAVED)

    def clear_token(self) -> None:
        w.confirm(self, strings.CLEAR_TOKEN_TITLE, strings.CLEAR_TOKEN_MESSAGE, strings.CLEAR_TOKEN, self._clear_token)

    def _clear_token(self) -> None:
        try:
            token_store.set_token("")
        except token_store.TokenStoreError as error:
            self._show_error(str(error))
            return
        self._refresh_token_status()
        self._show_success(strings.TOKEN_CLEARED)
