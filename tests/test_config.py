"""Settings load, save and recovery."""

import json
from pathlib import Path

from pixel2glyph.utils.config import AppConfig, load_config, save_config


def test_missing_file_gives_defaults(tmp_path: Path) -> None:
    path = tmp_path / "config.json"
    assert load_config(path) == AppConfig()
    assert not path.exists()


def test_round_trip(tmp_path: Path) -> None:
    path = tmp_path / "nested" / "config.json"
    original = AppConfig(window_x=5, window_y=7, window_width=900,
                         window_height=640, last_media_dir="/music")
    save_config(original, path)
    assert load_config(path) == original


def test_corrupt_json_is_moved_aside(tmp_path: Path) -> None:
    path = tmp_path / "config.json"
    path.write_text("{not json", encoding="utf-8")
    assert load_config(path) == AppConfig()
    assert not path.exists()
    assert (tmp_path / "config.json.bak").read_text(encoding="utf-8") == "{not json"


def test_non_object_json_is_moved_aside(tmp_path: Path) -> None:
    path = tmp_path / "config.json"
    path.write_text("[1, 2, 3]", encoding="utf-8")
    assert load_config(path) == AppConfig()
    assert (tmp_path / "config.json.bak").exists()


def test_wrong_type_value_falls_back_per_key(tmp_path: Path) -> None:
    path = tmp_path / "config.json"
    path.write_text(json.dumps({"window_width": "wide", "window_x": 42}), encoding="utf-8")
    config = load_config(path)
    assert config.window_width == AppConfig().window_width
    assert config.window_x == 42


def test_unknown_keys_ignored(tmp_path: Path) -> None:
    path = tmp_path / "config.json"
    path.write_text(json.dumps({"future_feature": True, "window_y": 9}), encoding="utf-8")
    config = load_config(path)
    assert config.window_y == 9
    assert not hasattr(config, "future_feature")


def test_missing_keys_defaulted(tmp_path: Path) -> None:
    path = tmp_path / "config.json"
    path.write_text("{}", encoding="utf-8")
    assert load_config(path) == AppConfig()


def test_save_leaves_no_temp_files(tmp_path: Path) -> None:
    path = tmp_path / "config.json"
    save_config(AppConfig(), path)
    assert sorted(p.name for p in tmp_path.iterdir()) == ["config.json"]
