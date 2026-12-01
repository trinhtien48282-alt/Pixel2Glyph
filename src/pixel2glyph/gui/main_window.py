"""Main application window. Phase 0: shell only, no media yet."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtGui import QAction, QKeySequence
from PySide6.QtWidgets import QLabel, QMainWindow, QMessageBox

from pixel2glyph import __version__
from pixel2glyph.utils.config import AppConfig


class MainWindow(QMainWindow):
    """Top-level window. Restores its geometry from AppConfig."""

    def __init__(self, config: AppConfig) -> None:
        super().__init__()
        self.setWindowTitle(f"Pixel2Glyph {__version__}")
        self.setMinimumSize(480, 320)
        self.setGeometry(
            config.window_x, config.window_y, config.window_width, config.window_height
        )

        label = QLabel("Pixel2Glyph\nNo media open.")
        label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.setCentralWidget(label)
        self._build_menus()

    def write_geometry_to(self, config: AppConfig) -> None:
        """Copy the current window rectangle into ``config``."""
        rect = self.geometry()
        config.window_x = rect.x()
        config.window_y = rect.y()
        config.window_width = rect.width()
        config.window_height = rect.height()

    def _build_menus(self) -> None:
        file_menu = self.menuBar().addMenu("&File")
        exit_action = QAction("E&xit", self)
        exit_action.setShortcut(QKeySequence(QKeySequence.StandardKey.Quit))
        exit_action.triggered.connect(self.close)
        file_menu.addAction(exit_action)

        help_menu = self.menuBar().addMenu("&Help")
        about_action = QAction("&About Pixel2Glyph", self)
        about_action.triggered.connect(self._show_about)
        help_menu.addAction(about_action)

    def _show_about(self) -> None:
        QMessageBox.about(
            self,
            "About Pixel2Glyph",
            f"Pixel2Glyph {__version__}\n\nRenders video as colored ASCII.\nWork in progress.",
        )
