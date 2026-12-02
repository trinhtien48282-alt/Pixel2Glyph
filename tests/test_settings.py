"""RenderSettings: defaults, validation, recovery, grid limits."""

from dataclasses import replace

import pytest

from pixel2glyph.core.settings import (
    MAX_CELLS,
    PRESETS,
    RenderSettings,
    SettingsError,
    parse_hex,
    to_hex,
    validate_grid,
)


def test_defaults_are_valid() -> None:
    RenderSettings().validate()


def test_presets_match_the_spec() -> None:
    assert PRESETS == {"smol": (80, 45), "normie": (160, 90), "big_ass": (320, 180), "4k": (640, 360)}
    for name, box in PRESETS.items():
        assert replace(RenderSettings(), resolution=name).grid_box() == box


def test_custom_grid_box() -> None:
    settings = RenderSettings(resolution="custom", custom_cols=123, custom_rows=45)
    assert settings.grid_box() == (123, 45)


def test_grid_above_the_limit_is_rejected_with_a_message() -> None:
    with pytest.raises(SettingsError, match="limit"):
        validate_grid(700, 400)
    with pytest.raises(SettingsError):
        RenderSettings(resolution="custom", custom_cols=700, custom_rows=400).validate()
    with pytest.raises(SettingsError):
        validate_grid(0, 10)
    validate_grid(640, 360)  # the 4K preset itself is allowed
    assert 640 * 360 == MAX_CELLS


def test_invalid_values_are_rejected() -> None:
    bad = [
        {"output_mode": "sepia"}, {"resolution": "huge"}, {"fps": "144"}, {"charset": "emoji"},
        {"brightness": 2.0}, {"contrast": -1.0}, {"gamma": 0.0}, {"saturation": 9.0},
        {"sharpness": float("nan")}, {"foreground": "red"}, {"background": "#12345"},
        {"color_depth": "8"}, {"color_sampling": "median"}, {"dithering": "random"},
        {"custom_cols": 0}, {"custom_charset": "x" * 300}, {"invert_colors": 1},
    ]
    for change in bad:
        with pytest.raises(SettingsError):
            replace(RenderSettings(), **change).validate()


def test_mapping_round_trip_is_lossless() -> None:
    from dataclasses import asdict

    original = replace(RenderSettings(), gamma=1.8, dithering="ordered", resolution="4k")
    assert RenderSettings.from_mapping(asdict(original)) == original


def test_mapping_keeps_good_keys_and_defaults_bad_ones() -> None:
    settings = RenderSettings.from_mapping(
        {"gamma": 2, "brightness": "bright", "unknown": 1, "contrast": 1.5}
    )
    assert settings.gamma == 2.0 and isinstance(settings.gamma, float)
    assert settings.brightness == 0.0
    assert settings.contrast == 1.5


def test_mapping_resets_an_oversized_stored_grid() -> None:
    settings = RenderSettings.from_mapping({"custom_cols": 900, "custom_rows": 900})
    assert (settings.custom_cols, settings.custom_rows) == (160, 90)


def test_hex_helpers() -> None:
    assert parse_hex("#0a1B2c") == (10, 27, 44)
    assert to_hex((10, 27, 44)) == "#0a1b2c"
    with pytest.raises(SettingsError):
        parse_hex("0a1b2c")
