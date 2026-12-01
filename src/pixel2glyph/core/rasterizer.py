"""Turn a GlyphFrame into pixels, given pre-rendered glyph bitmaps. No Qt."""

from __future__ import annotations

import numpy as np

from pixel2glyph.core.renderer import GlyphFrame


def rasterize(frame: GlyphFrame, atlas: np.ndarray) -> np.ndarray:
    """Return an RGB image (height, width, 3) uint8 of ``frame``.

    ``atlas`` has shape (len(frame.glyphs), cell_height, cell_width) and holds
    glyph coverage (0 = background, 255 = full foreground), indexed in the same
    order as ``frame.glyphs``. Each pixel blends the cell foreground over the
    frame background by that coverage.
    """
    if atlas.ndim != 3 or atlas.dtype != np.uint8:
        raise ValueError("atlas must be a uint8 array of shape (glyphs, height, width)")
    if atlas.shape[0] != len(frame.glyphs):
        raise ValueError(
            f"atlas has {atlas.shape[0]} glyphs but the frame uses {len(frame.glyphs)}"
        )
    rows, cols = frame.chars.shape
    _, cell_h, cell_w = atlas.shape

    alpha = atlas[frame.chars].transpose(0, 2, 1, 3)[..., None].astype(np.int32)
    fg = frame.colors[:, None, :, None, :].astype(np.int32)
    bg = np.array(frame.background, dtype=np.int32)
    out = (bg * (255 - alpha) + fg * alpha + 127) // 255  # (rows, cell_h, cols, cell_w, 3)
    return np.ascontiguousarray(out.reshape(rows * cell_h, cols * cell_w, 3), dtype=np.uint8)
