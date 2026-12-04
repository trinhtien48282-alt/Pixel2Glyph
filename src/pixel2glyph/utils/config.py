"""Persistent application settings stored as JSON.

Recovery rules: a file that is not valid JSON or not a JSON object is moved to
``config.json.bak`` and defaults are used. A value with the wrong type or an
out-of-range render or performance setting falls back to its default. Unknown
keys are ignored. Startup never fails on bad settings.
"""

from __future__ import annotations

import json
import logging
import os
import tempfile
from dataclasses import asdict, dataclass, field, fields
from pathlib import Path
from typing import Any

from pixel2glyph.core.perf import PerformanceSettings
from pixel2glyph.core.settings import RenderSettings
from pixel2glyph.utils.platform import config_dir

log = logging.getLogger(__name__)

CONFIG_FILE_NAME = "config.json"
_NESTED = {"render": RenderSettings, "performance": PerformanceSettings}


@dataclass
class AppConfig:
    """Settings persisted between application runs."""

    window_x: int = 100
    window_y: int = 100
    window_width: int = 1100
    window_height: int = 700
    last_media_dir: str = ""
    render: RenderSettings = field(default_factory=RenderSettings)
    performance: PerformanceSettings = field(default_factory=PerformanceSettings)


def default_config_path() -> Path:
    """Return the platform path of the settings file."""
    return config_dir() / CONFIG_FILE_NAME


def load_config(path: Path) -> AppConfig:
    """Load settings from ``path``, recovering from invalid content."""
    if not path.exists():
        return AppConfig()
    try:
        raw: Any = json.loads(path.read_text(encoding="utf-8"))
    except OSError:
        log.exception("Cannot read settings file %s; using defaults", path)
        return AppConfig()
    except ValueError:  # JSONDecodeError and UnicodeDecodeError both subclass ValueError
        log.exception("Settings file %s is corrupt; moving it aside", path)
        _move_aside(path)
        return AppConfig()
    if not isinstance(raw, dict):
        log.error("Settings file %s is not a JSON object; moving it aside", path)
        _move_aside(path)
        return AppConfig()
    return _from_mapping(raw)


def save_config(config: AppConfig, path: Path) -> None:
    """Write settings atomically: temp file in the same directory, then rename.

    Raises OSError on failure. The previous file stays intact in that case.
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = json.dumps(asdict(config), indent=2)
    fd, tmp_name = tempfile.mkstemp(dir=path.parent, prefix=".config-", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(payload)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp_name, path)
    except BaseException:
        Path(tmp_name).unlink(missing_ok=True)
        raise


def _from_mapping(raw: dict[str, Any]) -> AppConfig:
    """Build settings from a parsed JSON object, defaulting bad or missing values."""
    defaults = AppConfig()
    values: dict[str, Any] = {}
    for item in fields(AppConfig):
        if item.name not in raw:
            continue
        value = raw[item.name]
        if item.name in _NESTED:
            if isinstance(value, dict):
                values[item.name] = _NESTED[item.name].from_mapping(value)
            else:
                log.warning("Invalid setting %r=%r; using defaults", item.name, value)
            continue
        expected = type(getattr(defaults, item.name))
        if type(value) is expected:
            values[item.name] = value
        else:
            log.warning("Invalid setting %r=%r; using default", item.name, value)
    return AppConfig(**values)


def _move_aside(path: Path) -> None:
    """Rename a corrupt settings file to ``<name>.bak``, replacing an older backup."""
    backup = path.with_name(path.name + ".bak")
    try:
        os.replace(path, backup)
    except OSError:
        log.exception("Could not back up corrupt settings file %s", path)
    else:
        log.warning("Corrupt settings moved to %s", backup)
