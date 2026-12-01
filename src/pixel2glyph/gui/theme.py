"""Dark theme: Fusion style with a terminal-green accent."""

from __future__ import annotations

from PySide6.QtGui import QColor, QPalette
from PySide6.QtWidgets import QApplication

_ACCENT = QColor(74, 222, 128)
_BACKGROUND = QColor(18, 18, 20)
_SURFACE = QColor(28, 28, 32)
_TEXT = QColor(220, 220, 220)
_MUTED = QColor(120, 120, 128)


def apply_dark_theme(app: QApplication) -> None:
    """Apply a dark Fusion palette to the whole application."""
    app.setStyle("Fusion")
    palette = QPalette()
    palette.setColor(QPalette.ColorRole.Window, _BACKGROUND)
    palette.setColor(QPalette.ColorRole.WindowText, _TEXT)
    palette.setColor(QPalette.ColorRole.Base, _SURFACE)
    palette.setColor(QPalette.ColorRole.AlternateBase, _BACKGROUND)
    palette.setColor(QPalette.ColorRole.Text, _TEXT)
    palette.setColor(QPalette.ColorRole.Button, _SURFACE)
    palette.setColor(QPalette.ColorRole.ButtonText, _TEXT)
    palette.setColor(QPalette.ColorRole.ToolTipBase, _SURFACE)
    palette.setColor(QPalette.ColorRole.ToolTipText, _TEXT)
    palette.setColor(QPalette.ColorRole.PlaceholderText, _MUTED)
    palette.setColor(QPalette.ColorRole.Highlight, _ACCENT)
    palette.setColor(QPalette.ColorRole.HighlightedText, _BACKGROUND)
    palette.setColor(QPalette.ColorRole.Link, _ACCENT)
    palette.setColor(QPalette.ColorGroup.Disabled, QPalette.ColorRole.Text, _MUTED)
    palette.setColor(QPalette.ColorGroup.Disabled, QPalette.ColorRole.ButtonText, _MUTED)
    app.setPalette(palette)
