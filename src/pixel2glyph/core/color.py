"""Color palettes and per-cell color sampling. NumPy and Pillow only."""

from __future__ import annotations

import numpy as np
from PIL import Image

from pixel2glyph.core.settings import ColorDepth, Sampling

_CHUNK = 8192
_SUPER = 4  # dominant color looks at SUPER x SUPER samples per cell

_SYSTEM_16 = (
    (0, 0, 0), (128, 0, 0), (0, 128, 0), (128, 128, 0),
    (0, 0, 128), (128, 0, 128), (0, 128, 128), (192, 192, 192),
    (128, 128, 128), (255, 0, 0), (0, 255, 0), (255, 255, 0),
    (0, 0, 255), (255, 0, 255), (0, 255, 255), (255, 255, 255),
)
_CUBE_LEVELS = (0, 95, 135, 175, 215, 255)


def _build_256() -> np.ndarray:
    cube = [(r, g, b) for r in _CUBE_LEVELS for g in _CUBE_LEVELS for b in _CUBE_LEVELS]
    grays = [(8 + 10 * i,) * 3 for i in range(24)]
    table = np.array([*_SYSTEM_16, *cube, *grays], dtype=np.uint8)
    table.flags.writeable = False
    return table


#: The 16 standard terminal colors, shape (16, 3).
PALETTE_16 = np.array(_SYSTEM_16, dtype=np.uint8)
PALETTE_16.flags.writeable = False
#: The xterm 256-color table (16 system + 6x6x6 cube + 24 grays), shape (256, 3).
PALETTE_256 = _build_256()


def palette_for(depth: ColorDepth | str) -> np.ndarray | None:
    """Return the palette for ``depth``, or None for truecolor."""
    depth = ColorDepth(depth)
    if depth is ColorDepth.PALETTE_16:
        return PALETTE_16
    if depth is ColorDepth.PALETTE_256:
        return PALETTE_256
    return None


def nearest_palette(rgb: np.ndarray, palette: np.ndarray) -> np.ndarray:
    """Replace every color in ``rgb`` (..., 3) by the closest palette color.

    Distance is squared Euclidean RGB. Works in chunks to bound memory.
    """
    flat = rgb.reshape(-1, 3).astype(np.int32)
    table = palette.astype(np.int32)
    picked = np.empty(len(flat), dtype=np.intp)
    for start in range(0, len(flat), _CHUNK):
        block = flat[start : start + _CHUNK]
        distance = ((block[:, None, :] - table[None, :, :]) ** 2).sum(axis=2)
        picked[start : start + _CHUNK] = distance.argmin(axis=1)
    return palette[picked].reshape(rgb.shape)


def sample_cells(
    image: np.ndarray, cols: int, rows: int, method: Sampling | str = Sampling.AVERAGE
) -> np.ndarray:
    """Return one color per cell, shape (rows, cols, 3) uint8.

    ``average`` is the area mean of the source pixels in the cell, ``center``
    the pixel at the cell center, ``dominant`` the mean of the most common
    quantized color among 16 samples in the cell.
    """
    method = Sampling(method)
    height, width, _ = image.shape
    if method is Sampling.AVERAGE:
        return np.array(Image.fromarray(image).resize((cols, rows), Image.Resampling.BOX))
    if method is Sampling.CENTER:
        ys = np.minimum(((np.arange(rows) + 0.5) * height / rows).astype(int), height - 1)
        xs = np.minimum(((np.arange(cols) + 0.5) * width / cols).astype(int), width - 1)
        return image[ys[:, None], xs[None, :]]
    return _dominant(image, cols, rows)


def _dominant(image: np.ndarray, cols: int, rows: int) -> np.ndarray:
    fine = np.array(
        Image.fromarray(image).resize((cols * _SUPER, rows * _SUPER), Image.Resampling.BOX)
    )
    cells = (
        fine.reshape(rows, _SUPER, cols, _SUPER, 3)
        .transpose(0, 2, 1, 3, 4)
        .reshape(rows, cols, _SUPER * _SUPER, 3)
    )
    codes = (
        (cells[..., 0] >> 5).astype(np.int16) * 64
        + (cells[..., 1] >> 5).astype(np.int16) * 8
        + (cells[..., 2] >> 5).astype(np.int16)
    )  # 3 bits per channel, shape (rows, cols, samples)
    votes = (codes[..., :, None] == codes[..., None, :]).sum(axis=-1)
    winner = np.take_along_axis(codes, votes.argmax(axis=-1)[..., None], axis=-1)
    members = codes == winner  # samples that share the winning code
    total = (cells.astype(np.uint16) * members[..., None]).sum(axis=2)
    return (total // members.sum(axis=-1)[..., None]).astype(np.uint8)
