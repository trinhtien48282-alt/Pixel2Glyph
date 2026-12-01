"""Viewport widget that paints a GlyphFrame."""

from __future__ import annotations

import numpy as np
from PySide6.QtCore import QPoint, QRect, Qt
from PySide6.QtGui import (
    QColor,
    QFont,
    QFontDatabase,
    QFontMetrics,
    QFontMetricsF,
    QImage,
    QPainter,
    QPaintEvent,
)
from PySide6.QtWidgets import QWidget

from pixel2glyph.core.rasterizer import rasterize
from pixel2glyph.core.renderer import GlyphFrame

_MIN_PIXEL_SIZE = 4
_MAX_PIXEL_SIZE = 64
_REFERENCE_SIZE = 100


class VideoView(QWidget):
    """Paints a GlyphFrame as large as fits, keeping the cell aspect.

    Glyph bitmaps are rendered once per (glyph set, font size) into an atlas.
    A frame is composed from the atlas with NumPy, then blitted as one image.
    Frame and size results are cached until the frame or widget size changes.
    """

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setMinimumSize(320, 180)
        self._font = QFontDatabase.systemFont(QFontDatabase.SystemFont.FixedFont)
        self._frame: GlyphFrame | None = None
        self._serial = 0
        self._atlas: tuple[tuple[str, int], np.ndarray] | None = None
        self._image: tuple[tuple[int, int], QImage] | None = None
        metrics = QFontMetricsF(self._sized_font(_REFERENCE_SIZE))
        #: Cell width divided by height of the viewport font. Pass to aspect_rows.
        self.cell_aspect: float = metrics.horizontalAdvance("M") / metrics.height()

    @property
    def frame(self) -> GlyphFrame | None:
        """The frame currently shown, or None."""
        return self._frame

    def set_frame(self, frame: GlyphFrame | None) -> None:
        """Show ``frame`` (or the empty state when None) and repaint."""
        self._frame = frame
        self._serial += 1
        self.update()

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
            image = self._image_for(frame)
            target = image.size()
            if target.width() > self.width() or target.height() > self.height():
                target = target.scaled(self.size(), Qt.AspectRatioMode.KeepAspectRatio)
                painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
            origin = QPoint(
                (self.width() - target.width()) // 2, (self.height() - target.height()) // 2
            )
            painter.drawImage(QRect(origin, target), image)
        finally:
            painter.end()

    def _sized_font(self, pixel_size: int) -> QFont:
        font = QFont(self._font)
        font.setPixelSize(pixel_size)
        return font

    def _cell_size(self, pixel_size: int) -> tuple[int, int]:
        metrics = QFontMetrics(self._sized_font(pixel_size))
        return max(1, metrics.horizontalAdvance("M")), max(1, metrics.height())

    def _fit_pixel_size(self, cols: int, rows: int) -> int:
        """Largest font pixel size whose grid fits the widget (or the minimum)."""
        width, height = self.width(), self.height()
        size = int(min(width / (cols * self.cell_aspect), height / rows))
        size = max(_MIN_PIXEL_SIZE, min(size, _MAX_PIXEL_SIZE))
        while size > _MIN_PIXEL_SIZE:
            cell_w, cell_h = self._cell_size(size)
            if cols * cell_w <= width and rows * cell_h <= height:
                break
            size -= 1
        return size

    def _image_for(self, frame: GlyphFrame) -> QImage:
        size = self._fit_pixel_size(frame.cols, frame.rows)
        key = (self._serial, size)
        if self._image is None or self._image[0] != key:
            rgb = rasterize(frame, self._atlas_for(frame.glyphs, size))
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
