"""Settings-driven conversion of one image to a GlyphFrame. Qt-free entry point."""

from __future__ import annotations

import numpy as np

from pixel2glyph.core.character_mapper import get_glyphs
from pixel2glyph.core.renderer import GlyphFrame, fit_grid, render
from pixel2glyph.core.settings import RenderSettings


def render_image(
    image: np.ndarray,
    settings: RenderSettings,
    cell_aspect: float,
    scale: float = 1.0,
    glyphs: str | None = None,
) -> GlyphFrame:
    """Convert ``image`` using ``settings``.

    The grid is the largest one inside the settings' resolution box that keeps
    the image undistorted for characters of width/height ``cell_aspect``.
    ``scale`` (below 1.0) shrinks that box, for adaptive resolution. ``glyphs``
    lets a caller that converts many frames resolve the character set once.
    Raises SettingsError for invalid settings and CharsetError for an unusable
    custom character set.
    """
    settings.validate()
    height, width = image.shape[:2]
    max_cols, max_rows = settings.grid_box()
    if scale < 1.0:
        max_cols = max(1, round(max_cols * scale))
        max_rows = max(1, round(max_rows * scale))
    cols, rows = fit_grid(width, height, max_cols, max_rows, cell_aspect)
    if glyphs is None:
        glyphs = get_glyphs(settings.charset, settings.custom_charset)
    return render(image, cols, rows, glyphs, settings)
