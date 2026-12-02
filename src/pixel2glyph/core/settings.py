"""Render settings: the single source of truth for how a frame is converted.

Pure data and validation, no Qt. Colors are stored as ``#rrggbb`` strings so
the settings serialize to JSON unchanged.
"""

from __future__ import annotations

import logging
import re
from collections.abc import Mapping
from dataclasses import dataclass, fields
from enum import StrEnum
from typing import Any

from pixel2glyph.core.character_mapper import CharsetName

log = logging.getLogger(__name__)

RGB = tuple[int, int, int]


class SettingsError(ValueError):
    """Raised with a user-readable message for settings that cannot be used."""


class OutputMode(StrEnum):
    """How glyph colors are chosen."""

    COLOR = "color"
    MONO = "mono"


class ColorDepth(StrEnum):
    """Size of the color palette used for glyph colors."""

    TRUECOLOR = "truecolor"
    PALETTE_256 = "256"
    PALETTE_16 = "16"


class Sampling(StrEnum):
    """How one color is picked for each character cell."""

    AVERAGE = "average"
    DOMINANT = "dominant"
    CENTER = "center"


class Dithering(StrEnum):
    """Error-spreading method used when levels or colors are reduced."""

    NONE = "none"
    ORDERED = "ordered"
    FLOYD_STEINBERG = "floyd_steinberg"


#: Character-grid presets: the largest grid (columns, rows) for each name.
PRESETS: dict[str, tuple[int, int]] = {
    "smol": (80, 45),
    "normie": (160, 90),
    "big_ass": (320, 180),
    "4k": (640, 360),
}
CUSTOM_RESOLUTION = "custom"
FPS_CHOICES = ("15", "30", "60", "native")
MAX_DIMENSION = 1000
MAX_CELLS = 640 * 360  # the largest preset; custom grids may not exceed it
MAX_CUSTOM_CHARSET = 256

_HEX = re.compile(r"#[0-9a-fA-F]{6}")

_CHOICES: dict[str, tuple[str, ...]] = {
    "output_mode": tuple(m.value for m in OutputMode),
    "resolution": (*PRESETS, CUSTOM_RESOLUTION),
    "fps": FPS_CHOICES,
    "charset": tuple(m.value for m in CharsetName),
    "color_depth": tuple(m.value for m in ColorDepth),
    "color_sampling": tuple(m.value for m in Sampling),
    "dithering": tuple(m.value for m in Dithering),
}
_RANGES: dict[str, tuple[float, float]] = {
    "brightness": (-1.0, 1.0),  # added to every channel, as a fraction of full range
    "contrast": (0.0, 3.0),  # 1.0 = unchanged; pivots on mid gray
    "gamma": (0.1, 4.0),  # 1.0 = unchanged; above 1 brightens midtones
    "saturation": (0.0, 3.0),  # 0 = gray, 1.0 = unchanged
    "sharpness": (0.0, 3.0),  # 0 = soft, 1.0 = unchanged
}


