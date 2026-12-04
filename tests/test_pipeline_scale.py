"""render_image: adaptive scale and precomputed glyphs."""

import numpy as np
import pytest

from pixel2glyph.core.character_mapper import get_glyphs
from pixel2glyph.core.pipeline import render_image
from pixel2glyph.core.settings import RenderSettings

IMAGE = np.random.default_rng(1).integers(0, 256, size=(108, 192, 3), dtype=np.uint8)
CELL = 0.5


def test_full_scale_fills_the_resolution_box_width():
    frame = render_image(IMAGE, RenderSettings(resolution="normie"), CELL)
    assert frame.cols == 160


def test_scale_shrinks_the_grid_and_keeps_the_aspect():
    settings = RenderSettings(resolution="normie")
    full = render_image(IMAGE, settings, CELL)
    half = render_image(IMAGE, settings, CELL, scale=0.5)
    assert half.cols == 80
    assert half.cols < full.cols and half.rows < full.rows
    assert half.rows == pytest.approx(full.rows / 2, abs=1)


def test_scale_never_makes_an_empty_grid():
    frame = render_image(IMAGE, RenderSettings(resolution="smol"), CELL, scale=0.001)
    assert frame.cols >= 1 and frame.rows >= 1


def test_scale_of_one_or_more_changes_nothing():
    settings = RenderSettings(resolution="smol")
    base = render_image(IMAGE, settings, CELL)
    assert render_image(IMAGE, settings, CELL, scale=1.0).cols == base.cols
    assert render_image(IMAGE, settings, CELL, scale=2.0).cols == base.cols


def test_precomputed_glyphs_match_the_settings_glyphs():
    settings = RenderSettings(resolution="smol", charset="standard")
    glyphs = get_glyphs(settings.charset, settings.custom_charset)
    a = render_image(IMAGE, settings, CELL)
    b = render_image(IMAGE, settings, CELL, glyphs=glyphs)
    assert a.glyphs == b.glyphs == glyphs
    assert np.array_equal(a.chars, b.chars)
