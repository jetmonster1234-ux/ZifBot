"""One-time move of version 0.1 files: config.json and .env sat inside the source tree, token in plain text."""

import json
import logging
import os
import shutil
from pathlib import Path

from dotenv import dotenv_values

from zifbot import paths, settings, token_store

logger = logging.getLogger(__name__)

LEGACY_CONFIG = Path("scripts") / "Affichage" / "config.json"
LEGACY_DOTENV = Path("scripts") / "bot" / ".env"
# Version 0.1 kept auth.json in %APPDATA%\ZifBot or ~/.config/ZifBot. Same place as now on Windows and Linux,
# but not on macOS, where the per-user config folder is ~/Library/Application Support/ZifBot.
LEGACY_AUTH_DIR = Path.home() / ".config" / "ZifBot"


def migrate_legacy_auth(legacy_auth_dir: Path = LEGACY_AUTH_DIR) -> list[str]:
    """Copy a 0.1 auth.json kept elsewhere, so the panel password still works and nobody can set a new one."""
    if os.environ.get(paths.HOME_OVERRIDE_VARIABLE):
        return []  # an isolated home must not pick up the real user's password
    legacy_auth = legacy_auth_dir / "auth.json"
    new_auth = paths.config_dir() / "auth.json"
    if legacy_auth.resolve() == new_auth.resolve() or not legacy_auth.is_file() or new_auth.exists():
        return []
    shutil.copy2(legacy_auth, new_auth)
    return [f"Mot de passe du panneau repris depuis {legacy_auth}."]


def migrate_legacy_files(legacy_root: Path = paths.LEGACY_ROOT) -> list[str]:
    """Move legacy settings and token to their new homes. Returns what was done, as messages for the user."""
    messages: list[str] = migrate_legacy_auth()
    legacy_config = legacy_root / LEGACY_CONFIG
    legacy_dotenv = legacy_root / LEGACY_DOTENV

    legacy_token = ""
    legacy_values: dict = {}
    if legacy_config.is_file():
        try:
            legacy_values = json.loads(legacy_config.read_text(encoding="utf-8"))
        except (OSError, ValueError) as error:
            logger.warning("Ancien config.json illisible : %s", error)
        if isinstance(legacy_values, dict):
            legacy_token = str(legacy_values.get("token") or "")
    if not legacy_token and legacy_dotenv.is_file():
        legacy_token = dotenv_values(legacy_dotenv).get(token_store.TOKEN_ENVIRONMENT_VARIABLE) or ""

    if legacy_token:
        try:
            if not token_store.stored_token():
                token_store.set_token(legacy_token)
                messages.append("Token déplacé dans le trousseau du système.")
        except token_store.TokenStoreError as error:
            messages.append(f"Token non déplacé ({error}). Il reste dans l'ancien fichier.")
            return messages

    if isinstance(legacy_values, dict) and legacy_values:
        if not settings.settings_path().exists():
            settings.save_settings(settings._from_dict(legacy_values))
            messages.append(f"Réglages déplacés dans {settings.settings_path()}.")
        legacy_config.unlink()
        messages.append(f"Ancien fichier supprimé : {legacy_config}.")

    if legacy_dotenv.is_file() and legacy_token:
        messages.append(f"Le token est maintenant dans le trousseau : vous pouvez supprimer {legacy_dotenv}.")
    return messages
