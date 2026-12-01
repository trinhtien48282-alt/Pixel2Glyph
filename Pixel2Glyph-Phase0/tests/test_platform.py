"""Platform path helpers."""

import sys

import pytest

from pixel2glyph.utils.platform import config_dir, log_dir


def test_paths_are_absolute() -> None:
    assert config_dir().is_absolute()
    assert log_dir().is_absolute()


@pytest.mark.skipif(not sys.platform.startswith("linux"), reason="XDG is Linux only")
def test_relative_xdg_value_is_ignored(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("XDG_CONFIG_HOME", "relative/dir")
    monkeypatch.setenv("XDG_STATE_HOME", "relative/dir")
    assert config_dir().is_absolute()
    assert log_dir().is_absolute()
