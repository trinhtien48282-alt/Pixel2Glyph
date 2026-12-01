"""Platform-specific locations for settings and logs."""

from __future__ import annotations

import os
import sys
from pathlib import Path

APP_NAME = "Pixel2Glyph"
_DIR_NAME = "pixel2glyph"


def _env_path(var: str, fallback: Path) -> Path:
    """Return the path in environment variable ``var`` if absolute, else ``fallback``."""
    value = os.environ.get(var, "")
    if value and Path(value).is_absolute():
        return Path(value)
    return fallback


def config_dir() -> Path:
    """Return the directory that holds the settings file."""
    if sys.platform == "win32":
        return _env_path("APPDATA", Path.home() / "AppData" / "Roaming") / APP_NAME
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Application Support" / APP_NAME
    return _env_path("XDG_CONFIG_HOME", Path.home() / ".config") / _DIR_NAME


def log_dir() -> Path:
    """Return the directory that holds log files."""
    if sys.platform == "win32":
        local = _env_path("LOCALAPPDATA", Path.home() / "AppData" / "Local")
        return local / APP_NAME / "logs"
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Logs" / APP_NAME
    return _env_path("XDG_STATE_HOME", Path.home() / ".local" / "state") / _DIR_NAME / "logs"
