"""Performance settings inside the app config file."""

import json

from pixel2glyph.core.perf import PerformanceSettings
from pixel2glyph.utils.config import AppConfig, load_config, save_config


def test_performance_settings_round_trip(tmp_path):
    path = tmp_path / "config.json"
    config = AppConfig(performance=PerformanceSettings(max_threads=3, frame_buffer=9, adaptive_resolution=True))
    save_config(config, path)
    assert load_config(path).performance == config.performance


def test_old_config_without_performance_gets_defaults(tmp_path):
    path = tmp_path / "config.json"
    path.write_text(json.dumps({"window_width": 800}), encoding="utf-8")
    config = load_config(path)
    assert config.window_width == 800
    assert config.performance == PerformanceSettings()


def test_bad_performance_values_fall_back_one_by_one(tmp_path):
    path = tmp_path / "config.json"
    path.write_text(
        json.dumps({"performance": {"max_threads": "many", "frame_buffer": 12, "hardware_decode": True}}),
        encoding="utf-8",
    )
    performance = load_config(path).performance
    assert performance.max_threads == 0
    assert performance.frame_buffer == 12
    assert performance.hardware_decode is True


def test_performance_that_is_not_an_object_is_ignored(tmp_path):
    path = tmp_path / "config.json"
    path.write_text(json.dumps({"performance": 5, "window_x": 7}), encoding="utf-8")
    config = load_config(path)
    assert config.performance == PerformanceSettings()
    assert config.window_x == 7
