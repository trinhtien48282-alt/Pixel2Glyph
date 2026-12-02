"""Main application window. Opens still images and shows them as glyphs."""

from __future__ import annotations

import logging
import time
from dataclasses import replace
from pathlib import Path

import numpy as np
from PySide6.QtGui import QAction, QKeySequence
from PySide6.QtWidgets import QFileDialog, QMainWindow, QMessageBox

from pixel2glyph import __version__
from pixel2glyph.core.character_mapper import CharsetError
from pixel2glyph.core.image_loader import ImageLoadError, load_image
from pixel2glyph.core.pipeline import render_image
from pixel2glyph.core.settings import RenderSettings
from pixel2glyph.gui.settings_dialog import SettingsDialog
from pixel2glyph.gui.video_view import VideoView
from pixel2glyph.utils.config import AppConfig

log = logging.getLogger(__name__)

IMAGE_FILTER = "Images (*.png *.jpg *.jpeg *.bmp *.gif *.webp *.tif *.tiff);;All files (*)"


class MainWindow(QMainWindow):
    """Top-level window. Restores its geometry from AppConfig."""

    def __init__(self, config: AppConfig) -> None:
        super().__init__()
        self._config = config
        self._image: np.ndarray | None = None
        self._settings_dialog: SettingsDialog | None = None
        self.setWindowTitle(f"Pixel2Glyph {__version__}")
        self.setMinimumSize(480, 320)
        self.setGeometry(
            config.window_x, config.window_y, config.window_width, config.window_height
        )

        self.video_view = VideoView()
        self.setCentralWidget(self.video_view)
        self._build_menus()

    def show_image(self, image: np.ndarray) -> None:
        """Convert ``image`` (uint8 RGB, height x width x 3) and display it."""
        self._image = image
        self._render_current()

    def apply_settings(self, settings: RenderSettings) -> None:
        """Use ``settings`` from now on (they are saved with the config) and redraw."""
        self._config.render = settings
        self._render_current()

    def write_geometry_to(self, config: AppConfig) -> None:
        """Copy the current window rectangle into ``config``."""
        rect = self.geometry()
        config.window_x = rect.x()
        config.window_y = rect.y()
        config.window_width = rect.width()
        config.window_height = rect.height()

    def _build_menus(self) -> None:
        file_menu = self.menuBar().addMenu("&File")
        open_action = QAction("&Open File...", self)
        open_action.setShortcut(QKeySequence(QKeySequence.StandardKey.Open))
        open_action.triggered.connect(self._open_file)
        file_menu.addAction(open_action)
        file_menu.addSeparator()
        exit_action = QAction("E&xit", self)
        exit_action.setShortcut(QKeySequence(QKeySequence.StandardKey.Quit))
        exit_action.triggered.connect(self.close)
        file_menu.addAction(exit_action)

        view_menu = self.menuBar().addMenu("&View")
        settings_action = QAction("&Settings...", self)
        settings_action.setShortcut(QKeySequence("Ctrl+,"))
        settings_action.triggered.connect(self._open_settings)
        view_menu.addAction(settings_action)

        help_menu = self.menuBar().addMenu("&Help")
        about_action = QAction("&About Pixel2Glyph", self)
        about_action.triggered.connect(self._show_about)
        help_menu.addAction(about_action)

    def _open_file(self) -> None:
        name, _ = QFileDialog.getOpenFileName(
            self, "Open image", self._config.last_media_dir, IMAGE_FILTER
        )
        if not name:
            return
        path = Path(name)
        self._config.last_media_dir = str(path.parent)
        try:
            image = load_image(path)
        except ImageLoadError as exc:
            log.exception("Could not open %s", path)
            QMessageBox.warning(self, "Cannot open file", str(exc))
            return
        self.setWindowTitle(f"{path.name} - Pixel2Glyph {__version__}")
        self.show_image(image)

    def _open_settings(self) -> None:
        if self._settings_dialog is None:
            dialog = SettingsDialog(self._config.render, self)
            dialog.settings_changed.connect(self.apply_settings)
            self._settings_dialog = dialog
        self._settings_dialog.show()
        self._settings_dialog.raise_()
        self._settings_dialog.activateWindow()

    def _render_current(self) -> None:
        if self._image is None:
            return
        height, width, _ = self._image.shape
        started = time.perf_counter()
        try:
            frame = render_image(self._image, self._config.render, self.video_view.cell_aspect)
        except CharsetError as exc:
            log.exception("Unusable custom character set")
            QMessageBox.warning(
                self, "Invalid character set", f"{exc}\nUsing the Extended set instead."
            )
            self._config.render = replace(self._config.render, charset="extended")
            frame = render_image(self._image, self._config.render, self.video_view.cell_aspect)
        log.debug(
            "Rendered %dx%d image to %dx%d glyphs in %.1f ms",
            width, height, frame.cols, frame.rows, (time.perf_counter() - started) * 1000,
        )
        self.video_view.set_frame(frame)

    def _show_about(self) -> None:
        QMessageBox.about(
            self,
            "About Pixel2Glyph",
            f"Pixel2Glyph {__version__}\n\nRenders images as colored ASCII.\nWork in progress.",
        )
