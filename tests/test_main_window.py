"""Main window and viewport smoke tests (offscreen Qt)."""

from dataclasses import replace

import numpy as np
import pytest

pytest.importorskip("PySide6")

from PySide6.QtWidgets import QApplication  # noqa: E402

from pixel2glyph.core.character_mapper import CharsetName, get_glyphs  # noqa: E402
from pixel2glyph.core.renderer import render  # noqa: E402
from pixel2glyph.core.settings import RenderSettings  # noqa: E402
from pixel2glyph.gui.main_window import MainWindow  # noqa: E402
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


def test_apply_settings_rerenders_and_is_stored_in_config(qapp: QApplication) -> None:
    config = AppConfig()
    window = MainWindow(config)
    window.show_image(np.full((90, 160, 3), (255, 0, 0), dtype=np.uint8))
    assert window.video_view.frame is not None
    assert (window.video_view.frame.colors == np.array([255, 0, 0])).all()

    mono = replace(RenderSettings(), output_mode="mono", foreground="#00ff00", resolution="smol")
    window.apply_settings(mono)
    assert config.render == mono
    assert window.video_view.frame.cols == 80
    assert (window.video_view.frame.colors == np.array([0, 255, 0])).all()
    window.close()


def test_invalid_custom_charset_falls_back(qapp: QApplication, monkeypatch: pytest.MonkeyPatch) -> None:
    from PySide6.QtWidgets import QMessageBox

    shown: list[str] = []
    monkeypatch.setattr(QMessageBox, "warning", lambda *args: shown.append(str(args[2])))
    config = AppConfig(render=RenderSettings(charset="custom", custom_charset=""))
    window = MainWindow(config)
    window.show_image(np.zeros((20, 20, 3), dtype=np.uint8))
    assert shown and config.render.charset == "extended"
    assert window.video_view.frame is not None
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
