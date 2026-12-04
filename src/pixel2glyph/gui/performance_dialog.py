"""Performance dialog: processing options and live statistics."""

from __future__ import annotations

from collections.abc import Callable

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtGui import QFontDatabase, QHideEvent, QShowEvent
from PySide6.QtWidgets import (
    QCheckBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QLabel,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from pixel2glyph.core.perf import MAX_BUFFER, MAX_THREADS, PerformanceSettings, StallProbe

_STATS_MS = 500  # how often the statistics refresh while the dialog is visible
_PROBE_MS = 10  # timer used to measure GUI stalls

Rows = Callable[[], list[tuple[str, str]]]


class PerformanceDialog(QDialog):
    """Edits PerformanceSettings and shows live statistics.

    ``rows`` returns the (name, value) statistics lines. Emits
    ``settings_changed`` after every edit. The timers run only while the dialog
    is visible, so it costs nothing when closed.
    """

    settings_changed = Signal(object)

    def __init__(
        self,
        settings: PerformanceSettings,
        hardware: tuple[str, ...],
        rows: Rows,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle("Pixel2Glyph performance")
        self._rows = rows
        self._probe = StallProbe(interval=_PROBE_MS / 1000)

        self.threads = QSpinBox()
        self.threads.setRange(0, MAX_THREADS)
        self.threads.setSpecialValueText("Auto")
        self.threads.setToolTip("Render threads. Auto uses up to 4.")
        self.buffer = QSpinBox()
        self.buffer.setRange(1, MAX_BUFFER)
        self.buffer.setToolTip("Decoded frames queued ahead. Applies from the next play or seek.")
        self.adaptive = QCheckBox("Adaptive resolution (shrink the grid when rendering falls behind)")
        self.hardware = QCheckBox()
        if hardware:
            self.hardware.setText(f"Hardware decoding (this build knows: {', '.join(hardware)})")
            self.hardware.setToolTip(
                "Tried on the next play or seek. Falls back to software if the device fails."
            )
        else:
            self.hardware.setText("Hardware decoding (not available in this PyAV build)")
            self.hardware.setEnabled(False)

        form = QFormLayout()
        form.addRow("Max render threads", self.threads)
        form.addRow("Frame buffer (frames)", self.buffer)
        form.addRow("", self.adaptive)
        form.addRow("", self.hardware)

        self.stats = QLabel()
        self.stats.setFont(QFontDatabase.systemFont(QFontDatabase.SystemFont.FixedFont))
        self.stats.setMinimumWidth(360)
        self.stats.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)

        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        buttons.rejected.connect(self.reject)

        layout = QVBoxLayout(self)
        layout.addLayout(form)
        layout.addWidget(QLabel("Statistics"))
        layout.addWidget(self.stats)
        layout.addWidget(buttons)

        self._load(settings)
        self.threads.valueChanged.connect(self._on_changed)
        self.buffer.valueChanged.connect(self._on_changed)
        self.adaptive.toggled.connect(self._on_changed)
        self.hardware.toggled.connect(self._on_changed)

        self._stats_timer = QTimer(self)
        self._stats_timer.setInterval(_STATS_MS)
        self._stats_timer.timeout.connect(self._refresh)
        self._probe_timer = QTimer(self)
        self._probe_timer.setInterval(_PROBE_MS)
        self._probe_timer.timeout.connect(self._probe.tick)

    def settings(self) -> PerformanceSettings:
        """The settings the widgets show now."""
        return PerformanceSettings(
            max_threads=self.threads.value(),
            frame_buffer=self.buffer.value(),
            adaptive_resolution=self.adaptive.isChecked(),
            hardware_decode=self.hardware.isChecked() and self.hardware.isEnabled(),
        )

    def format_stats(self) -> str:
        """The statistics text: the window's rows plus the longest GUI stall."""
        rows = [*self._rows(), ("GUI stall (10 s)", f"{self._probe.longest_stall() * 1000:.0f} ms")]
        return "\n".join(f"{name:<18}{value}" for name, value in rows)

    def showEvent(self, event: QShowEvent) -> None:  # noqa: N802 (Qt override)
        super().showEvent(event)
        self._probe = StallProbe(interval=_PROBE_MS / 1000)
        self._stats_timer.start()
        self._probe_timer.start()
        self._refresh()

    def hideEvent(self, event: QHideEvent) -> None:  # noqa: N802 (Qt override)
        self._stats_timer.stop()
        self._probe_timer.stop()
        super().hideEvent(event)

    def _load(self, settings: PerformanceSettings) -> None:
        self.threads.setValue(settings.max_threads)
        self.buffer.setValue(settings.frame_buffer)
        self.adaptive.setChecked(settings.adaptive_resolution)
        self.hardware.setChecked(settings.hardware_decode and self.hardware.isEnabled())

    def _refresh(self) -> None:
        self.stats.setText(self.format_stats())

    def _on_changed(self, *_args: object) -> None:
        self.settings_changed.emit(self.settings())
