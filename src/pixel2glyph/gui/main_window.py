"""Main application window. Opens images and videos and shows them as glyphs."""

from __future__ import annotations

import logging
import time
from dataclasses import replace
from pathlib import Path

import numpy as np
from PySide6.QtCore import Qt
from PySide6.QtGui import QAction, QCloseEvent, QKeyEvent, QKeySequence
from PySide6.QtWidgets import QFileDialog, QLabel, QMainWindow, QMessageBox, QToolBar

from pixel2glyph import __version__
from pixel2glyph.core.character_mapper import CharsetError
from pixel2glyph.core.decoder import DecodedFrame, MediaError
from pixel2glyph.core.image_loader import ImageLoadError, load_image
from pixel2glyph.core.pipeline import render_image
from pixel2glyph.core.settings import RenderSettings
from pixel2glyph.gui.settings_dialog import SettingsDialog
from pixel2glyph.gui.video_view import VideoView
from pixel2glyph.playback.player import VideoPlayer
from pixel2glyph.utils.config import AppConfig

log = logging.getLogger(__name__)

IMAGE_SUFFIXES = (".png", ".jpg", ".jpeg", ".bmp", ".gif", ".webp", ".tif", ".tiff")
VIDEO_SUFFIXES = (".mp4", ".m4v", ".mkv", ".webm", ".avi", ".mov", ".flv", ".wmv", ".mpg", ".mpeg", ".ts")


def _glob(suffixes: tuple[str, ...]) -> str:
    return " ".join(f"*{suffix}" for suffix in suffixes)


MEDIA_FILTER = (
    f"Media ({_glob(IMAGE_SUFFIXES + VIDEO_SUFFIXES)});;"
    f"Images ({_glob(IMAGE_SUFFIXES)});;Videos ({_glob(VIDEO_SUFFIXES)});;All files (*)"
)


