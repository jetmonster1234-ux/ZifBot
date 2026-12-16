"""Panel password: PBKDF2-SHA256 hash, persisted failure count and back-off. No UI here.

The lock keeps casual hands off the panel. It does not protect the token: the OS keyring does.
"""

import hashlib
import hmac
import json
import os
import time
from dataclasses import dataclass
from pathlib import Path

from zifbot import paths

ALGORITHM = "pbkdf2_sha256"
ITERATIONS = 600_000  # OWASP 2023 figure for PBKDF2-HMAC-SHA256
LEGACY_MINIMUM_ITERATIONS = 200_000  # what version 0.1 used; upgraded on next unlock
MINIMUM_PASSWORD_LENGTH = 8
FREE_ATTEMPTS = 5
FIRST_LOCKOUT_SECONDS = 30
MAXIMUM_LOCKOUT_SECONDS = 15 * 60
AUTH_FILE_NAME = "auth.json"


class AuthFileError(Exception):
    """auth.json is unreadable or was tampered with."""


@dataclass(frozen=True)
class VerifyResult:
    unlocked: bool
    locked_for_seconds: int = 0
    attempts_before_lockout: int = 0


def auth_path() -> Path:
    return paths.config_dir() / AUTH_FILE_NAME


def hash_password(password: str, salt: bytes, iterations: int) -> bytes:
    return hashlib.pbkdf2_hmac("sha256", password.encode(), salt, iterations)


def password_problem(password: str, confirmation: str) -> str | None:
    """The reason a new password is refused, or None when it is fine."""
    if len(password) < MINIMUM_PASSWORD_LENGTH:
        return f"Au moins {MINIMUM_PASSWORD_LENGTH} caractères."
    if password != confirmation:
        return "Les deux saisies sont différentes."
    return None


class PasswordStore:
    def __init__(self, path: Path | None = None, clock=time.time):
        self.path = path or auth_path()
        self.clock = clock

    def exists(self) -> bool:
        return self.path.exists()

    def create(self, password: str) -> None:
        if len(password) < MINIMUM_PASSWORD_LENGTH:
            raise ValueError(f"Au moins {MINIMUM_PASSWORD_LENGTH} caractères.")
        self._write(self._hashed(password) | {"failed_attempts": 0, "locked_until": 0})

    def verify(self, password: str) -> VerifyResult:
        data = self._read()
        now = self.clock()
        locked_until = float(data.get("locked_until", 0))
        if now < locked_until:
            # min(): a clock set back must not turn a 30 s lockout into days
            remaining = min(int(locked_until - now) + 1, MAXIMUM_LOCKOUT_SECONDS)
            return VerifyResult(unlocked=False, locked_for_seconds=remaining)

        salt = bytes.fromhex(data["salt"])
        expected = bytes.fromhex(data["hash"])
        attempt = hash_password(password, salt, int(data["iterations"]))
        if hmac.compare_digest(attempt, expected):
            updated = data | {"failed_attempts": 0, "locked_until": 0}
            if int(data["iterations"]) < ITERATIONS:
                updated |= self._hashed(password)  # upgrade an older, weaker hash
            self._write(updated)
            return VerifyResult(unlocked=True)

        failed_attempts = int(data.get("failed_attempts", 0)) + 1
        data["failed_attempts"] = failed_attempts
        if failed_attempts >= FREE_ATTEMPTS:
            lockout = min(FIRST_LOCKOUT_SECONDS * 2 ** (failed_attempts - FREE_ATTEMPTS), MAXIMUM_LOCKOUT_SECONDS)
            data["locked_until"] = now + lockout
            self._write(data)
            return VerifyResult(unlocked=False, locked_for_seconds=lockout)
        self._write(data)
        return VerifyResult(unlocked=False, attempts_before_lockout=FREE_ATTEMPTS - failed_attempts)

    def _hashed(self, password: str) -> dict:
        salt = os.urandom(16)
        return {
            "algorithm": ALGORITHM,
            "salt": salt.hex(),
            "hash": hash_password(password, salt, ITERATIONS).hex(),
            "iterations": ITERATIONS,
        }

    def _read(self) -> dict:
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
            bytes.fromhex(data["salt"])
            bytes.fromhex(data["hash"])
            iterations = int(data["iterations"])
        except (OSError, ValueError, KeyError, TypeError) as error:
            raise AuthFileError(f"Fichier de mot de passe illisible : {self.path}") from error
        if iterations < LEGACY_MINIMUM_ITERATIONS:
            raise AuthFileError(f"Fichier de mot de passe invalide : {self.path}")
        return data

    def _write(self, data: dict) -> None:
        temporary = self.path.with_suffix(".tmp")
        temporary.write_text(json.dumps(data, indent=2), encoding="utf-8")
        if os.name == "posix":
            temporary.chmod(0o600)  # readable by its owner only
        os.replace(temporary, self.path)
