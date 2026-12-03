"""Viewport: exact aspect, zoom about a point, pan limits, painting (offscreen Qt)."""

import numpy as np
import pytest

pytest.importorskip("PySide6")

from PySide6.QtCore import QPointF  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from pixel2glyph.core.character_mapper import CharsetName, get_glyphs  # noqa: E402
from pixel2glyph.core.pipeline import render_image  # noqa: E402
from pixel2glyph.core.renderer import render  # noqa: E402
from pixel2glyph.core.settings import RenderSettings  # noqa: E402
from pixel2glyph.gui.video_view import MAX_ZOOM, VideoView  # noqa: E402


@pytest.fixture(scope="module")
def qapp() -> QApplication:
    return QApplication.instance() or QApplication([])


def shown(view: VideoView, width: int = 800, height: int = 400, aspect_image=(200, 100)):
    image = np.full((aspect_image[1], aspect_image[0], 3), 255, dtype=np.uint8)
    frame = render_image(image, RenderSettings(resolution="4k"), view.cell_aspect)
    view.resize(width, height)
    view.set_frame(frame)
    return frame


def test_picture_keeps_the_source_aspect_at_every_resolution(qapp: QApplication) -> None:
    view = VideoView()
    for resolution in ("smol", "normie", "big_ass", "4k"):
        image = np.zeros((1080, 1920, 3), dtype=np.uint8)
        view.set_frame(render_image(image, RenderSettings(resolution=resolution), view.cell_aspect))
        for size in ((800, 600), (1000, 300), (400, 700)):
            view.resize(*size)
            rect = view.image_rect()
            assert rect.width() / rect.height() == pytest.approx(1920 / 1080, rel=1e-6)


def test_fit_fills_the_limiting_side_and_centers(qapp: QApplication) -> None:
    view = VideoView()
    shown(view, 700, 400)  # 2:1 picture in a 1.75:1 window: width limits
    rect = view.image_rect()
    assert rect.width() == pytest.approx(700) and rect.height() == pytest.approx(350)
    assert rect.center().x() == pytest.approx(350) and rect.center().y() == pytest.approx(200)


def test_zoom_scales_the_picture_and_is_clamped(qapp: QApplication) -> None:
    view = VideoView()
    shown(view)
    fit = view.image_rect().width()
    changes: list[float] = []
    view.zoom_changed.connect(changes.append)
    view.set_zoom(2.0)
    assert view.zoom == 2.0 and view.image_rect().width() == pytest.approx(2 * fit)
    view.set_zoom(1000.0)
    assert view.zoom == MAX_ZOOM
    view.set_zoom(0.01)
    assert view.zoom == 1.0
    assert changes == [2.0, MAX_ZOOM, 1.0]
    view.zoom_in()
    assert view.zoom > 1.0
    view.zoom_out()
    assert view.zoom == pytest.approx(1.0)
    view.set_zoom(4.0)
    view.reset_zoom()
    assert view.zoom == 1.0 and view.image_rect().width() == pytest.approx(fit)


def test_zoom_keeps_the_point_under_the_cursor(qapp: QApplication) -> None:
    view = VideoView()
    shown(view)
    anchor = QPointF(600, 100)
    before = view.image_rect()
    u = ((anchor.x() - before.left()) / before.width(), (anchor.y() - before.top()) / before.height())
    view.set_zoom(2.0, anchor)
    after = view.image_rect()
    assert (anchor.x() - after.left()) / after.width() == pytest.approx(u[0])
    assert (anchor.y() - after.top()) / after.height() == pytest.approx(u[1])


def test_pan_is_limited_so_the_picture_stays_in_view(qapp: QApplication) -> None:
    view = VideoView()
    shown(view)
    view.pan_by(500, 500)  # fitted: nothing to pan
    rect = view.image_rect()
    assert rect.center().x() == pytest.approx(400)
    view.set_zoom(2.0)
    view.pan_by(10_000, 10_000)
    rect = view.image_rect()
    assert rect.left() == pytest.approx(0) and rect.top() == pytest.approx(0)
    view.pan_by(-100_000, -100_000)
    rect = view.image_rect()
    assert rect.right() == pytest.approx(800) and rect.bottom() == pytest.approx(400)


def test_zoom_without_a_frame_does_nothing(qapp: QApplication) -> None:
    view = VideoView()
    view.set_zoom(3.0)
    assert view.zoom == 1.0 and view.image_rect().isEmpty()


def test_zoom_survives_new_frames(qapp: QApplication) -> None:
    view = VideoView()
    frame = shown(view)
    view.set_zoom(3.0)
    view.set_frame(frame)
    assert view.zoom == 3.0


def test_view_paints_at_deep_zoom(qapp: QApplication) -> None:
    view = VideoView()
    view.resize(640, 360)
    frame = render(
        np.full((90, 160, 3), 255, dtype=np.uint8), 80, 22, get_glyphs(CharsetName.EXTENDED)
    )
    view.set_frame(frame)
    for zoom in (1.0, 3.0, MAX_ZOOM):
        view.set_zoom(zoom, QPointF(320, 180))
        image = view.grab().toImage()
        assert any(
            image.pixelColor(x, y).red() > 100 for x in range(0, 640, 3) for y in range(0, 360, 3)
        ), zoom
