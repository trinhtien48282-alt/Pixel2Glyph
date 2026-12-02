"""Dithering: determinism, level preservation, palette membership."""

import numpy as np

from pixel2glyph.core.color import PALETTE_16, PALETTE_256
from pixel2glyph.core.dither import dither_levels, dither_palette

METHODS = ("none", "ordered", "floyd_steinberg")


def test_no_dithering_is_plain_binning() -> None:
    luma = np.arange(256, dtype=np.uint16).reshape(16, 16)
    out = dither_levels(luma, 10, "none")
    assert out.min() == 0 and out.max() == 9
    assert (np.diff(out.ravel().astype(int)) >= 0).all()


def test_flat_areas_dither_to_the_right_average_level() -> None:
    luma = np.full((40, 40), 100, dtype=np.uint16)
    target = 100 * 9 / 255
    for method in ("ordered", "floyd_steinberg"):
        out = dither_levels(luma, 10, method)
        assert abs(out.mean() - target) < 0.1, method
        assert set(np.unique(out)) <= {3, 4}, method


def test_exact_levels_are_not_disturbed() -> None:
    luma = np.zeros((16, 16), dtype=np.uint16)
    luma[:, 8:] = 255
    for method in METHODS:
        out = dither_levels(luma, 5, method)
        assert (out[:, :8] == 0).all() and (out[:, 8:] == 4).all(), method


def test_single_level_always_index_zero() -> None:
    luma = np.random.default_rng(0).integers(0, 256, size=(8, 8), dtype=np.uint16)
    for method in METHODS:
        assert (dither_levels(luma, 1, method) == 0).all()


def test_dithering_is_deterministic_and_changes_output() -> None:
    luma = np.random.default_rng(2).integers(0, 256, size=(24, 24), dtype=np.uint16)
    plain = dither_levels(luma, 6, "none")
    for method in ("ordered", "floyd_steinberg"):
        first = dither_levels(luma, 6, method)
        assert (first == dither_levels(luma, 6, method)).all()
        assert not (first == plain).all()
        assert first.min() >= 0 and first.max() <= 5


def test_palette_dithering_stays_inside_the_palette() -> None:
    rng = np.random.default_rng(3)
    rgb = rng.integers(0, 256, size=(12, 14, 3), dtype=np.uint8)
    for palette in (PALETTE_16, PALETTE_256):
        allowed = {tuple(int(v) for v in c) for c in palette}
        for method in METHODS:
            out = dither_palette(rgb, palette, method)
            assert out.shape == rgb.shape and out.dtype == np.uint8
            assert {tuple(int(v) for v in c) for c in out.reshape(-1, 3)} <= allowed, method


def test_palette_dithering_is_deterministic_and_differs_from_plain() -> None:
    rgb = np.full((16, 16, 3), 100, dtype=np.uint8)
    plain = dither_palette(rgb, PALETTE_16, "none")
    for method in ("ordered", "floyd_steinberg"):
        out = dither_palette(rgb, PALETTE_16, method)
        assert (out == dither_palette(rgb, PALETTE_16, method)).all()
        assert not (out == plain).all(), method
