"""Viewport widget that paints a GlyphFrame, with zoom and pan."""

from __future__ import annotations

import math

import numpy as np
from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import (
    QColor,
    QFont,
    QFontDatabase,
    QFontMetrics,
    QFontMetricsF,
    QImage,
    QMouseEvent,
    QPainter,
    QPaintEvent,
    QWheelEvent,
)
from PySide6.QtWidgets import QWidget

from pixel2glyph.core.rasterizer import rasterize
from pixel2glyph.core.renderer import GlyphFrame

_MIN_PIXEL_SIZE = 4
_MAX_PIXEL_SIZE = 128
_REFERENCE_SIZE = 100
MIN_ZOOM = 1.0  # 1.0 means "fit to window"
MAX_ZOOM = 32.0
_ZOOM_STEP = 1.25


class VideoView(QWidget):
    """Paints a GlyphFrame as large as fits, at exactly the source aspect.

    The whole frame is drawn into ``image_rect()``, whose aspect is the source
    image aspect, so integer glyph cell sizes can never stretch the picture.
    Zoom 1.0 fits the window; the wheel zooms about the cursor and dragging pans.
    Only the visible cells are rasterized, from a glyph atlas built per font size,
    so deep zoom stays sharp and cheap.
    """

    zoom_changed = Signal(float)
    double_clicked = Signal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setMinimumSize(320, 180)
        self._font = QFontDatabase.systemFont(QFontDatabase.SystemFont.FixedFont)
        self._frame: GlyphFrame | None = None
        self._serial = 0
        self._zoom = MIN_ZOOM
        self._pan = QPointF(0.0, 0.0)
        self._drag_last: QPointF | None = None
        self._atlas: tuple[tuple[str, int], np.ndarray] | None = None
        self._image: tuple[tuple[object, ...], QImage] | None = None
        metrics = QFontMetricsF(self._sized_font(_REFERENCE_SIZE))
        #: Cell width divided by height of the viewport font. Pass to aspect_rows.
        self.cell_aspect: float = metrics.horizontalAdvance("M") / metrics.height()
        self._height_ratio = metrics.height() / _REFERENCE_SIZE

    @property
    def frame(self) -> GlyphFrame | None:
        """The frame currently shown, or None."""
        return self._frame

    @property
    def zoom(self) -> float:
        """Current zoom; 1.0 fits the window."""
        return self._zoom

    def set_frame(self, frame: GlyphFrame | None) -> None:
        """Show ``frame`` (or the empty state when None) and repaint. Keeps zoom and pan."""
        self._frame = frame
        self._serial += 1
        self.update()

    def image_rect(self) -> QRectF:
        """Where the whole frame is drawn, in widget pixels (empty without a frame).

        Its width / height equals the frame's source aspect. Also clamps the pan so
        the picture never drifts away from the window.
        """
        frame = self._frame
        if frame is None:
            return QRectF()
        aspect = self._source_aspect(frame)
        width, height = float(max(1, self.width())), float(max(1, self.height()))
        if width / height > aspect:
            fit_w, fit_h = height * aspect, height
        else:
            fit_w, fit_h = width, width / aspect
        w, h = fit_w * self._zoom, fit_h * self._zoom
        limit_x, limit_y = max(0.0, (w - width) / 2), max(0.0, (h - height) / 2)
        self._pan.setX(max(-limit_x, min(limit_x, self._pan.x())))
        self._pan.setY(max(-limit_y, min(limit_y, self._pan.y())))
        return QRectF((width - w) / 2 + self._pan.x(), (height - h) / 2 + self._pan.y(), w, h)

    def set_zoom(self, zoom: float, anchor: QPointF | None = None) -> None:
        """Zoom to ``zoom`` (clamped), keeping the picture point under ``anchor`` fixed.

        ``anchor`` is in widget pixels and defaults to the center. No-op without a frame.
        """
        zoom = max(MIN_ZOOM, min(MAX_ZOOM, zoom))
        old = self.image_rect()
        if old.isEmpty() or zoom == self._zoom:
            return
        if anchor is None:
            anchor = QPointF(self.width() / 2, self.height() / 2)
        ratio = zoom / self._zoom
        left = anchor.x() - (anchor.x() - old.left()) * ratio
        top = anchor.y() - (anchor.y() - old.top()) * ratio
        new_w, new_h = old.width() * ratio, old.height() * ratio
        self._zoom = zoom
        self._pan = QPointF(left - (self.width() - new_w) / 2, top - (self.height() - new_h) / 2)
        self._zoom_changed()

    def zoom_in(self) -> None:
        """Zoom in one step about the center."""
        self.set_zoom(self._zoom * _ZOOM_STEP)

    def zoom_out(self) -> None:
        """Zoom out one step about the center."""
        self.set_zoom(self._zoom / _ZOOM_STEP)

    def reset_zoom(self) -> None:
        """Fit the picture to the window."""
        changed = self._zoom != MIN_ZOOM
        self._zoom = MIN_ZOOM
        self._pan = QPointF(0.0, 0.0)
        if changed:
            self._zoom_changed()
        self.update()

    def pan_by(self, dx: float, dy: float) -> None:
        """Move the picture by (dx, dy) pixels; limited so it stays in the window."""
        self._pan += QPointF(dx, dy)
        self.update()

    def wheelEvent(self, event: QWheelEvent) -> None:  # noqa: N802 (Qt override)
        steps = event.angleDelta().y() / 120.0
        if steps:
            self.set_zoom(self._zoom * _ZOOM_STEP**steps, event.position())
        event.accept()

    def mousePressEvent(self, event: QMouseEvent) -> None:  # noqa: N802 (Qt override)
        if event.button() == Qt.MouseButton.LeftButton and self._zoom > MIN_ZOOM:
            self._drag_last = event.position()
            self.setCursor(Qt.CursorShape.ClosedHandCursor)

    def mouseMoveEvent(self, event: QMouseEvent) -> None:  # noqa: N802 (Qt override)
        if self._drag_last is not None:
            delta = event.position() - self._drag_last
            self._drag_last = event.position()
            self.pan_by(delta.x(), delta.y())

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:  # noqa: N802 (Qt override)
        if self._drag_last is not None:
            self._drag_last = None
            self._update_cursor()

    def mouseDoubleClickEvent(self, event: QMouseEvent) -> None:  # noqa: N802 (Qt override)
        self.double_clicked.emit()

    def paintEvent(self, event: QPaintEvent) -> None:  # noqa: N802 (Qt override)
        painter = QPainter(self)
        try:
            frame = self._frame
            if frame is None:
                painter.fillRect(self.rect(), self.palette().window())
                painter.setPen(self.palette().placeholderText().color())
                painter.drawText(
                    self.rect(),
                    Qt.AlignmentFlag.AlignCenter,
                    "No media open.\nUse File > Open File.",
                )
                return
            painter.fillRect(self.rect(), QColor(*frame.background))
            rect = self.image_rect()
            cell_w, cell_h = rect.width() / frame.cols, rect.height() / frame.rows
            col0 = max(0, math.floor(-rect.left() / cell_w))
            col1 = min(frame.cols, math.ceil((self.width() - rect.left()) / cell_w))
            row0 = max(0, math.floor(-rect.top() / cell_h))
            row1 = min(frame.rows, math.ceil((self.height() - rect.top()) / cell_h))
            if col1 <= col0 or row1 <= row0:
                return
            image = self._image_for(frame, self._pixel_size(cell_h), (row0, row1, col0, col1))
            target = QRectF(
                rect.left() + col0 * cell_w,
                rect.top() + row0 * cell_h,
                (col1 - col0) * cell_w,
                (row1 - row0) * cell_h,
            )
            painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
            painter.drawImage(target, image)
        finally:
            painter.end()

    def _zoom_changed(self) -> None:
        self._update_cursor()
        self.zoom_changed.emit(self._zoom)
        self.update()

    def _update_cursor(self) -> None:
        if self._zoom > MIN_ZOOM:
            self.setCursor(Qt.CursorShape.OpenHandCursor)
        else:
            self.unsetCursor()

    def _source_aspect(self, frame: GlyphFrame) -> float:
        return frame.source_aspect or frame.cols * self.cell_aspect / frame.rows

    def _sized_font(self, pixel_size: int) -> QFont:
        font = QFont(self._font)
        font.setPixelSize(pixel_size)
        return font

    def _cell_size(self, pixel_size: int) -> tuple[int, int]:
        metrics = QFontMetrics(self._sized_font(pixel_size))
        return max(1, metrics.horizontalAdvance("M")), max(1, metrics.height())

    def _pixel_size(self, cell_height: float) -> int:
        """Font pixel size whose cell height is about ``cell_height`` screen pixels."""
        return max(_MIN_PIXEL_SIZE, min(int(cell_height / self._height_ratio), _MAX_PIXEL_SIZE))

    def _image_for(
        self, frame: GlyphFrame, size: int, box: tuple[int, int, int, int]
    ) -> QImage:
        """Rasterize the cells in ``box`` = (row0, row1, col0, col1) at font ``size``."""
        key = (self._serial, size, box)
        if self._image is None or self._image[0] != key:
            row0, row1, col0, col1 = box
            part = GlyphFrame(
                chars=frame.chars[row0:row1, col0:col1],
                colors=frame.colors[row0:row1, col0:col1],
                glyphs=frame.glyphs,
                background=frame.background,
            )
            rgb = rasterize(part, self._atlas_for(frame.glyphs, size))
            height, width, _ = rgb.shape
            image = QImage(rgb.data, width, height, 3 * width, QImage.Format.Format_RGB888)
            self._image = (key, image.copy())  # copy: detach from the NumPy buffer
        return self._image[1]

    def _atlas_for(self, glyphs: str, size: int) -> np.ndarray:
        key = (glyphs, size)
        if self._atlas is None or self._atlas[0] != key:
            self._atlas = (key, self._build_atlas(glyphs, size))
        return self._atlas[1]

    def _build_atlas(self, glyphs: str, size: int) -> np.ndarray:
        font = self._sized_font(size)
        metrics = QFontMetrics(font)
        cell_w, cell_h = self._cell_size(size)
        atlas = np.zeros((len(glyphs), cell_h, cell_w), dtype=np.uint8)
        canvas = QImage(cell_w, cell_h, QImage.Format.Format_Grayscale8)
        for index, glyph in enumerate(glyphs):
            canvas.fill(0)
            painter = QPainter(canvas)
            painter.setFont(font)
            painter.setPen(QColor(255, 255, 255))
            painter.drawText(0, metrics.ascent(), glyph)
            painter.end()
            raw = np.frombuffer(canvas.constBits(), dtype=np.uint8)
            atlas[index] = raw.reshape(cell_h, canvas.bytesPerLine())[:, :cell_w]
        return atlas
