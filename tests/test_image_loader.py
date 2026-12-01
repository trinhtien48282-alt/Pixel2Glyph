"""Image loading: modes, alpha, and error handling."""

from pathlib import Path

import numpy as np
import pytest
from PIL import Image

from pixel2glyph.core.image_loader import ImageLoadError, load_image


def test_rgb_png_round_trip(tmp_path: Path) -> None:
    path = tmp_path / "red.png"
    Image.new("RGB", (6, 4), (255, 0, 0)).save(path)
    image = load_image(path)
    assert image.shape == (4, 6, 3)
    assert image.dtype == np.uint8
    assert (image == np.array([255, 0, 0])).all()


def test_grayscale_becomes_rgb(tmp_path: Path) -> None:
    path = tmp_path / "gray.png"
    Image.new("L", (5, 5), 128).save(path)
    image = load_image(path)
    assert image.shape == (5, 5, 3)
    assert (image == 128).all()


def test_palette_image_accepted(tmp_path: Path) -> None:
    path = tmp_path / "pal.png"
    Image.new("P", (3, 3), 0).save(path)
    assert load_image(path).shape == (3, 3, 3)


def test_transparency_is_composited_over_black(tmp_path: Path) -> None:
    path = tmp_path / "alpha.png"
    Image.new("RGBA", (2, 2), (255, 255, 255, 0)).save(path)
    assert (load_image(path) == 0).all()


def test_missing_file_raises_typed_error(tmp_path: Path) -> None:
    with pytest.raises(ImageLoadError):
        load_image(tmp_path / "nope.png")


def test_non_image_raises_typed_error(tmp_path: Path) -> None:
    path = tmp_path / "notes.png"
    path.write_text("not an image", encoding="utf-8")
    with pytest.raises(ImageLoadError):
        load_image(path)


def test_truncated_image_raises_typed_error(tmp_path: Path) -> None:
    good = tmp_path / "good.png"
    Image.new("RGB", (64, 64), (10, 20, 30)).save(good)
    bad = tmp_path / "bad.png"
    bad.write_bytes(good.read_bytes()[:40])
    with pytest.raises(ImageLoadError):
        load_image(bad)
