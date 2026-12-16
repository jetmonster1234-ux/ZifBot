"""Design tokens of the panel: the only place with raw colours and font sizes.

Colours are (light, dark) pairs: customtkinter picks one from the appearance mode.
Every text and icon pair below was checked against WCAG 2.2 AA on the surfaces it is used on.
"""

import tkinter.font

import customtkinter as ctk

# ── Surfaces ───────────────────────────────────────────────────────────
SURFACE = ("#f4f4f8", "#12121c")  # main area
SIDEBAR = ("#e9e9f1", "#0a0a11")
CARD = ("#ffffff", "#1b1b2a")
CARD_HOVER = ("#ececf4", "#242438")
BORDER = ("#d4d4e0", "#2a2a40")  # structure only; inputs use INPUT_BORDER
TERMINAL = ("#ffffff", "#0a0a11")

# ── Text and marks ─────────────────────────────────────────────────────
TEXT = ("#16161f", "#e8e8f2")  # 14.9:1 and more
MUTED = ("#55556b", "#8b8ba6")  # 5.1:1 and more
INPUT_BORDER = ("#77778f", "#6a6a8c")  # 3.3:1 and more
FOCUS_RING = ("#2f3df0", "#8f9bff")  # 5.7:1 and more
INPUT_ECHO = ("#3341c9", "#8f9bff")

# ── Terminal: who acted (always with a word label, never colour alone) ──
SOURCE_DISCORD = ("#5b3fc4", "#b8a6ff")
SOURCE_BOT = ("#0b6b66", "#4fd6c8")
SOURCE_REQUEST = ("#a3247a", "#ff85cc")

# ── Accent (one hue) ───────────────────────────────────────────────────
ACCENT = ("#2f3df0", "#2f3df0")  # white text on it: 6.9:1
ACCENT_HOVER = ("#2431c9", "#4755ff")  # white text: 8.9:1 / 5.2:1
ON_FILL = "#ffffff"

# ── Status: text variants on surfaces, fill for buttons ────────────────
SUCCESS_TEXT = ("#0f7a4d", "#3ddc97")
WARNING_TEXT = ("#8a5a00", "#ffb84d")
DANGER_TEXT = ("#b3261e", "#ff5c6c")
DANGER_FILL = ("#c62f3d", "#c62f3d")  # white text: 5.4:1
DANGER_FILL_HOVER = ("#a82835", "#a82835")

# ── Space and shape (4 px grid) ────────────────────────────────────────
SPACE_1, SPACE_2, SPACE_3, SPACE_4, SPACE_6, SPACE_8 = 4, 8, 12, 16, 24, 32
RADIUS_SMALL, RADIUS_MEDIUM, RADIUS_LARGE = 4, 6, 8
CONTROL_HEIGHT = 36

# ── Type: system fonts, sizes in px ────────────────────────────────────
SIZE_CAPTION, SIZE_SMALL, SIZE_BODY, SIZE_SUBTITLE, SIZE_TITLE, SIZE_DISPLAY = 10, 13, 14, 16, 20, 24


def _system_family(named_font: str) -> str:
    return tkinter.font.nametofont(named_font).actual()["family"]


def font(size: int = SIZE_BODY, weight: str = "normal") -> ctk.CTkFont:
    """The system UI font. Needs a Tk root, so call it while building widgets."""
    return ctk.CTkFont(family=_system_family("TkDefaultFont"), size=size, weight=weight)  # type: ignore[arg-type]


def mono(size: int = SIZE_SMALL) -> ctk.CTkFont:
    """System monospace, for text people copy or compare (logs, ids, commands)."""
    return ctk.CTkFont(family=_system_family("TkFixedFont"), size=size)


def resolve(colour: str | tuple[str, str]) -> str:
    """Pick one colour of a pair for widgets that do not understand pairs (tkinter tags)."""
    if isinstance(colour, str):
        return colour
    return colour[1] if ctk.get_appearance_mode() == "Dark" else colour[0]
