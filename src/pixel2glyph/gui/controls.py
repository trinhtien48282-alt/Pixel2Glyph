"""Playback control bar: transport buttons, seek bar, time, volume, speed, loop, fullscreen."""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QComboBox,
    QHBoxLayout,
    QLabel,
    QSlider,
    QStyle,
    QStyleOptionSlider,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from pixel2glyph.playback.player import SPEEDS, PlayerState

_SEEK_STEPS_PER_SECOND = 1000  # seek slider resolution
_NO_TIME = "--:--"


def format_time(seconds: float) -> str:
    """Format as ``m:ss``, or ``h:mm:ss`` from one hour up."""
    total = max(0, int(seconds))
    hours, rest = divmod(total, 3600)
    minutes, secs = divmod(rest, 60)
    if hours:
        return f"{hours}:{minutes:02d}:{secs:02d}"
    return f"{minutes}:{secs:02d}"


class SeekSlider(QSlider):
    """Horizontal slider whose groove jumps to the clicked position."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(Qt.Orientation.Horizontal, parent)

    def mousePressEvent(self, event) -> None:  # noqa: N802 (Qt override)
        if event.button() == Qt.MouseButton.LeftButton and self.maximum() > self.minimum():
            option = QStyleOptionSlider()
            self.initStyleOption(option)
            style = self.style()
            groove = style.subControlRect(
                QStyle.ComplexControl.CC_Slider, option, QStyle.SubControl.SC_SliderGroove, self
            )
            handle = style.subControlRect(
                QStyle.ComplexControl.CC_Slider, option, QStyle.SubControl.SC_SliderHandle, self
            )
            span = groove.width() - handle.width()
            offset = int(event.position().x()) - groove.x() - handle.width() // 2
            self.setValue(
                QStyle.sliderValueFromPosition(self.minimum(), self.maximum(), offset, span)
            )
        super().mousePressEvent(event)  # now the handle is under the cursor: drag works


class ControlBar(QWidget):
    """Buttons and sliders only; it holds no playback logic.

    The window connects the signals to the player and feeds state back through
    ``set_state``, ``set_position``, ``set_media`` and ``clear_media``.
    """

    play_pause_clicked = Signal()
    stop_clicked = Signal()
    previous_clicked = Signal()
    next_clicked = Signal()
    seek_requested = Signal(float)  # seconds, emitted when the seek handle is released
    volume_changed = Signal(float)  # 0 to 1
    mute_toggled = Signal(bool)
    speed_changed = Signal(float)
    loop_toggled = Signal(bool)
    fullscreen_clicked = Signal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._has_media = False
        pix = QStyle.StandardPixmap
        icon = self.style().standardIcon
        self._play_icon = icon(pix.SP_MediaPlay)
        self._pause_icon = icon(pix.SP_MediaPause)
        self._volume_icon = icon(pix.SP_MediaVolume)
        self._muted_icon = icon(pix.SP_MediaVolumeMuted)

        self.previous_button = self._tool(pix.SP_MediaSkipBackward, "Previous (P)")
        self.play_button = self._tool(pix.SP_MediaPlay, "Play (Space)")
        self.stop_button = self._tool(pix.SP_MediaStop, "Stop (S)")
        self.next_button = self._tool(pix.SP_MediaSkipForward, "Next (N)")
        self.fullscreen_button = self._tool(pix.SP_TitleBarMaxButton, "Fullscreen (F11)")
        self.mute_button = self._tool(pix.SP_MediaVolume, "Mute (M)")
        self.mute_button.setCheckable(True)
        self.loop_button = QToolButton()
        self.loop_button.setText("Loop")
        self.loop_button.setToolTip("Loop the current video (L)")
        self.loop_button.setCheckable(True)

        self.speed_combo = QComboBox()
        for speed in SPEEDS:
            self.speed_combo.addItem(f"{speed:g}x", speed)
        self.speed_combo.setCurrentIndex(self.speed_combo.findData(1.0))
        self.speed_combo.setToolTip("Playback speed (audio is silent at any speed but 1x)")

        self.volume_slider = QSlider(Qt.Orientation.Horizontal)
        self.volume_slider.setRange(0, 100)
        self.volume_slider.setValue(100)
        self.volume_slider.setFixedWidth(90)
        self.volume_slider.setToolTip("Volume (Up / Down)")

        self.seek_slider = SeekSlider()
        self.elapsed = QLabel(format_time(0))
        self.total = QLabel(_NO_TIME)
        for label in (self.elapsed, self.total):
            label.setMinimumWidth(52)
        self.elapsed.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)

        top = QHBoxLayout()
        top.addWidget(self.elapsed)
        top.addWidget(self.seek_slider, 1)
        top.addWidget(self.total)
        bottom = QHBoxLayout()
        for button in (self.previous_button, self.play_button, self.stop_button, self.next_button):
            bottom.addWidget(button)
        bottom.addStretch(1)
        for widget in (
            self.loop_button, self.speed_combo, self.mute_button,
            self.volume_slider, self.fullscreen_button,
        ):
            bottom.addWidget(widget)
        root = QVBoxLayout(self)
        root.setContentsMargins(8, 4, 8, 6)
        root.addLayout(top)
        root.addLayout(bottom)

        # Keys belong to the window's shortcuts: a focused button would also react to Space.
        for child in self.findChildren(QWidget):
            child.setFocusPolicy(Qt.FocusPolicy.NoFocus)

        self.play_button.clicked.connect(lambda: self.play_pause_clicked.emit())
        self.stop_button.clicked.connect(lambda: self.stop_clicked.emit())
        self.previous_button.clicked.connect(lambda: self.previous_clicked.emit())
        self.next_button.clicked.connect(lambda: self.next_clicked.emit())
        self.fullscreen_button.clicked.connect(lambda: self.fullscreen_clicked.emit())
        self.mute_button.toggled.connect(self._on_mute)
        self.loop_button.toggled.connect(self.loop_toggled)
        self.speed_combo.currentIndexChanged.connect(
            lambda: self.speed_changed.emit(self.speed_combo.currentData())
        )
        self.volume_slider.valueChanged.connect(lambda v: self.volume_changed.emit(v / 100.0))
        self.seek_slider.valueChanged.connect(self._on_seek_value)
        self.seek_slider.sliderReleased.connect(
            lambda: self.seek_requested.emit(self.seek_slider.value() / _SEEK_STEPS_PER_SECOND)
        )
        self.set_navigation(False, False)
        self.clear_media()

    def set_media(self, duration: float | None) -> None:
        """A video is open. ``duration`` None (unknown) disables the seek bar."""
        self._has_media = True
        top = int(duration * _SEEK_STEPS_PER_SECOND) if duration else 0
        self.seek_slider.setRange(0, top)
        self.seek_slider.setValue(0)
        self.seek_slider.setEnabled(top > 0)
        self.elapsed.setText(format_time(0))
        self.total.setText(format_time(duration) if duration else _NO_TIME)
        self.play_button.setEnabled(True)

    def clear_media(self) -> None:
        """Nothing seekable is open (no media, or a still image)."""
        self._has_media = False
        self.seek_slider.setRange(0, 0)
        self.seek_slider.setEnabled(False)
        self.elapsed.setText(format_time(0))
        self.total.setText(_NO_TIME)
        self.play_button.setEnabled(False)
        self.stop_button.setEnabled(False)
        self.set_state(PlayerState.STOPPED)

    def set_state(self, state: PlayerState) -> None:
        """Show the player state on the play and stop buttons."""
        playing = state is PlayerState.PLAYING
        self.play_button.setIcon(self._pause_icon if playing else self._play_icon)
        self.play_button.setToolTip("Pause (Space)" if playing else "Play (Space)")
        self.stop_button.setEnabled(self._has_media and state is not PlayerState.STOPPED)

    def set_position(self, seconds: float) -> None:
        """Move the seek handle and time label, unless the user is dragging it."""
        if self.seek_slider.isSliderDown():
            return
        value = int(seconds * _SEEK_STEPS_PER_SECOND)
        self.seek_slider.setValue(min(value, self.seek_slider.maximum()))
        self.elapsed.setText(format_time(seconds))

    def set_navigation(self, has_previous: bool, has_next: bool) -> None:
        """Enable the previous and next buttons only when they lead somewhere."""
        self.previous_button.setEnabled(has_previous)
        self.next_button.setEnabled(has_next)

    def set_speed(self, speed: float) -> None:
        """Select ``speed`` in the combo without emitting ``speed_changed``."""
        self._quietly(self.speed_combo, lambda: self.speed_combo.setCurrentIndex(
            max(0, self.speed_combo.findData(speed))
        ))

    def set_loop(self, loop: bool) -> None:
        """Set the loop button without emitting ``loop_toggled``."""
        self._quietly(self.loop_button, lambda: self.loop_button.setChecked(loop))

    def toggle_mute(self) -> None:
        """Flip the mute button (emits ``mute_toggled``)."""
        self.mute_button.toggle()

    def nudge_volume(self, delta: int) -> None:
        """Change the volume by ``delta`` slider steps (percent); emits ``volume_changed``."""
        self.volume_slider.setValue(self.volume_slider.value() + delta)

    @staticmethod
    def _quietly(widget: QWidget, change) -> None:
        blocked = widget.blockSignals(True)
        try:
            change()
        finally:
            widget.blockSignals(blocked)

    def _tool(self, icon: QStyle.StandardPixmap, tip: str) -> QToolButton:
        button = QToolButton()
        button.setIcon(self.style().standardIcon(icon))
        button.setToolTip(tip)
        return button

    def _on_mute(self, muted: bool) -> None:
        self.mute_button.setIcon(self._muted_icon if muted else self._volume_icon)
        self.mute_toggled.emit(muted)

    def _on_seek_value(self, value: int) -> None:
        if self.seek_slider.isSliderDown():  # dragging: show the target time
            self.elapsed.setText(format_time(value / _SEEK_STEPS_PER_SECOND))
