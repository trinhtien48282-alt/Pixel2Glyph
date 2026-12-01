"""Character sets ordered by visual density.

Every glyph string returned here runs from the lightest glyph (index 0) to the
densest. A brighter pixel therefore maps to a higher index, which is correct
for light glyphs on a dark background.
"""

from __future__ import annotations

from enum import StrEnum
from functools import lru_cache

import numpy as np
from PIL import Image, ImageDraw, ImageFont

_CANVAS = 64
_FONT_SIZE = 32


class CharsetError(ValueError):
    """Raised when a character set is empty or holds unusable characters."""


class CharsetName(StrEnum):
    """Selectable character sets."""

    STANDARD = "standard"
    EXTENDED = "extended"
    BLOCKS = "blocks"
    BINARY = "binary"
    CUSTOM = "custom"


# Fixed sets, written densest glyph first. Extended is the classic 70-level ramp.
_NAMED: dict[CharsetName, str] = {
    CharsetName.STANDARD: "@%#*+=-:.",
    CharsetName.EXTENDED: "$@B%8&WM#*oahkbdpqwmZO0QLCJUYXzcvunxrjft/\\|()1{}[]?-_+~<>i!lI;:,\"^`'. ",
    CharsetName.BLOCKS: "█▓▒░",
    CharsetName.BINARY: "10",
}


def get_glyphs(name: CharsetName | str, custom: str = "") -> str:
    """Return the glyphs of a character set, lightest first.

    Named sets use their fixed order. ``custom`` is sorted by measured ink
    coverage; see :func:`order_by_density`.
    """
    name = CharsetName(name)
    if name is CharsetName.CUSTOM:
        return order_by_density(custom)
    return _NAMED[name][::-1]


def order_by_density(chars: str) -> str:
    """Remove duplicates and sort ``chars`` from least to most ink.

    Raises CharsetError for an empty set, non-printable characters, or
    characters the measuring font cannot draw. Ties keep the input order.
    """
    unique = list(dict.fromkeys(chars))
    if not unique:
        raise CharsetError("The character set is empty.")
    bad = [c for c in unique if not c.isprintable()]
    if bad:
        raise CharsetError(f"Non-printable characters are not allowed: {bad!r}")
    return "".join(sorted(unique, key=ink_coverage))


def ink_coverage(char: str) -> float:
    """Return the fraction of a fixed canvas covered by ``char``, in [0, 1].

    Measured with Pillow's bundled font. Raises CharsetError if that font has
    no glyph for ``char``.
    """
    if len(char) != 1:
        raise ValueError("ink_coverage takes exactly one character")
    pixels = _render(char)
    if char != " " and np.array_equal(pixels, _notdef()):
        raise CharsetError(f"The measuring font cannot draw {char!r}.")
    return float(pixels.mean()) / 255.0


@lru_cache(maxsize=1)
def _font() -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    return ImageFont.load_default(size=_FONT_SIZE)


@lru_cache(maxsize=1)
def _notdef() -> np.ndarray:
    """Pixels the font draws for a codepoint it does not have."""
    return _render("\uffff")


def _render(char: str) -> np.ndarray:
    image = Image.new("L", (_CANVAS, _CANVAS), 0)
    ImageDraw.Draw(image).text((_CANVAS // 4, _CANVAS // 4), char, font=_font(), fill=255)
    return np.asarray(image)
