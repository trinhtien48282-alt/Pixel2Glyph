"""Image adjustments: brightness, contrast, gamma, saturation, sharpness."""

from __future__ import annotations

import numpy as np
from PIL import Image, ImageEnhance

from pixel2glyph.core.settings import RenderSettings


def tone_lut(gamma: float, contrast: float, brightness: float) -> np.ndarray:
    """Return a 256-entry uint8 table applying gamma, then contrast, then brightness.

    gamma 1.0, contrast 1.0 and brightness 0.0 give the identity table.
    """
    x = np.arange(256) / 255.0
    x = x ** (1.0 / gamma)
    x = (x - 0.5) * contrast + 0.5 + brightness
    return np.clip(np.rint(x * 255.0), 0, 255).astype(np.uint8)


def adjust(rgb: np.ndarray, settings: RenderSettings) -> np.ndarray:
    """Apply saturation, sharpness, then the tone table to a uint8 RGB array.

    Returns ``rgb`` itself when every adjustment is at its neutral value.
    """
    if settings.saturation != 1.0 or settings.sharpness != 1.0:
        image = Image.fromarray(rgb)
        if settings.saturation != 1.0:
            image = ImageEnhance.Color(image).enhance(settings.saturation)
        if settings.sharpness != 1.0:
            image = ImageEnhance.Sharpness(image).enhance(settings.sharpness)
        rgb = np.array(image)
    if (settings.gamma, settings.contrast, settings.brightness) != (1.0, 1.0, 0.0):
        rgb = tone_lut(settings.gamma, settings.contrast, settings.brightness)[rgb]
    return rgb
