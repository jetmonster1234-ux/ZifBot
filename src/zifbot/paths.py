"""Where ZifBot keeps its files: per-user folders, never next to the code."""

import os
from pathlib import Path

from platformdirs import PlatformDirs

# roaming=True keeps %APPDATA%\ZifBot on Windows, where auth.json already lived.
_PLATFORM_DIRS = PlatformDirs("ZifBot", appauthor=False, roaming=True)

# Set ZIFBOT_HOME to keep every file in one folder (tests, portable installs).
HOME_OVERRIDE_VARIABLE = "ZIFBOT_HOME"

# Root of a source checkout, where versions up to 0.1 kept config.json and .env.
LEGACY_ROOT = Path(__file__).resolve().parents[2]


def _ensure(path: Path) -> Path:
    path.mkdir(parents=True, exist_ok=True)
    return path


def _override(subfolder: str) -> Path | None:
    home = os.environ.get(HOME_OVERRIDE_VARIABLE)
    return Path(home) / subfolder if home else None


def config_dir() -> Path:
    return _ensure(_override("config") or _PLATFORM_DIRS.user_config_path)


def data_dir() -> Path:
    return _ensure(_override("data") or _PLATFORM_DIRS.user_data_path)


def log_dir() -> Path:
    return _ensure(_override("log") or _PLATFORM_DIRS.user_log_path)
