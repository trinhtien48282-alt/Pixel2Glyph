"""Rasterizer: layout and blending with a synthetic atlas."""

import numpy as np
import pytest

from pixel2glyph.core.rasterizer import rasterize
from pixel2glyph.core.renderer import GlyphFrame


def make_frame(chars: list[list[int]], colors: list[list[tuple[int, int, int]]]) -> GlyphFrame:
    return GlyphFrame(
        chars=np.array(chars, dtype=np.uint16),
        colors=np.array(colors, dtype=np.uint8),
        glyphs="ab",
        background=(1, 2, 3),
    )


def test_blank_and_full_glyphs_give_background_and_foreground() -> None:
    atlas = np.zeros((2, 3, 2), dtype=np.uint8)  # 2 glyphs, cell 2 wide x 3 high
    atlas[1] = 255
    frame = make_frame([[0, 1]], [[(10, 20, 30), (200, 100, 50)]])
    out = rasterize(frame, atlas)
    assert out.shape == (3, 4, 3)
    assert out.dtype == np.uint8
    assert (out[:, :2] == (1, 2, 3)).all()
    assert (out[:, 2:] == (200, 100, 50)).all()


def test_pixels_land_in_the_right_cell() -> None:
    atlas = np.zeros((2, 3, 2), dtype=np.uint8)
    atlas[1, 0, 0] = 255  # glyph 1: only its top-left pixel is inked
    frame = make_frame(
        [[1, 0], [0, 1]], [[(9, 9, 9), (9, 9, 9)], [(9, 9, 9), (7, 8, 6)]]
    )
    out = rasterize(frame, atlas)
    assert out.shape == (6, 4, 3)
    assert tuple(out[0, 0]) == (9, 9, 9)  # cell (0,0) top-left
    assert tuple(out[3 + 0, 2 + 0]) == (7, 8, 6)  # cell (1,1) top-left
    inked = {(0, 0), (3, 2)}
    for y in range(6):
        for x in range(4):
            if (y, x) not in inked:
                assert tuple(out[y, x]) == (1, 2, 3)


def test_half_coverage_blends_between_background_and_foreground() -> None:
    atlas = np.full((2, 1, 1), 128, dtype=np.uint8)
    frame = make_frame([[0]], [[(255, 255, 255)]])
    out = rasterize(frame, atlas)
    assert 1 < out[0, 0, 0] < 255
    assert out[0, 0, 0] == (1 * 127 + 255 * 128 + 127) // 255


def test_atlas_glyph_count_must_match() -> None:
    frame = make_frame([[0]], [[(0, 0, 0)]])
    with pytest.raises(ValueError):
        rasterize(frame, np.zeros((3, 2, 2), dtype=np.uint8))
