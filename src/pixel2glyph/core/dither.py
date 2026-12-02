"""Ordered and Floyd-Steinberg dithering for glyph levels and palette colors.

Floyd-Steinberg is serial (each cell depends on its neighbours' error), so it
runs in plain Python loops. It is meant for grids up to a few tens of thousands
of cells and is much slower than ordered dithering.
"""

from __future__ import annotations

import numpy as np

from pixel2glyph.core.color import nearest_palette
from pixel2glyph.core.settings import Dithering

_PALETTE_SPREAD = {16: 128.0, 256: 51.0}  # ordered-dither amplitude by palette size


def _bayer(size: int) -> np.ndarray:
    matrix = np.array([[0]])
    while matrix.shape[0] < size:
        matrix = np.block([[4 * matrix, 4 * matrix + 2], [4 * matrix + 3, 4 * matrix + 1]])
    return matrix


_BAYER_8 = (_bayer(8) + 0.5) / 64.0  # thresholds strictly inside (0, 1)


def _thresholds(rows: int, cols: int) -> np.ndarray:
    tiled = np.tile(_BAYER_8, (-(-rows // 8), -(-cols // 8)))
    return tiled[:rows, :cols]


def dither_levels(luma: np.ndarray, count: int, method: Dithering | str) -> np.ndarray:
    """Map luminance (0..255) to glyph indices 0..count-1, shape of ``luma``.

    With no dithering this is plain binning. Ordered and Floyd-Steinberg
    spread the rounding error so average brightness is preserved.
    """
    method = Dithering(method)
    if method is Dithering.NONE:
        lut = np.minimum(np.arange(256) * count // 256, count - 1).astype(np.uint16)
        return lut[luma]
    position = luma.astype(np.float64) * (count - 1) / 255.0
    if method is Dithering.ORDERED:
        index = np.floor(position + _thresholds(*luma.shape))
        return np.clip(index, 0, count - 1).astype(np.uint16)
    return _floyd_levels(position, count)


def dither_palette(rgb: np.ndarray, palette: np.ndarray, method: Dithering | str) -> np.ndarray:
    """Reduce ``rgb`` (rows, cols, 3) to colors of ``palette``, returned as uint8."""
    method = Dithering(method)
    if method is Dithering.NONE:
        return nearest_palette(rgb, palette)
    if method is Dithering.ORDERED:
        spread = _PALETTE_SPREAD.get(len(palette), 64.0)
        shift = (_thresholds(*rgb.shape[:2]) - 0.5)[..., None] * spread
        shifted = np.clip(np.rint(rgb + shift), 0, 255).astype(np.int32)
        return nearest_palette(shifted, palette)
    return _floyd_palette(rgb, palette)


def _floyd_levels(position: np.ndarray, count: int) -> np.ndarray:
    rows, cols = position.shape
    top = count - 1
    out = np.zeros((rows, cols), dtype=np.uint16)
    if top == 0:
        return out
    current = position[0].tolist()
    for y in range(rows):
        below = position[y + 1].tolist() if y + 1 < rows else [0.0] * cols
        line = [0] * cols
        for x in range(cols):
            old = current[x]
            new = min(int(old + 0.5), top) if old > 0.0 else 0
            line[x] = new
            error = old - new
            if x + 1 < cols:
                current[x + 1] += error * 0.4375
            if y + 1 < rows:
                if x > 0:
                    below[x - 1] += error * 0.1875
                below[x] += error * 0.3125
                if x + 1 < cols:
                    below[x + 1] += error * 0.0625
        out[y] = line
        current = below
    return out


def _floyd_palette(rgb: np.ndarray, palette: np.ndarray) -> np.ndarray:
    work = rgb.astype(np.float64)
    rows, cols, _ = work.shape
    table = palette.astype(np.float64)
    picked = np.empty((rows, cols), dtype=np.intp)
    for y in range(rows):
        for x in range(cols):
            pixel = work[y, x]
            index = int(((table - pixel) ** 2).sum(axis=1).argmin())
            picked[y, x] = index
            error = pixel - table[index]
            if x + 1 < cols:
                work[y, x + 1] += error * 0.4375
            if y + 1 < rows:
                if x > 0:
                    work[y + 1, x - 1] += error * 0.1875
                work[y + 1, x] += error * 0.3125
                if x + 1 < cols:
                    work[y + 1, x + 1] += error * 0.0625
    return palette[picked]
