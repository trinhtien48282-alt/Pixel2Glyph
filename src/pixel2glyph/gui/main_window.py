"""Main application window: opens images and videos, plays them, shows them as glyphs."""

from __future__ import annotations

import logging
import time
from dataclasses import replace
from datetime import datetime
from pathlib import Path

import numpy as np
from PySide6.QtCore import QObject, Qt, Signal
from PySide6.QtGui import (
    QAction,
    QActionGroup,
    QCloseEvent,
    QDragEnterEvent,
    QDropEvent,
    QKeyEvent,
    QKeySequence,
)
from PySide6.QtWidgets import (
    QFileDialog,
    QLabel,
    QMainWindow,
    QMessageBox,
    QToolBar,
    QVBoxLayout,
    QWidget,
)

from pixel2glyph import __version__
from pixel2glyph.core.character_mapper import CharsetError, get_glyphs
from pixel2glyph.core.decoder import DecodedFrame, MediaError, hardware_devices
from pixel2glyph.core.image_loader import ImageLoadError, load_image
from pixel2glyph.core.perf import (
    AdaptiveScale,
    FrameGate,
    PerfStats,
    PerformanceSettings,
    effective_fps,
)
from pixel2glyph.core.pipeline import render_image
from pixel2glyph.core.render_pool import RenderPool, RenderResult
from pixel2glyph.core.settings import RenderSettings
from pixel2glyph.gui.controls import ControlBar
from pixel2glyph.gui.performance_dialog import PerformanceDialog
from pixel2glyph.gui.settings_dialog import SettingsDialog
from pixel2glyph.gui.video_view import VideoView
from pixel2glyph.playback.player import SPEEDS, VideoPlayer
from pixel2glyph.playback.playlist import Playlist, scan_folder
from pixel2glyph.utils.config import AppConfig

log = logging.getLogger(__name__)

IMAGE_SUFFIXES = (".png", ".jpg", ".jpeg", ".bmp", ".gif", ".webp", ".tif", ".tiff")
VIDEO_SUFFIXES = (".mp4", ".m4v", ".mkv", ".webm", ".avi", ".mov", ".flv", ".wmv", ".mpg", ".mpeg", ".ts")
_SEEK_SECONDS = 5.0
_VOLUME_STEP = 5
_MAX_LEAD = 0.15  # most the player releases frames early to cover render time, seconds
_BUDGET_SHARE = 0.85  # share of the threads' time adaptive resolution plans to use


