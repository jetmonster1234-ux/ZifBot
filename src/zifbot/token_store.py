"""The Discord token lives in the OS keyring (Windows Credential Manager, macOS Keychain, Secret Service).

The DISCORD_TOKEN environment variable wins when set, for headless hosting.
"""

import contextlib
import os

import keyring
from keyring.errors import KeyringError, PasswordDeleteError

KEYRING_SERVICE = "ZifBot"
KEYRING_USERNAME = "discord-token"
TOKEN_ENVIRONMENT_VARIABLE = "DISCORD_TOKEN"  # noqa: S105 (a variable name, not a secret)


class TokenStoreError(Exception):
    """The keyring is missing or refused the operation."""


def token_from_environment() -> str | None:
    return os.environ.get(TOKEN_ENVIRONMENT_VARIABLE) or None


def stored_token() -> str | None:
    try:
        return keyring.get_password(KEYRING_SERVICE, KEYRING_USERNAME)
    except KeyringError as error:
        raise TokenStoreError(f"Trousseau du système indisponible : {error}") from error


def get_token() -> str | None:
    return token_from_environment() or stored_token()


def set_token(token: str) -> None:
    """Store the token; an empty value deletes it."""
    token = token.strip()
    try:
        if token:
            keyring.set_password(KEYRING_SERVICE, KEYRING_USERNAME, token)
            if keyring.get_password(KEYRING_SERVICE, KEYRING_USERNAME) != token:
                raise TokenStoreError("Le trousseau du système n'a pas gardé le token.")
        else:
            with contextlib.suppress(PasswordDeleteError):  # nothing stored: already in the wanted state
                keyring.delete_password(KEYRING_SERVICE, KEYRING_USERNAME)
    except KeyringError as error:
        raise TokenStoreError(f"Trousseau du système indisponible : {error}") from error


def looks_like_token(token: str) -> bool:
    """Discord bot tokens are three dot-separated base64url parts. A cheap check against pasting the wrong thing."""
    parts = token.strip().split(".")
    return len(parts) == 3 and all(parts) and len(token.strip()) >= 50
