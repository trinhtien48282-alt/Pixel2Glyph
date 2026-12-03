"""Image to glyph conversion. Pure NumPy and Pillow; never imports Qt."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from pixel2glyph.core.adjust import adjust
from pixel2glyph.core.color import palette_for, sample_cells
from pixel2glyph.core.dither import dither_levels, dither_palette
from pixel2glyph.core.settings import OutputMode, RenderSettings, RGB

__all__ = ["GlyphFrame", "OutputMode", "aspect_rows", "fit_grid", "render"]


@dataclass(frozen=True, eq=False)
class GlyphFrame:
    """One converted frame.

    ``chars`` holds per-cell indices into ``glyphs`` (lightest first),
    ``colors`` the per-cell foreground RGB. ``colors`` may be a read-only view.
    ``source_aspect`` is the width / height of the source image; viewers draw the
    whole frame at exactly this aspect, whatever the character cell shape.
    """

    chars: np.ndarray  # (rows, cols) uint16
    colors: np.ndarray  # (rows, cols, 3) uint8
    glyphs: str
    background: RGB
    source_aspect: float | None = None

    @property
    def rows(self) -> int:
        """Number of character rows."""
        return int(self.chars.shape[0])

    @property
    def cols(self) -> int:
        """Number of character columns."""
        return int(self.chars.shape[1])

    def to_text(self) -> str:
        """Return the frame as plain text, one line per row, without colors."""
        table = np.array(list(self.glyphs))
        return "\n".join("".join(row) for row in table[self.chars])


def aspect_rows(width: int, height: int, cols: int, cell_aspect: float) -> int:
    """Return the row count that keeps an image undistorted.

    ``cell_aspect`` is character cell width divided by height (about 0.5 for
    most monospace fonts). The result is at least 1.
    """
    if width < 1 or height < 1 or cols < 1 or cell_aspect <= 0:
        raise ValueError("width, height, cols and cell_aspect must be positive")
    return max(1, round(cols * height / width * cell_aspect))


def fit_grid(
    width: int, height: int, max_cols: int, max_rows: int, cell_aspect: float
) -> tuple[int, int]:
    """Return the (cols, rows) grid inside the max box that keeps the image undistorted."""
    if max_cols < 1 or max_rows < 1:
        raise ValueError("max_cols and max_rows must be at least 1")
    rows = aspect_rows(width, height, max_cols, cell_aspect)
    if rows <= max_rows:
        return max_cols, rows
    cols = round(max_rows * width / (height * cell_aspect))
    return max(1, min(max_cols, cols)), max_rows


def render(
    image: np.ndarray,
    cols: int,
    rows: int,
    glyphs: str,
    settings: RenderSettings | None = None,
) -> GlyphFrame:
    """Convert an RGB image to a grid of ``rows`` x ``cols`` glyphs.

    ``image`` is a uint8 array of shape (height, width, 3). ``glyphs`` runs
    lightest to densest (see character_mapper). Steps: sample one color per
    cell, apply adjustments, optionally invert colors, map luminance to glyph
    indices (optionally dithered and inverted), then pick the cell colors
    (source colors reduced to the chosen palette, or the monochrome foreground).
    """
    settings = settings or RenderSettings()
    settings.validate()
    _check_image(image)
    if cols < 1 or rows < 1:
        raise ValueError("cols and rows must be at least 1")
    if not glyphs:
        raise ValueError("glyphs must not be empty")

    small = adjust(sample_cells(image, cols, rows, settings.color_sampling), settings)
    if settings.invert_colors:
        small = 255 - small
    r, g, b = (small[..., i].astype(np.uint16) for i in range(3))
    luma = (54 * r + 183 * g + 19 * b) >> 8  # weights sum to 256, max 255

    chars = dither_levels(luma, len(glyphs), settings.dithering)
    if settings.invert_brightness:
        chars = (len(glyphs) - 1) - chars

    if settings.output_mode == OutputMode.MONO:
        colors = np.broadcast_to(np.array(settings.foreground_rgb, dtype=np.uint8), (rows, cols, 3))
    else:
        palette = palette_for(settings.color_depth)
        colors = small if palette is None else dither_palette(small, palette, settings.dithering)
    return GlyphFrame(
        chars=chars,
        colors=colors,
        glyphs=glyphs,
        background=settings.background_rgb,
        source_aspect=image.shape[1] / image.shape[0],
    )


def _check_image(image: np.ndarray) -> None:
    if (
        not isinstance(image, np.ndarray)
        or image.dtype != np.uint8
        or image.ndim != 3
        or image.shape[2] != 3
        or image.shape[0] < 1
        or image.shape[1] < 1
    ):
        raise ValueError("image must be a non-empty uint8 array of shape (height, width, 3)")