@dataclass(frozen=True)
class RenderSettings:
    """Everything that decides how an image becomes glyphs.

    ``resolution`` names the largest character grid; the real grid keeps the
    image aspect (see ``fit_grid``). ``fps`` is stored here and used by playback.
    """

    output_mode: str = OutputMode.COLOR.value
    resolution: str = "normie"
    custom_cols: int = 160
    custom_rows: int = 90
    fps: str = "30"
    charset: str = CharsetName.EXTENDED.value
    custom_charset: str = ""
    brightness: float = 0.0
    contrast: float = 1.0
    gamma: float = 1.0
    saturation: float = 1.0
    sharpness: float = 1.0
    invert_brightness: bool = False
    invert_colors: bool = False
    foreground: str = "#4ade80"
    background: str = "#000000"
    color_depth: str = ColorDepth.TRUECOLOR.value
    color_sampling: str = Sampling.AVERAGE.value
    dithering: str = Dithering.NONE.value

    def grid_box(self) -> tuple[int, int]:
        """Return the largest (columns, rows) grid these settings allow."""
        if self.resolution == CUSTOM_RESOLUTION:
            return self.custom_cols, self.custom_rows
        return PRESETS[self.resolution]

    @property
    def foreground_rgb(self) -> RGB:
        """Monochrome foreground color."""
        return parse_hex(self.foreground)

    @property
    def background_rgb(self) -> RGB:
        """Background color."""
        return parse_hex(self.background)

    def validate(self) -> None:
        """Raise SettingsError (with a readable message) if anything is unusable."""
        for field in fields(self):
            problem = _problem(field.name, getattr(self, field.name))
            if problem:
                raise SettingsError(f"{field.name}: {problem}")
        if self.resolution == CUSTOM_RESOLUTION:
            validate_grid(self.custom_cols, self.custom_rows)

    @classmethod
    def from_mapping(cls, raw: Mapping[str, Any]) -> RenderSettings:
        """Build settings from parsed JSON, using defaults for bad or missing values."""
        values: dict[str, Any] = {}
        for field in fields(cls):
            if field.name not in raw:
                continue
            value = raw[field.name]
            problem = _problem(field.name, value)
            if problem:
                log.warning("Ignoring render setting %r=%r: %s", field.name, value, problem)
            elif isinstance(_DEFAULTS_BY_NAME[field.name], float):
                values[field.name] = float(value)
            else:
                values[field.name] = value
        try:
            validate_grid(
                values.get("custom_cols", cls.custom_cols),
                values.get("custom_rows", cls.custom_rows),
            )
        except SettingsError as exc:
            log.warning("Ignoring stored custom grid: %s", exc)
            values.pop("custom_cols", None)
            values.pop("custom_rows", None)
        return cls(**values)


_DEFAULTS_BY_NAME: dict[str, Any] = {f.name: getattr(RenderSettings(), f.name) for f in fields(RenderSettings)}


def validate_grid(cols: int, rows: int) -> None:
    """Raise SettingsError if a custom character grid is too large or too small."""
    if not (1 <= cols <= MAX_DIMENSION and 1 <= rows <= MAX_DIMENSION):
        raise SettingsError(f"Grid sides must be between 1 and {MAX_DIMENSION}.")
    if cols * rows > MAX_CELLS:
        raise SettingsError(
            f"A {cols} x {rows} grid has {cols * rows:,} characters; "
            f"the limit is {MAX_CELLS:,}."
        )


def parse_hex(value: str) -> RGB:
    """Parse ``#rrggbb`` into an RGB tuple."""
    if not _HEX.fullmatch(value):
        raise SettingsError(f"{value!r} is not a color like #rrggbb.")
    return int(value[1:3], 16), int(value[3:5], 16), int(value[5:7], 16)


def to_hex(color: RGB) -> str:
    """Format an RGB tuple as ``#rrggbb``."""
    return "#{:02x}{:02x}{:02x}".format(*color)


def _problem(name: str, value: object) -> str | None:
    """Return why ``value`` is not allowed for setting ``name``, or None."""
    default = _DEFAULTS_BY_NAME[name]
    if isinstance(default, bool):
        ok = type(value) is bool
    elif isinstance(default, float):
        ok = type(value) in (int, float)
    elif isinstance(default, int):
        ok = type(value) is int
    else:
        ok = type(value) is str
    if not ok:
        return f"expected {type(default).__name__}"
    if name in _CHOICES and value not in _CHOICES[name]:
        return f"must be one of {', '.join(_CHOICES[name])}"
    if name in _RANGES:
        low, high = _RANGES[name]
        if not low <= value <= high:  # type: ignore[operator]
            return f"must be between {low} and {high}"
    if name in ("foreground", "background") and not _HEX.fullmatch(str(value)):
        return "must look like #rrggbb"
    if name in ("custom_cols", "custom_rows") and not 1 <= value <= MAX_DIMENSION:  # type: ignore[operator]
        return f"must be between 1 and {MAX_DIMENSION}"
    if name == "custom_charset" and len(str(value)) > MAX_CUSTOM_CHARSET:
        return f"at most {MAX_CUSTOM_CHARSET} characters"
    return None
