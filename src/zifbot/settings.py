"""Panel and bot settings, saved as JSON in the user's config folder. The token is not here: see token_store."""

import json
import logging
import os
from dataclasses import asdict, dataclass, fields
from pathlib import Path

from zifbot import paths

logger = logging.getLogger(__name__)

SETTINGS_FILE_NAME = "settings.json"


APPEARANCES = ("system", "light", "dark")
UI_SCALINGS = (80, 90, 100, 110, 125, 150)


@dataclass
class Settings:
    # Bot
    activity: str = ""
    auto_start: bool = True
    auto_restart: bool = True
    verbose_logs: bool = False
    ticket_transcripts: bool = False  # needs the Message Content intent
    # Panel
    appearance: str = "system"
    ui_scaling: int = 100
    always_on_top: bool = False


def _valid(settings: "Settings") -> "Settings":
    defaults = Settings()
    if settings.appearance not in APPEARANCES:
        settings.appearance = defaults.appearance
    if settings.ui_scaling not in UI_SCALINGS:
        settings.ui_scaling = defaults.ui_scaling
    return settings


def settings_path() -> Path:
    return paths.config_dir() / SETTINGS_FILE_NAME


def _from_dict(raw: dict) -> Settings:
    """Keep known keys with the right type; anything else falls back to its default."""
    defaults = Settings()
    values = {}
    for field in fields(Settings):
        value = raw.get(field.name, getattr(defaults, field.name))
        default_value = getattr(defaults, field.name)
        values[field.name] = value if type(value) is type(default_value) else default_value
    return _valid(Settings(**values))


def load_settings() -> Settings:
    try:
        raw = json.loads(settings_path().read_text(encoding="utf-8"))
    except FileNotFoundError:
        return Settings()
    except (OSError, ValueError) as error:
        logger.warning("Réglages illisibles (%s), valeurs par défaut utilisées.", error)
        return Settings()
    return _from_dict(raw) if isinstance(raw, dict) else Settings()


def save_settings(settings: Settings) -> None:
    """Write atomically, so a crash mid-write never leaves a half file."""
    target = settings_path()
    temporary = target.with_suffix(".tmp")
    temporary.write_text(json.dumps(asdict(settings), indent=2, ensure_ascii=False), encoding="utf-8")
    os.replace(temporary, target)
