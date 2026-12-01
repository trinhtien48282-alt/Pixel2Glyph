"""Image to glyph conversion. Pure NumPy and Pillow; never imports Qt."""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum

import numpy as np
from PIL import Image

RGB = tuple[int, int, int]


class OutputMode(StrEnum):
    """How glyph colors are chosen."""

    COLOR = "color"
    MONO = "mono"


@dataclass(frozen=True, eq=False)
class GlyphFrame:
    """One converted frame.

    ``chars`` holds per-cell indices into ``glyphs`` (lightest first),
    ``colors`` the per-cell foreground RGB. ``colors`` may be a read-only view.
    """

    chars: np.ndarray  # (rows, cols) uint16
    colors: np.ndarray  # (rows, cols, 3) uint8
    glyphs: str
    background: RGB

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


def render(
    image: np.ndarray,
    cols: int,
    rows: int,
    glyphs: str,
    *,
    mode: OutputMode = OutputMode.COLOR,
    foreground: RGB = (255, 255, 255),
    background: RGB = (0, 0, 0),
) -> GlyphFrame:
    """Convert an RGB image to a grid of ``rows`` x ``cols`` glyphs.

    ``image`` is a uint8 array of shape (height, width, 3). ``glyphs`` runs
    lightest to densest (see character_mapper). Each cell averages the source
    pixels it covers. In COLOR mode every cell keeps that average color; in
    MONO mode all cells use ``foreground``.
    """
    _check_image(image)
    if cols < 1 or rows < 1:
        raise ValueError("cols and rows must be at least 1")
    if not glyphs:
        raise ValueError("glyphs must not be empty")
    _check_rgb("foreground", foreground)
    _check_rgb("background", background)

    small = np.array(Image.fromarray(image).resize((cols, rows), Image.Resampling.BOX))
    r, g, b = (small[..., i].astype(np.uint16) for i in range(3))
    luma = (54 * r + 183 * g + 19 * b) >> 8  # weights sum to 256, max 255

    count = len(glyphs)
    lut = np.minimum(np.arange(256) * count // 256, count - 1).astype(np.uint16)
    chars = lut[luma]

    if mode is OutputMode.COLOR:
        colors = small
    else:
        colors = np.broadcast_to(np.array(foreground, dtype=np.uint8), (rows, cols, 3))
    return GlyphFrame(chars=chars, colors=colors, glyphs=glyphs, background=background)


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


def _check_rgb(name: str, value: RGB) -> None:
    if len(value) != 3 or not all(isinstance(v, int) and 0 <= v <= 255 for v in value):
        raise ValueError(f"{name} must be three integers in 0..255, got {value!r}")
