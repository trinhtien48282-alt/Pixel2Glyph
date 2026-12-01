"""Main window and viewport smoke tests (offscreen Qt)."""

import numpy as np
import pytest

pytest.importorskip("PySide6")

from PySide6.QtWidgets import QApplication  # noqa: E402

from pixel2glyph.core.character_mapper import CharsetName, get_glyphs  # noqa: E402
from pixel2glyph.core.renderer import render  # noqa: E402
from pixel2glyph.gui.main_window import MONO_FOREGROUND, MainWindow  # noqa: E402
from pixel2glyph.gui.video_view import VideoView  # noqa: E402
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


def test_show_image_uses_font_aspect_for_rows(qapp: QApplication) -> None:
    window = MainWindow(AppConfig())
    window.show_image(np.zeros((1080, 1920, 3), dtype=np.uint8))
    frame = window.video_view.frame
    assert frame is not None
    assert frame.cols == 160
    assert abs(frame.rows - 160 * 1080 / 1920 * window.video_view.cell_aspect) <= 1
    window.close()


def test_monochrome_toggle_rerenders(qapp: QApplication) -> None:
    window = MainWindow(AppConfig())
    window.show_image(np.full((90, 160, 3), (255, 0, 0), dtype=np.uint8))
    assert window.video_view.frame is not None
    assert (window.video_view.frame.colors == np.array([255, 0, 0])).all()
    window.monochrome_action.setChecked(True)
    assert (window.video_view.frame.colors == np.array(MONO_FOREGROUND)).all()
    window.monochrome_action.setChecked(False)
    assert (window.video_view.frame.colors == np.array([255, 0, 0])).all()
    window.close()


def test_view_paints_glyphs_and_survives_resize(qapp: QApplication) -> None:
    view = VideoView()
    view.resize(640, 360)
    frame = render(
        np.full((90, 160, 3), 255, dtype=np.uint8), 80, 22, get_glyphs(CharsetName.EXTENDED)
    )
    view.set_frame(frame)
    image = view.grab().toImage()
    assert any(
        image.pixelColor(x, y).red() > 100 for x in range(0, 640, 3) for y in range(0, 360, 3)
    )
    view.resize(400, 240)  # stay above the 320x180 minimum size
    assert view.grab().width() == 400
    view.set_frame(None)
    assert view.grab().width() == 400
