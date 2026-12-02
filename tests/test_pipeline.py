"""Grid fitting and the settings-driven pipeline."""

from dataclasses import replace

import numpy as np
import pytest

from pixel2glyph.core.character_mapper import CharsetError
from pixel2glyph.core.pipeline import render_image
from pixel2glyph.core.renderer import GlyphFrame, fit_grid
from pixel2glyph.core.settings import PRESETS, RenderSettings, SettingsError


def test_fit_grid_stays_inside_the_box_and_keeps_aspect() -> None:
    rng = np.random.default_rng(0)
    for _ in range(300):
        width, height = (int(v) for v in rng.integers(1, 4000, size=2))
        max_cols, max_rows = (int(v) for v in rng.integers(1, 700, size=2))
        aspect = float(rng.uniform(0.3, 0.8))
        cols, rows = fit_grid(width, height, max_cols, max_rows, aspect)
        assert 1 <= cols <= max_cols and 1 <= rows <= max_rows
        if cols > 3 and rows > 3 and width / height < 50 and height / width < 50:
            shown = cols * aspect / rows  # displayed width / height of the grid
            assert abs(shown / (width / height) - 1) < 0.4


def test_fit_grid_known_cases() -> None:
    assert fit_grid(1920, 1080, 160, 90, 0.5) == (160, 45)
    assert fit_grid(100, 200, 80, 45, 0.5) == (45, 45)  # portrait: height limits the grid
    assert fit_grid(1920, 1080, 80, 45, 0.5) == (80, 22)


def test_presets_cap_the_grid() -> None:
    image = np.zeros((1080, 1920, 3), dtype=np.uint8)
    for name, (max_cols, max_rows) in PRESETS.items():
        frame = render_image(image, replace(RenderSettings(), resolution=name), 0.5)
        assert frame.cols <= max_cols and frame.rows <= max_rows
        assert frame.cols == max_cols  # a wide image fills the width


def test_custom_grid_is_used() -> None:
    image = np.zeros((100, 100, 3), dtype=np.uint8)
    settings = RenderSettings(resolution="custom", custom_cols=30, custom_rows=40)
    frame = render_image(image, settings, 0.5)
    assert (frame.cols, frame.rows) == (30, 15)


def test_oversized_custom_grid_is_rejected() -> None:
    settings = RenderSettings(resolution="custom", custom_cols=900, custom_rows=900)
    with pytest.raises(SettingsError):
        render_image(np.zeros((10, 10, 3), dtype=np.uint8), settings, 0.5)


def test_charset_choice_reaches_the_frame() -> None:
    image = np.zeros((10, 10, 3), dtype=np.uint8)
    assert render_image(image, replace(RenderSettings(), charset="binary"), 0.5).glyphs == "01"
    custom = replace(RenderSettings(), charset="custom", custom_charset="@ .")
    assert render_image(image, custom, 0.5).glyphs == " .@"
    with pytest.raises(CharsetError):
        render_image(image, replace(custom, custom_charset=""), 0.5)


def noisy() -> np.ndarray:
    return np.random.default_rng(7).integers(0, 256, size=(30, 40, 3), dtype=np.uint8)


def same(a: GlyphFrame, b: GlyphFrame) -> bool:
    return (
        a.glyphs == b.glyphs
        and a.background == b.background
        and a.chars.shape == b.chars.shape
        and bool((a.chars == b.chars).all())
        and bool((a.colors == b.colors).all())
    )


BASE = RenderSettings(resolution="custom", custom_cols=40, custom_rows=15)
CASES = [
    {"output_mode": "mono"},
    {"resolution": "smol"},
    {"custom_cols": 30},
    {"custom_rows": 10},
    {"charset": "blocks"},
    {"charset": "binary"},
    {"charset": "custom", "custom_charset": "@."},
    {"brightness": 0.3},
    {"contrast": 2.0},
    {"gamma": 2.0},
    {"saturation": 0.0},
    {"sharpness": 2.0},
    {"invert_brightness": True},
    {"invert_colors": True},
    {"background": "#102030"},
    {"color_depth": "256"},
    {"color_depth": "16"},
    {"color_sampling": "dominant"},
    {"color_sampling": "center"},
    {"dithering": "ordered"},
    {"dithering": "floyd_steinberg"},
]


def test_each_setting_alone_changes_the_output() -> None:
    image = noisy()
    reference = render_image(image, BASE, 0.5)
    for change in CASES:
        frame = render_image(image, replace(BASE, **change), 0.5)
        assert not same(reference, frame), f"{change} had no effect"


def test_monochrome_foreground_changes_the_output() -> None:
    image = noisy()
    mono = replace(BASE, output_mode="mono")
    other = replace(mono, foreground="#ff00ff")
    assert not same(render_image(image, mono, 0.5), render_image(image, other, 0.5))


def test_neutral_settings_leave_luminance_unchanged() -> None:
    image = noisy()
    plain = render_image(image, BASE, 0.5)
    neutral = render_image(image, replace(BASE, gamma=1.0, contrast=1.0, brightness=0.0), 0.5)
    assert same(plain, neutral)


def test_reduced_palettes_only_use_palette_colors() -> None:
    from pixel2glyph.core.color import PALETTE_16, PALETTE_256

    image = noisy()
    for depth, palette in (("16", PALETTE_16), ("256", PALETTE_256)):
        allowed = {tuple(int(v) for v in c) for c in palette}
        for dithering in ("none", "ordered", "floyd_steinberg"):
            frame = render_image(image, replace(BASE, color_depth=depth, dithering=dithering), 0.5)
            used = {tuple(int(v) for v in c) for c in frame.colors.reshape(-1, 3)}
            assert used <= allowed, (depth, dithering)


def test_invert_brightness_reverses_density_but_not_colors() -> None:
    image = noisy()
    normal = render_image(image, BASE, 0.5)
    inverted = render_image(image, replace(BASE, invert_brightness=True), 0.5)
    assert (inverted.chars == len(normal.glyphs) - 1 - normal.chars).all()
    assert (inverted.colors == normal.colors).all()


def test_invert_colors_negates_colors() -> None:
    image = noisy()
    normal = render_image(image, BASE, 0.5)
    negative = render_image(image, replace(BASE, invert_colors=True), 0.5)
    assert (negative.colors == 255 - normal.colors).all()
