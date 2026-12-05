"""Built-in render presets. A preset is a set of overrides on the default settings. No Qt.

Applying a preset starts from ``RenderSettings()`` so the result never depends on
what was set before. Only the fields in ``KEEP`` survive, because they describe
the viewing setup, not the look.
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from typing import Any

from pixel2glyph.core.settings import CUSTOM_RESOLUTION, RenderSettings, SettingsError

#: Settings a preset does not reset unless it sets them itself.
KEEP = ("resolution", "custom_cols", "custom_rows", "fps")


@dataclass(frozen=True)
class Preset:
    """A named look: ``overrides`` are RenderSettings field values."""

    label: str
    overrides: dict[str, Any]


PRESETS: dict[str, Preset] = {
    "default": Preset("Default ASCII", {}),
    "matrix": Preset(
        "Matrix Mode",
        {"output_mode": "mono", "foreground": "#00ff41", "background": "#010b02",
         "contrast": 1.2},
    ),
    "amber": Preset(
        "Retro Amber CRT",
        {"output_mode": "mono", "foreground": "#ffb000", "background": "#140c00",
         "contrast": 1.1},
    ),
    "inverted": Preset("Inverted", {"invert_colors": True}),
    "binary": Preset("Binary", {"charset": "binary"}),
    "blocks": Preset("Block Characters", {"charset": "blocks"}),
    "high_contrast": Preset(
        "High Contrast", {"contrast": 2.0, "saturation": 1.5, "sharpness": 1.5}
    ),
    "potato": Preset(
        "Potato Mode",
        {"resolution": CUSTOM_RESOLUTION, "custom_cols": 40, "custom_rows": 22,
         "color_depth": "16"},
    ),
}


def apply_preset(current: RenderSettings, key: str) -> RenderSettings:
    """Return the settings for preset ``key``, keeping the viewing fields of ``current``.

    Raises SettingsError for an unknown key or an invalid result.
    """
    try:
        preset = PRESETS[key]
    except KeyError:
        raise SettingsError(f"Unknown preset: {key!r}") from None
    kept = {name: getattr(current, name) for name in KEEP}
    result = replace(RenderSettings(), **{**kept, **preset.overrides})
    result.validate()
    return result
