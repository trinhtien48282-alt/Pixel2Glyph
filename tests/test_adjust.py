"""Brightness, contrast, gamma, saturation, sharpness."""

from dataclasses import replace

import numpy as np

from pixel2glyph.core.adjust import adjust, tone_lut
from pixel2glyph.core.settings import RenderSettings

BASE = RenderSettings()


def noise(seed: int = 0) -> np.ndarray:
    return np.random.default_rng(seed).integers(0, 256, size=(12, 16, 3), dtype=np.uint8)


def test_neutral_settings_change_nothing() -> None:
    image = noise()
    assert adjust(image, BASE) is image
    assert (tone_lut(1.0, 1.0, 0.0) == np.arange(256)).all()


def test_brightness_moves_values_in_the_right_direction() -> None:
    mid = np.full((2, 2, 3), 100, dtype=np.uint8)
    assert adjust(mid, replace(BASE, brightness=0.2)).min() > 100
    assert adjust(mid, replace(BASE, brightness=-0.2)).max() < 100


def test_gamma_above_one_brightens_midtones() -> None:
    mid = np.full((2, 2, 3), 100, dtype=np.uint8)
    assert adjust(mid, replace(BASE, gamma=2.0)).min() > 100
    assert adjust(mid, replace(BASE, gamma=0.5)).max() < 100


def test_contrast_pivots_on_mid_gray() -> None:
    image = np.array([[[50, 128, 200]]], dtype=np.uint8)
    flat = adjust(image, replace(BASE, contrast=0.0))
    assert (flat == 128).all()
    punchy = adjust(image, replace(BASE, contrast=2.0))
    assert punchy[0, 0, 0] < 50 and punchy[0, 0, 2] > 200


def test_extremes_are_clipped_not_wrapped() -> None:
    image = np.array([[[0, 255, 128]]], dtype=np.uint8)
    out = adjust(image, replace(BASE, brightness=1.0))
    assert (out == 255).all()
    out = adjust(image, replace(BASE, brightness=-1.0))
    assert (out == 0).all()


def test_zero_saturation_gives_gray() -> None:
    gray = adjust(noise(1), replace(BASE, saturation=0.0))
    assert (gray[..., 0] == gray[..., 1]).all() and (gray[..., 1] == gray[..., 2]).all()


def test_sharpness_changes_edges_and_keeps_flat_areas() -> None:
    edge = np.zeros((6, 6, 3), dtype=np.uint8)
    edge[:, 3:] = 100
    sharp = adjust(edge, replace(BASE, sharpness=2.0))
    assert not (sharp == edge).all()
    flat = np.full((6, 6, 3), 90, dtype=np.uint8)
    assert (adjust(flat, replace(BASE, sharpness=2.0)) == 90).all()
    assert adjust(noise(2)[:1, :2], replace(BASE, sharpness=2.0)).shape == (1, 2, 3)
