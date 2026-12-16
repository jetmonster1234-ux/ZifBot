"""Lock screen shown over the panel: create the password on first launch, then ask for it."""

from collections.abc import Callable

import customtkinter as ctk

from zifbot.panel import strings
from zifbot.panel import tokens as tk
from zifbot.panel import widgets as w
from zifbot.panel.auth import AuthFileError, PasswordStore, password_problem


class LockScreen(ctk.CTkFrame):
    def __init__(self, master, on_unlocked: Callable[[], None], store: PasswordStore | None = None):
        super().__init__(master, fg_color=tk.SIDEBAR, corner_radius=0)
        self.on_unlocked = on_unlocked
        self.store = store or PasswordStore()
        self.creating = not self.store.exists()
        self.countdown_job: str | None = None

        box = ctk.CTkFrame(self, fg_color="transparent", width=300)
        box.pack(expand=True)

        w.label(
            box, strings.LOCK_CREATE_TITLE if self.creating else strings.LOCK_TITLE, tk.SIZE_DISPLAY, weight="bold"
        ).pack(pady=(0, tk.SPACE_1))
        w.label(box, strings.LOCK_CREATE_HINT if self.creating else strings.LOCK_HINT, tk.SIZE_SMALL, tk.MUTED).pack(
            pady=(0, tk.SPACE_3)
        )

        self.password_entry = w.labelled_entry(box, strings.PASSWORD_LABEL, show="•", width=300)
        self.confirmation_entry = (
            w.labelled_entry(box, strings.PASSWORD_CONFIRM_LABEL, show="•", width=300) if self.creating else None
        )
        if self.confirmation_entry is not None:
            confirmation_entry = self.confirmation_entry
            self.password_entry.bind("<Return>", lambda _event: confirmation_entry.focus())
            confirmation_entry.bind("<Return>", lambda _event: self.submit())
        else:
            self.password_entry.bind("<Return>", lambda _event: self.submit())

        self.submit_button = w.primary_button(
            box, strings.CREATE_PASSWORD if self.creating else strings.UNLOCK, self.submit, width=300
        )
        self.submit_button.pack(pady=(tk.SPACE_4, tk.SPACE_2))

        # role="alert" equivalent: errors stay on screen until the next attempt.
        self.message_label = w.label(box, "", tk.SIZE_SMALL, tk.DANGER_TEXT, wraplength=300, justify="left")
        self.message_label.pack(fill="x")

    def show(self) -> None:
        self.place(relx=0, rely=0, relwidth=1, relheight=1)
        self.lift()
        self.after(50, self.password_entry.focus)

    def submit(self) -> None:
        if self.countdown_job is not None:
            return  # locked out: Enter on the disabled field must not start another countdown
        if self.creating:
            self._create()
        else:
            self._verify()

    def _create(self) -> None:
        if self.confirmation_entry is None:
            return
        password = self.password_entry.get()
        problem = password_problem(password, self.confirmation_entry.get())
        if problem:
            self.confirmation_entry.delete(0, "end")
            self._message(problem)
            return
        try:
            self.store.create(password)
        except OSError as error:
            self._message(strings.SAVE_FAILED.format(error=error))
            return
        self._unlock()

    def _verify(self) -> None:
        self._message(strings.CHECKING, tk.MUTED)
        self.update_idletasks()  # the hash takes a fraction of a second: show that something happens
        try:
            result = self.store.verify(self.password_entry.get())
        except (AuthFileError, OSError) as error:
            self._message(str(error))
            return
        self.password_entry.delete(0, "end")
        if result.unlocked:
            self._unlock()
        elif result.locked_for_seconds:
            self._countdown(result.locked_for_seconds)
        else:
            self._message(strings.WRONG_PASSWORD.format(count=result.attempts_before_lockout))

    def _countdown(self, seconds: int) -> None:
        if seconds <= 0:
            self.countdown_job = None
            self.submit_button.configure(state="normal")
            self.password_entry.configure(state="normal")
            self._message("")
            self.password_entry.focus()
            return
        self.submit_button.configure(state="disabled")
        self.password_entry.configure(state="disabled")
        self._message(strings.LOCKED_OUT.format(seconds=seconds))
        self.countdown_job = self.after(1000, self._countdown, seconds - 1)

    def _message(self, text: str, colour=tk.DANGER_TEXT) -> None:
        self.message_label.configure(text=text, text_color=colour)

    def _unlock(self) -> None:
        if self.countdown_job:
            self.after_cancel(self.countdown_job)
        self.destroy()  # a fresh screen is built on the next lock, in the right mode
        self.on_unlocked()