class _Relay(QObject):
    """Carries render results from worker threads to the GUI thread (queued signal)."""

    result = Signal(object)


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
        self._perf_dialog: PerformanceDialog | None = None
        self._stats = PerfStats()
        self._gate = FrameGate()
        self._adaptive = AdaptiveScale()
        self._glyph_key: tuple[str, str] | None = None
        self._glyphs_cache = ""
        self._dropped_carry = 0
        self.playlist = Playlist()
        self.setWindowTitle(f"Pixel2Glyph {__version__}")
        self.setMinimumSize(480, 320)
        self.setGeometry(
            config.window_x, config.window_y, config.window_width, config.window_height
        )
        self.setAcceptDrops(True)

        self.video_view = VideoView()
        self.controls = ControlBar()
        central = QWidget()
        layout = QVBoxLayout(central)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        layout.addWidget(self.video_view, 1)
        layout.addWidget(self.controls)
        self.setCentralWidget(central)

        self.player = VideoPlayer(self)
        self.player.frame_ready.connect(self._on_video_frame)
        self.player.failed.connect(self._on_video_failed)
        self.player.finished.connect(self._on_finished)
        self.player.audio_failed.connect(self._on_audio_failed)
        self.player.state_changed.connect(self.controls.set_state)
        self.player.position_changed.connect(self.controls.set_position)
        self.player.set_buffer(config.performance.frame_buffer)
        self.player.set_hardware(config.performance.hardware_decode)

        self._relay = _Relay(self)
        self._relay.result.connect(self._on_rendered)
        self._pool = RenderPool(config.performance.thread_count(), self._relay.result.emit)

        self._zoom_label = QLabel("Zoom 100%")
        self.statusBar().addPermanentWidget(self._zoom_label)
        self.video_view.zoom_changed.connect(self._on_zoom_changed)
        self.video_view.double_clicked.connect(self._toggle_fullscreen)
        self._build_menus()
        self._build_toolbar()
        self._connect_controls()
        self._show_navigation()

    def show_image(self, image: np.ndarray) -> None:
        """Convert ``image`` (uint8 RGB, height x width x 3) and display it, fitted to the window."""
        self.player.close()
        self._reset_stream()
        self._image = image
        self.video_view.reset_zoom()
        self._render_current()

    def open_path(self, path: Path) -> None:
        """Open one image or video (replacing the playlist); show a message if it fails."""
        self.open_paths([path])

    def open_paths(self, paths: list[Path]) -> None:
        """Replace the playlist with ``paths`` (folders contribute their videos) and open the first."""
        found: list[Path] = []
        for path in paths:
            if path.is_dir():
                try:
                    found.extend(scan_folder(path, VIDEO_SUFFIXES))
                except OSError as exc:
                    log.exception("Cannot read folder %s", path)
                    QMessageBox.warning(self, "Cannot open folder", f"{path}: {exc}")
                    return
            else:
                found.append(path)
        if not found:
            QMessageBox.information(self, "Nothing to open", "No supported video files found.")
            return
        self.playlist.set(found)
        self._open_current()

    def apply_settings(self, settings: RenderSettings) -> None:
        """Use ``settings`` from now on (they are saved with the config) and redraw."""
        self._config.render = settings
        self._pool.invalidate()
        self._render_current()

    def apply_performance(self, settings: PerformanceSettings) -> None:
        """Use ``settings`` from now on. Thread count applies at once; buffer and hardware at the next play or seek."""
        old = self._config.performance
        self._config.performance = settings
        if settings.thread_count() != old.thread_count():
            self._dropped_carry += self._pool.dropped
            self._pool.shutdown()
            self._pool = RenderPool(settings.thread_count(), self._relay.result.emit)
        if not settings.adaptive_resolution:
            self._adaptive.reset()
        self.player.set_buffer(settings.frame_buffer)
        self.player.set_hardware(settings.hardware_decode)

    def write_geometry_to(self, config: AppConfig) -> None:
        """Copy the normal (not maximized, not fullscreen) window rectangle into ``config``."""
        rect = self.normalGeometry() if self.isFullScreen() or self.isMaximized() else self.geometry()
        config.window_x = rect.x()
        config.window_y = rect.y()
        config.window_width = rect.width()
        config.window_height = rect.height()

    def closeEvent(self, event: QCloseEvent) -> None:  # noqa: N802 (Qt override)
        self.player.close()
        self._pool.shutdown()
        super().closeEvent(event)

    def keyPressEvent(self, event: QKeyEvent) -> None:  # noqa: N802 (Qt override)
        if event.key() == Qt.Key.Key_Escape and self.isFullScreen():
            self.fullscreen_action.setChecked(False)
        else:
            super().keyPressEvent(event)

    def dragEnterEvent(self, event: QDragEnterEvent) -> None:  # noqa: N802 (Qt override)
        if event.mimeData().hasUrls():
            event.acceptProposedAction()

    def dropEvent(self, event: QDropEvent) -> None:  # noqa: N802 (Qt override)
        paths = [Path(url.toLocalFile()) for url in event.mimeData().urls() if url.isLocalFile()]
        if paths:
            event.acceptProposedAction()
            self.open_paths(paths)

    def _action(self, text, slot, shortcut=None, checkable: bool = False) -> QAction:
        """Make an action. It is also added to the window so its key works with the menu bar hidden."""
        action = QAction(text, self)
        if shortcut is not None:
            action.setShortcut(QKeySequence(shortcut))
        if checkable:
            action.setCheckable(True)
            action.toggled.connect(slot)
        else:
            action.triggered.connect(slot)
        self.addAction(action)
        return action

    def _build_menus(self) -> None:
        bar = self.menuBar()
        file_menu = bar.addMenu("&File")
        file_menu.addAction(
            self._action("&Open File...", self._open_file, QKeySequence.StandardKey.Open)
        )
        file_menu.addAction(self._action("Open Fo&lder...", self._open_folder, "Ctrl+Shift+O"))
        file_menu.addSeparator()
        file_menu.addAction(self._action("Save &Screenshot...", self._save_screenshot, "Ctrl+S"))
        file_menu.addSeparator()
        file_menu.addAction(self._action("E&xit", self.close, QKeySequence.StandardKey.Quit))

        play_menu = bar.addMenu("&Playback")
        play_menu.addAction(self._action("&Play/Pause", self.player.toggle, "Space"))
        play_menu.addAction(self._action("&Stop", self.player.stop, "S"))
        play_menu.addAction(self._action("Pre&vious", self._previous, "P"))
        play_menu.addAction(self._action("&Next", self._next, "N"))
        play_menu.addSeparator()
        speed_menu = play_menu.addMenu("Playback S&peed")
        speed_group = QActionGroup(self)
        self._speed_actions: dict[float, QAction] = {}
        for speed in SPEEDS:
            action = QAction(f"{speed:g}x", self)
            action.setCheckable(True)
            action.setChecked(speed == 1.0)
            action.triggered.connect(lambda _checked=False, s=speed: self._apply_speed(s))
            speed_group.addAction(action)
            speed_menu.addAction(action)
            self._speed_actions[speed] = action
        self.loop_action = self._action("&Loop", self._set_loop, "L", checkable=True)
        play_menu.addAction(self.loop_action)
        play_menu.addSeparator()
        play_menu.addAction(
            self._action("Seek &Back 5 s", lambda: self._seek_relative(-_SEEK_SECONDS), "Left")
        )
        play_menu.addAction(
            self._action("Seek &Forward 5 s", lambda: self._seek_relative(_SEEK_SECONDS), "Right")
        )
        play_menu.addAction(
            self._action("Frame Step Bac&k", lambda: self.player.step(False), ",")
        )
        play_menu.addAction(
            self._action("Frame Step For&ward", lambda: self.player.step(True), ".")
        )
        play_menu.addSeparator()
        play_menu.addAction(
            self._action("Volume &Up", lambda: self.controls.nudge_volume(_VOLUME_STEP), "Up")
        )
        play_menu.addAction(
            self._action("Volume &Down", lambda: self.controls.nudge_volume(-_VOLUME_STEP), "Down")
        )
        play_menu.addAction(self._action("&Mute", self.controls.toggle_mute, "M"))

        view_menu = bar.addMenu("&View")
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
        performance_action = QAction("&Performance...", self)
        performance_action.setShortcut(QKeySequence("Ctrl+Shift+P"))
        performance_action.triggered.connect(self._open_performance)
        view_menu.addAction(performance_action)

        help_menu = bar.addMenu("&Help")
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

    def _connect_controls(self) -> None:
        bar = self.controls
        bar.play_pause_clicked.connect(self.player.toggle)
        bar.stop_clicked.connect(self.player.stop)
        bar.previous_clicked.connect(self._previous)
        bar.next_clicked.connect(self._next)
        bar.seek_requested.connect(self.player.seek)
        bar.volume_changed.connect(self.player.set_volume)
        bar.mute_toggled.connect(self.player.set_muted)
        bar.speed_changed.connect(self._apply_speed)
        bar.loop_toggled.connect(self.loop_action.setChecked)
        bar.fullscreen_clicked.connect(self._toggle_fullscreen)

    def _open_file(self) -> None:
        name, _ = QFileDialog.getOpenFileName(
            self, "Open media", self._config.last_media_dir, MEDIA_FILTER
        )
        if name:
            self.open_path(Path(name))

    def _open_folder(self) -> None:
        name = QFileDialog.getExistingDirectory(
            self, "Open folder of videos", self._config.last_media_dir
        )
        if name:
            self.open_paths([Path(name)])

    def _open_current(self) -> None:
        """Open the playlist's current item."""
        path = self.playlist.current
        if path is None:
            return
        self._config.last_media_dir = str(path.parent)
        if path.suffix.lower() in IMAGE_SUFFIXES:
            self._open_image(path)
        else:
            self._open_video(path)
        self._show_navigation()

    def _open_image(self, path: Path) -> None:
        try:
            image = load_image(path)
        except ImageLoadError as exc:
            log.exception("Could not open %s", path)
            QMessageBox.warning(self, "Cannot open file", str(exc))
            return
        self.setWindowTitle(f"{path.name} - Pixel2Glyph {__version__}")
        self.controls.clear_media()
        self.show_image(image)

    def _open_video(self, path: Path) -> None:
        try:
            info = self.player.open(path)
        except MediaError as exc:
            log.exception("Could not open %s", path)
            self.controls.clear_media()
            QMessageBox.warning(self, "Cannot open file", str(exc))
            return
        self.setWindowTitle(f"{path.name} - Pixel2Glyph {__version__}")
        self._reset_stream()
        self._image = None
        self.video_view.reset_zoom()
        self.controls.set_media(info.duration)
        self.player.play()

    def _show_navigation(self) -> None:
        self.controls.set_navigation(self.playlist.has_previous, self.playlist.has_next)

    def _previous(self) -> None:
        if self.playlist.previous() is not None:
            self._open_current()

    def _next(self) -> None:
        if self.playlist.next() is not None:
            self._open_current()

    def _on_finished(self) -> None:
        self._next()  # play on through the playlist; nothing happens after the last item

    def _seek_relative(self, delta: float) -> None:
        if self.player.info is not None:
            self.player.seek(self.player.position + delta)

    def _apply_speed(self, speed: float) -> None:
        self.player.set_speed(speed)
        self.controls.set_speed(speed)
        self._speed_actions[speed].setChecked(True)

    def _set_loop(self, loop: bool) -> None:
        self.player.set_loop(loop)
        self.controls.set_loop(loop)

    def _save_screenshot(self) -> None:
        """Save the viewport as painted (current frame, zoom and window size) to a PNG."""
        if self.video_view.frame is None:
            QMessageBox.information(self, "Screenshot", "Nothing to capture. Open media first.")
            return
        folder = Path(self._config.last_media_dir) if self._config.last_media_dir else Path.home()
        suggestion = folder / f"pixel2glyph-{datetime.now():%Y%m%d-%H%M%S}.png"
        name, _ = QFileDialog.getSaveFileName(
            self, "Save screenshot", str(suggestion), "PNG image (*.png)"
        )
        if not name:
            return
        path = Path(name)
        if path.suffix.lower() != ".png":
            path = path.with_name(path.name + ".png")
        if not self.video_view.grab().save(str(path), "PNG"):
            log.error("Could not write screenshot %s", path)
            QMessageBox.warning(self, "Screenshot failed", f"Could not write {path}.")

    def _on_video_frame(self, frame: DecodedFrame) -> None:
        self._image = frame.image
        info = self.player.info
        source_fps = info.fps if info is not None else 0.0
        if self.player.playing and not self._gate.accept(self._config.render.fps, source_fps):
            return  # the FPS setting asks for fewer frames than the source has
        glyphs = self._glyphs()  # may change the settings (unusable custom set): read them after
        render = self._config.render
        perf = self._config.performance
        scale = self._adaptive.scale if perf.adaptive_resolution else 1.0
        self._pool.submit(frame.image, render, self.video_view.cell_aspect, glyphs, scale)

    def _on_rendered(self, result: RenderResult) -> None:
        if result.error is not None or result.frame is None:
            self.statusBar().showMessage(f"Render failed: {result.error}", 5000)
            return
        self.video_view.set_frame(result.frame)
        self._stats.record_shown()
        self._stats.record_render(result.ms)
        self.player.lead = min(_MAX_LEAD, self._stats.process_ms / 1000.0)
        if self._config.performance.adaptive_resolution:
            info = self.player.info
            fps = effective_fps(self._config.render.fps, info.fps if info is not None else 0.0)
            budget = 1000.0 / fps * self._pool.threads * _BUDGET_SHARE
            if self._adaptive.observe(result.ms, budget):
                log.info("Grid scale is now %.0f%%", self._adaptive.scale * 100)

    def _reset_stream(self) -> None:
        """Forget renders and measurements of the previous media."""
        self._pool.invalidate()
        self._stats.reset()
        self._adaptive.reset()
        self.player.lead = 0.0

    def _glyphs(self) -> str:
        """Glyphs for the current settings, resolved once per change. An unusable custom set falls back to Extended."""
        render = self._config.render
        key = (render.charset, render.custom_charset)
        if key != self._glyph_key:
            try:
                self._glyphs_cache = get_glyphs(*key)
            except CharsetError as exc:
                log.exception("Unusable custom character set")
                QMessageBox.warning(
                    self, "Invalid character set", f"{exc}\nUsing the Extended set instead."
                )
                self._config.render = replace(render, charset="extended")
                return self._glyphs()
            self._glyph_key = key
        return self._glyphs_cache

    def _on_video_failed(self, message: str) -> None:
        QMessageBox.warning(self, "Playback error", message)

    def _on_audio_failed(self, message: str) -> None:
        self.statusBar().showMessage(f"Playing without audio: {message}", 10000)

    def _on_zoom_changed(self, zoom: float) -> None:
        self._zoom_label.setText(f"Zoom {zoom * 100:.0f}%")

    def _on_fullscreen_toggled(self, on: bool) -> None:
        chrome = (self.menuBar(), self.statusBar(), self._toolbar, self.controls)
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

    def _open_performance(self) -> None:
        if self._perf_dialog is None:
            dialog = PerformanceDialog(
                self._config.performance, hardware_devices(), self._stats_rows, self
            )
            dialog.settings_changed.connect(self.apply_performance)
            self._perf_dialog = dialog
        self._perf_dialog.show()
        self._perf_dialog.raise_()
        self._perf_dialog.activateWindow()

    def _stats_rows(self) -> list[tuple[str, str]]:
        info = self.player.info
        frame = self.video_view.frame
        dropped = self.player.dropped + self._dropped_carry + self._pool.dropped
        grid = f"{frame.cols} x {frame.rows}" if frame is not None else "-"
        if self._config.performance.adaptive_resolution and self._adaptive.scale < 1.0:
            grid += f" (scaled to {self._adaptive.scale * 100:.0f}%)"
        return [
            ("Render FPS", f"{self._stats.render_fps:.1f}"),
            ("Source FPS", f"{info.fps:.2f}" if info is not None and info.fps > 0 else "-"),
            ("Process time", f"{self._stats.process_ms:.1f} ms/frame"),
            ("Dropped frames", str(dropped)),
            ("Backend", f"CPU (NumPy), {self._pool.threads} thread(s)"),
            ("Decoder", self._decoder_text()),
            ("Character grid", grid),
        ]

    def _decoder_text(self) -> str:
        if self.player.info is None:
            return "-"
        if self.player.hw_decoder:
            return f"hardware ({self.player.hw_decoder})"
        if self._config.performance.hardware_decode:
            return "software (hardware decoding did not start)"
        return "software"

    def _render_current(self, log_timing: bool = True) -> None:
        if self._image is None:
            return
        height, width, _ = self._image.shape
        started = time.perf_counter()
        glyphs = self._glyphs()
        frame = render_image(
            self._image, self._config.render, self.video_view.cell_aspect, glyphs=glyphs
        )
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
