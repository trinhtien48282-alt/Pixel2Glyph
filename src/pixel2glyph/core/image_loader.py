"""Load still images into the RGB arrays the renderer expects."""

from __future__ import annotations

from pathlib import Path

import numpy as np
from PIL import Image, ImageOps, UnidentifiedImageError


class ImageLoadError(Exception):
    """Raised with a user-readable message when an image cannot be loaded."""


def load_image(path: Path) -> np.ndarray:
    """Load ``path`` as a uint8 RGB array of shape (height, width, 3).

    Applies EXIF rotation, uses the first frame of animated files, and
    composites transparency over black.
    """
    try:
        with Image.open(path) as opened:
            rgba = ImageOps.exif_transpose(opened).convert("RGBA")
    except FileNotFoundError as exc:
        raise ImageLoadError(f"File not found: {path}") from exc
    except PermissionError as exc:
        raise ImageLoadError(f"No permission to read: {path}") from exc
    except UnidentifiedImageError as exc:
        raise ImageLoadError(f"Not a supported image file: {path.name}") from exc
    except (OSError, ValueError, Image.DecompressionBombError) as exc:
        raise ImageLoadError(f"Could not read {path.name}: {exc}") from exc

    black = Image.new("RGBA", rgba.size, (0, 0, 0, 255))
    return np.array(Image.alpha_composite(black, rgba).convert("RGB"))
