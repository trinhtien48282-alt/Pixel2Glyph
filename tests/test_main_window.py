"""Main window smoke tests (offscreen Qt)."""

import pytest

pytest.importorskip("PySide6")

from PySide6.QtWidgets import QApplication  # noqa: E402

from pixel2glyph.gui.main_window import MainWindow  # noqa: E402
from pixel2glyph.utils.config import AppConfig  # noqa: E402


@pytest.fixture(scope="module")
def qapp() -> QApplication:
    return QApplication.instance() or QApplication([])


def test_window_restores_geometry(qapp: QApplication) -> None:
    config = AppConfig(window_x=50, window_y=60, window_width=800, window_height=600)
    window = MainWindow(config)
    rect = window.geometry()
    assert (rect.x(), rect.y(), rect.width(), rect.height()) == (50, 60, 800, 600)
    window.close()


def test_window_writes_geometry_back(qapp: QApplication) -> None:
    window = MainWindow(AppConfig())
    window.setGeometry(10, 20, 900, 650)
    config = AppConfig()
    window.write_geometry_to(config)
    assert (config.window_x, config.window_y, config.window_width, config.window_height) == (
        10, 20, 900, 650,
    )
    window.close()
