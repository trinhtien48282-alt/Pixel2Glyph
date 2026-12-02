"""Palettes and color sampling."""

import numpy as np

from pixel2glyph.core.color import (
    PALETTE_16,
    PALETTE_256,
    nearest_palette,
    palette_for,
    sample_cells,
)


def as_set(colors: np.ndarray) -> set[tuple[int, ...]]:
    return {tuple(int(v) for v in c) for c in colors.reshape(-1, 3)}


def test_palette_shapes_and_membership() -> None:
    assert PALETTE_16.shape == (16, 3)
    assert PALETTE_256.shape == (256, 3)
    assert as_set(PALETTE_16) <= as_set(PALETTE_256)
    assert palette_for("truecolor") is None
    assert palette_for("16") is PALETTE_16
    assert palette_for("256") is PALETTE_256


def test_nearest_palette_returns_only_palette_colors() -> None:
    rng = np.random.default_rng(0)
    rgb = rng.integers(0, 256, size=(30, 40, 3), dtype=np.uint8)
    for palette in (PALETTE_16, PALETTE_256):
        out = nearest_palette(rgb, palette)
        assert out.shape == rgb.shape
        assert as_set(out) <= as_set(palette)


def test_palette_colors_map_to_themselves() -> None:
    out = nearest_palette(PALETTE_16.reshape(4, 4, 3), PALETTE_16)
    assert (out == PALETTE_16.reshape(4, 4, 3)).all()


def test_average_sampling_is_the_area_mean() -> None:
    image = np.zeros((2, 4, 3), dtype=np.uint8)
    image[:, 2:] = 200
    cells = sample_cells(image, 2, 1, "average")
    assert tuple(cells[0, 0]) == (0, 0, 0)
    assert tuple(cells[0, 1]) == (200, 200, 200)


def test_center_sampling_picks_the_middle_pixel() -> None:
    image = np.zeros((9, 9, 3), dtype=np.uint8)
    image[1, 1] = (255, 0, 0)  # centre of cell (0, 0) for a 3x3 grid
    image[4, 4] = (0, 255, 0)  # centre of cell (1, 1)
    cells = sample_cells(image, 3, 3, "center")
    assert tuple(cells[0, 0]) == (255, 0, 0)
    assert tuple(cells[1, 1]) == (0, 255, 0)
    assert cells.shape == (3, 3, 3)


def test_dominant_sampling_ignores_a_minority_color() -> None:
    image = np.zeros((8, 8, 3), dtype=np.uint8)
    image[:] = (200, 10, 10)
    image[:2, :2] = (10, 10, 200)  # 4 of the 16 pixels in cell (0, 0)
    dominant = sample_cells(image, 2, 2, "dominant")
    average = sample_cells(image, 2, 2, "average")
    assert tuple(dominant[0, 0]) == (200, 10, 10)
    assert tuple(average[0, 0]) != (200, 10, 10)
    assert dominant.shape == (2, 2, 3) and dominant.dtype == np.uint8


def test_sampling_shapes_for_odd_sizes() -> None:
    image = np.random.default_rng(1).integers(0, 256, size=(37, 53, 3), dtype=np.uint8)
    for method in ("average", "center", "dominant"):
        assert sample_cells(image, 7, 5, method).shape == (5, 7, 3)
