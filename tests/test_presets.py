"""Built-in presets: each produces the settings in its definition and renders."""

from __future__ import annotations

from dataclasses import replace

import numpy as np
import pytest

from pixel2glyph.core.pipeline import render_image
from pixel2glyph.core.presets import KEEP, PRESETS, apply_preset
from pixel2glyph.core.settings import PRESETS as GRIDS
from pixel2glyph.core.settings import RenderSettings, SettingsError, parse_hex

CELL_ASPECT = 0.5


def _image() -> np.ndarray:
    x = np.linspace(0, 255, 64, dtype=np.uint8)
    return np.stack([np.tile(x, (36, 1))] * 3, axis=-1)


def test_has_expected_keys() -> None:
    assert list(PRESETS) == [
        "default", "matrix", "amber", "inverted", "binary", "blocks", "high_contrast", "potato",
    ]


@pytest.mark.parametrize("key", PRESETS)
def test_every_preset_is_valid_and_renders(key: str) -> None:
    settings = apply_preset(RenderSettings(), key)
    frame = render_image(_image(), settings, CELL_ASPECT)
    assert frame.cols >= 1 and frame.rows >= 1


@pytest.mark.parametrize("key", [k for k in PRESETS if k != "default"])
def test_non_default_presets_change_output(key: str) -> None:
    image = _image()
    base = render_image(image, apply_preset(RenderSettings(), "default"), CELL_ASPECT)
    other = render_image(image, apply_preset(RenderSettings(), key), CELL_ASPECT)
    same = (
        other.glyphs == base.glyphs
        and other.background == base.background
        and other.chars.shape == base.chars.shape
        and np.array_equal(other.chars, base.chars)
        and np.array_equal(other.colors, base.colors)
    )
    assert not same


def test_default_equals_default_settings_for_kept_fields() -> None:
    assert apply_preset(RenderSettings(), "default") == RenderSettings()


def test_result_ignores_previous_look() -> None:
    messy = replace(RenderSettings(), brightness=0.5, gamma=2.0, charset="blocks", invert_colors=True)
    assert apply_preset(messy, "binary") == apply_preset(RenderSettings(), "binary")


def test_keeps_resolution_and_fps() -> None:
    current = replace(RenderSettings(), resolution="big_ass", fps="60")
    result = apply_preset(current, "matrix")
    assert (result.resolution, result.fps) == ("big_ass", "60")
    assert all(getattr(result, name) == getattr(current, name) for name in KEEP)


def test_potato_grid_is_tiny() -> None:
    result = apply_preset(replace(RenderSettings(), resolution="4k"), "potato")
    cols, rows = result.grid_box()
    assert cols <= 80 and rows <= 45
    assert (cols, rows) < GRIDS["smol"]


def test_matrix_is_green_on_dark() -> None:
    result = apply_preset(RenderSettings(), "matrix")
    r, g, b = parse_hex(result.foreground)
    assert result.output_mode == "mono"
    assert g > 2 * max(r, b)
    assert sum(parse_hex(result.background)) < 60


def test_amber_is_amber_mono() -> None:
    result = apply_preset(RenderSettings(), "amber")
    r, g, b = parse_hex(result.foreground)
    assert result.output_mode == "mono"
    assert r > g > b


def test_charset_presets() -> None:
    assert apply_preset(RenderSettings(), "binary").charset == "binary"
    assert apply_preset(RenderSettings(), "blocks").charset == "blocks"


def test_unknown_key_raises() -> None:
    with pytest.raises(SettingsError):
        apply_preset(RenderSettings(), "nope")