class MainWindow(QMainWindow):
    """Top-level window. Restores its geometry from AppConfig."""

    def __init__(self, config: AppConfig) -> None:
        super().__init__()
        self._config = config
        self._image: np.ndarray | None = None
        self._settings_dialog: SettingsDialog | None = None
        self._was_maximized = False
        self.setWindowTitle(f"Pixel2Glyph {__version__}")
        self.setMinimumSize(480, 320)
        self.setGeometry(
            config.window_x, config.window_y, config.window_width, config.window_height
        )

        self.video_view = VideoView()
        self.setCentralWidget(self.video_view)
        self.player = VideoPlayer(self)
        self.player.frame_ready.connect(self._on_video_frame)
        self.player.failed.connect(self._on_video_failed)

        self._zoom_label = QLabel("Zoom 100%")
        self.statusBar().addPermanentWidget(self._zoom_label)
        self.video_view.zoom_changed.connect(self._on_zoom_changed)
        self.video_view.double_clicked.connect(self._toggle_fullscreen)
        self._build_menus()
        self._build_toolbar()

    def show_image(self, image: np.ndarray) -> None:
        """Convert ``image`` (uint8 RGB, height x width x 3) and display it, fitted to the window."""
        self.player.stop()
        self._image = image
        self.video_view.reset_zoom()
        self._render_current()

    def open_path(self, path: Path) -> None:
        """Open an image or video; show a message and keep running if it fails."""
        self._config.last_media_dir = str(path.parent)
        if path.suffix.lower() in IMAGE_SUFFIXES:
            self._open_image(path)
        else:
            self._open_video(path)

    def apply_settings(self, settings: RenderSettings) -> None:
        """Use ``settings`` from now on (they are saved with the config) and redraw."""
        self._config.render = settings
        self._render_current()

    def write_geometry_to(self, config: AppConfig) -> None:
        """Copy the normal (not maximized, not fullscreen) window rectangle into ``config``."""
        rect = self.normalGeometry() if self.isFullScreen() or self.isMaximized() else self.geometry()
        config.window_x = rect.x()
        config.window_y = rect.y()
        config.window_width = rect.width()
        config.window_height = rect.height()

    def closeEvent(self, event: QCloseEvent) -> None:  # noqa: N802 (Qt override)
        self.player.stop()
        super().closeEvent(event)

    def keyPressEvent(self, event: QKeyEvent) -> None:  # noqa: N802 (Qt override)
        if event.key() == Qt.Key.Key_Escape and self.isFullScreen():
            self.fullscreen_action.setChecked(False)
        else:
            super().keyPressEvent(event)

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
        self.zoom_in_action = QAction("Zoom In", self)
        self.zoom_in_action.setShortcut(QKeySequence(QKeySequence.StandardKey.ZoomIn))
        self.zoom_in_action.triggered.connect(self.video_view.zoom_in)
        self.zoom_out_action = QAction("Zoom Out", self)
        self.zoom_out_action.setShortcut(QKeySequence(QKeySequence.StandardKey.ZoomOut))
        self.zoom_out_action.triggered.connect(self.video_view.zoom_out)
        self.zoom_fit_action = QAction("Fit", self)
        self.zoom_fit_action.setShortcut(QKeySequence("Ctrl+0"))
        self.zoom_fit_action.triggered.connect(self.video_view.reset_zoom)
        self.fullscreen_action = QAction("Fullscreen", self)
        self.fullscreen_action.setCheckable(True)
        self.fullscreen_action.setShortcut(QKeySequence("F11"))
        self.fullscreen_action.toggled.connect(self._on_fullscreen_toggled)
        self.addAction(self.fullscreen_action)  # keeps F11 working while the menu bar is hidden
        for action in (self.zoom_in_action, self.zoom_out_action, self.zoom_fit_action):
            view_menu.addAction(action)
        view_menu.addSeparator()
        view_menu.addAction(self.fullscreen_action)
        view_menu.addSeparator()
        settings_action = QAction("&Settings...", self)
        settings_action.setShortcut(QKeySequence("Ctrl+,"))
        settings_action.triggered.connect(self._open_settings)
        view_menu.addAction(settings_action)

        help_menu = self.menuBar().addMenu("&Help")
        about_action = QAction("&About Pixel2Glyph", self)
        about_action.triggered.connect(self._show_about)
        help_menu.addAction(about_action)

    def _build_toolbar(self) -> None:
        self._toolbar = QToolBar("View", self)
        self._toolbar.setMovable(False)
        for action in (
            self.zoom_out_action, self.zoom_in_action, self.zoom_fit_action, self.fullscreen_action,
        ):
            self._toolbar.addAction(action)
        self.addToolBar(self._toolbar)

    def _open_file(self) -> None:
        name, _ = QFileDialog.getOpenFileName(
            self, "Open media", self._config.last_media_dir, MEDIA_FILTER
        )
        if name:
            self.open_path(Path(name))

    def _open_image(self, path: Path) -> None:
        try:
            image = load_image(path)
        except ImageLoadError as exc:
            log.exception("Could not open %s", path)
            QMessageBox.warning(self, "Cannot open file", str(exc))
            return
        self.setWindowTitle(f"{path.name} - Pixel2Glyph {__version__}")
        self.show_image(image)

    def _open_video(self, path: Path) -> None:
        try:
            self.player.open(path)
        except MediaError as exc:
            log.exception("Could not open %s", path)
            QMessageBox.warning(self, "Cannot open file", str(exc))
            return
        self.setWindowTitle(f"{path.name} - Pixel2Glyph {__version__}")
        self._image = None
        self.video_view.reset_zoom()
        self.player.play()

    def _on_video_frame(self, frame: DecodedFrame) -> None:
        self._image = frame.image
        self._render_current(log_timing=False)

    def _on_video_failed(self, message: str) -> None:
        QMessageBox.warning(self, "Playback error", message)

    def _on_zoom_changed(self, zoom: float) -> None:
        self._zoom_label.setText(f"Zoom {zoom * 100:.0f}%")

    def _on_fullscreen_toggled(self, on: bool) -> None:
        chrome = (self.menuBar(), self.statusBar(), self._toolbar)
        if on:
            self._was_maximized = self.isMaximized()
            for part in chrome:
                part.hide()
            self.showFullScreen()
        else:
            for part in chrome:
                part.show()
            if self._was_maximized:
                self.showMaximized()
            else:
                self.showNormal()

    def _toggle_fullscreen(self) -> None:
        self.fullscreen_action.setChecked(not self.fullscreen_action.isChecked())

    def _open_settings(self) -> None:
        if self._settings_dialog is None:
            dialog = SettingsDialog(self._config.render, self)
            dialog.settings_changed.connect(self.apply_settings)
            self._settings_dialog = dialog
        self._settings_dialog.show()
        self._settings_dialog.raise_()
        self._settings_dialog.activateWindow()

    def _render_current(self, log_timing: bool = True) -> None:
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
        if log_timing:
            log.debug(
                "Rendered %dx%d image to %dx%d glyphs in %.1f ms",
                width, height, frame.cols, frame.rows, (time.perf_counter() - started) * 1000,
            )
        self.video_view.set_frame(frame)

    def _show_about(self) -> None:
        QMessageBox.about(
            self,
            "About Pixel2Glyph",
            f"Pixel2Glyph {__version__}\n\nRenders images and video as colored ASCII.\n"
            "Work in progress.",
        )
