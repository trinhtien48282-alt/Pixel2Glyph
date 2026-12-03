"""Renderer: shape, aspect, luminance mapping, RGB preservation, monochrome."""

import time

import numpy as np
import pytest

from pixel2glyph.core.character_mapper import CharsetName, get_glyphs
from pixel2glyph.core.renderer import aspect_rows, render
from pixel2glyph.core.settings import RenderSettings

GLYPHS = get_glyphs(CharsetName.EXTENDED)


def solid(width: int, height: int, color: tuple[int, int, int]) -> np.ndarray:
    return np.full((height, width, 3), color, dtype=np.uint8)


def test_horizontal_gradient_indices_do_not_decrease() -> None:
    row = np.arange(256, dtype=np.uint8)
    image = np.stack([np.tile(row, (4, 1))] * 3, axis=-1)
    frame = render(image, 64, 2, GLYPHS)
    assert (np.diff(frame.chars.astype(int), axis=1) >= 0).all()
    assert frame.chars[0, 0] < frame.chars[0, -1]


def test_black_is_lightest_and_white_is_densest() -> None:
    assert render(solid(8, 8, (0, 0, 0)), 4, 4, GLYPHS).chars.max() == 0
    assert (render(solid(8, 8, (255, 255, 255)), 4, 4, GLYPHS).chars == len(GLYPHS) - 1).all()


def test_indices_stay_inside_the_glyph_set() -> None:
    rng = np.random.default_rng(1)
    image = rng.integers(0, 256, size=(50, 70, 3), dtype=np.uint8)
    for glyphs in (GLYPHS, "ab", "x"):
        frame = render(image, 30, 20, glyphs)
        assert frame.chars.max() < len(glyphs)


def test_solid_red_keeps_exact_rgb_in_color_mode() -> None:
    frame = render(solid(200, 100, (255, 0, 0)), 10, 5, GLYPHS)
    assert (frame.colors == np.array([255, 0, 0])).all()


def test_colors_follow_the_source_regions() -> None:
    image = np.zeros((10, 20, 3), dtype=np.uint8)
    image[:, :10] = (10, 200, 30)
    image[:, 10:] = (250, 40, 90)
    frame = render(image, 2, 1, GLYPHS)
    assert tuple(frame.colors[0, 0]) == (10, 200, 30)
    assert tuple(frame.colors[0, 1]) == (250, 40, 90)


def test_mono_uses_foreground_everywhere_and_keeps_background() -> None:
    rng = np.random.default_rng(2)
    image = rng.integers(0, 256, size=(40, 60, 3), dtype=np.uint8)
    settings = RenderSettings(output_mode="mono", foreground="#010203", background="#090807")
    frame = render(image, 12, 6, GLYPHS, settings)
    assert frame.colors.shape == (6, 12, 3)
    assert (frame.colors == np.array([1, 2, 3])).all()
    assert frame.background == (9, 8, 7)


def test_mono_density_still_follows_brightness() -> None:
    row = np.arange(0, 256, 4, dtype=np.uint8)
    image = np.stack([np.tile(row, (2, 1))] * 3, axis=-1)
    frame = render(image, 16, 1, GLYPHS, RenderSettings(output_mode="mono"))
    assert (np.diff(frame.chars.astype(int), axis=1) >= 0).all()


def test_grid_shape_matches_request_for_random_sizes() -> None:
    rng = np.random.default_rng(3)
    for _ in range(100):
        width, height = (int(v) for v in rng.integers(1, 300, size=2))
        cols, rows = (int(v) for v in rng.integers(1, 80, size=2))
        frame = render(np.zeros((height, width, 3), dtype=np.uint8), cols, rows, GLYPHS)
        assert frame.chars.shape == (rows, cols)
        assert frame.colors.shape == (rows, cols, 3)
        assert (frame.rows, frame.cols) == (rows, cols)


def test_aspect_rows_formula() -> None:
    assert aspect_rows(1920, 1080, 160, 0.5) == 45
    rng = np.random.default_rng(4)
    for _ in range(200):
        width, height = (int(v) for v in rng.integers(1, 4000, size=2))
        cols = int(rng.integers(1, 700))
        aspect = float(rng.uniform(0.3, 0.8))
        rows = aspect_rows(width, height, cols, aspect)
        assert rows >= 1
        assert abs(rows - cols * height / width * aspect) <= 1


def test_to_text_matches_grid() -> None:
    image = np.zeros((1, 4, 3), dtype=np.uint8)
    image[:, 2:] = 255
    frame = render(image, 4, 1, " #")
    assert frame.to_text() == "  ##"
    tall = render(solid(4, 4, (0, 0, 0)), 4, 3, " #")
    assert len(tall.to_text().split("\n")) == 3


def test_invalid_arguments_rejected() -> None:
    good = solid(4, 4, (1, 2, 3))
    with pytest.raises(ValueError):
        render(good, 0, 3, GLYPHS)
    with pytest.raises(ValueError):
        render(good, 3, 0, GLYPHS)
    with pytest.raises(ValueError):
        render(good, 3, 3, "")
    with pytest.raises(ValueError):
        render(good.astype(np.float32), 3, 3, GLYPHS)
    with pytest.raises(ValueError):
        render(good[..., :2], 3, 3, GLYPHS)
    with pytest.raises(ValueError):
        render(good, 3, 3, GLYPHS, RenderSettings(foreground="#zzzzzz"))
    with pytest.raises(ValueError):
        aspect_rows(10, 10, 0, 0.5)


def test_1080p_to_160x90_timing_is_recorded(capsys: pytest.CaptureFixture[str]) -> None:
    image = np.random.default_rng(5).integers(0, 256, size=(1080, 1920, 3), dtype=np.uint8)
    render(image, 160, 90, GLYPHS)  # warm-up
    started = time.perf_counter()
    for _ in range(5):
        frame = render(image, 160, 90, GLYPHS)
    per_frame_ms = (time.perf_counter() - started) / 5 * 1000
    with capsys.disabled():
        print(f"\n[timing] 1920x1080 -> 160x90 glyphs: {per_frame_ms:.1f} ms/frame")
    assert frame.chars.shape == (90, 160)  # no speed target: measured only


def test_frame_remembers_the_source_aspect() -> None:
    frame = render(solid(40, 30, (1, 2, 3)), 10, 4, GLYPHS)
    assert frame.source_aspect == pytest.approx(40 / 30)
