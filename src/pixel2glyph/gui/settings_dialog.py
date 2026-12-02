"""Settings dialog. Each valid change is emitted at once so the view updates live."""

from __future__ import annotations

from PySide6.QtCore import Signal
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QCheckBox,
    QColorDialog,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QDoubleSpinBox,
    QFormLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QSpinBox,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from pixel2glyph.core.character_mapper import CharsetError, get_glyphs
from pixel2glyph.core.settings import MAX_DIMENSION, RenderSettings, SettingsError

_MODES = (("Colored ASCII", "color"), ("Monochrome", "mono"))
_RESOLUTIONS = (
    ("Smol (80 x 45)", "smol"),
    ("Normie (160 x 90)", "normie"),
    ("Big Ass (320 x 180)", "big_ass"),
    ("4K (640 x 360)", "4k"),
    ("Custom", "custom"),
)
_FPS = (("15 FPS", "15"), ("30 FPS", "30"), ("60 FPS", "60"), ("Native FPS", "native"))
_CHARSETS = (
    ("Standard  @%#*+=-:.", "standard"),
    ("Extended (70 levels)", "extended"),
    ("Blocks", "blocks"),
    ("Binary", "binary"),
    ("Custom", "custom"),
)
_DEPTHS = (("Truecolor (RGB)", "truecolor"), ("256 colors", "256"), ("16 colors", "16"))
_SAMPLING = (("Average", "average"), ("Dominant", "dominant"), ("Center pixel", "center"))
_DITHERING = (
    ("None", "none"),
    ("Ordered (Bayer)", "ordered"),
    ("Floyd-Steinberg (slow)", "floyd_steinberg"),
)


def _combo(items: tuple[tuple[str, str], ...]) -> QComboBox:
    box = QComboBox()
    for label, value in items:
        box.addItem(label, value)
    return box


def _spin(low: float, high: float, step: float) -> QDoubleSpinBox:
    box = QDoubleSpinBox()
    box.setDecimals(2)
    box.setRange(low, high)
    box.setSingleStep(step)
    return box


class SettingsDialog(QDialog):
    """Edits RenderSettings. Emits ``settings_changed`` after every valid edit.

    Invalid input (for example a grid over the size limit, or a custom
    character set the font cannot measure) shows a message and emits nothing.
    FPS is stored for playback and has no effect on still images.
    """

    settings_changed = Signal(object)

    def __init__(self, settings: RenderSettings, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Pixel2Glyph settings")
        self._loading = False
        self._current = settings
        self._foreground = settings.foreground
        self._background = settings.background

        self.mode_combo = _combo(_MODES)
        self.resolution_combo = _combo(_RESOLUTIONS)
        self.custom_cols = QSpinBox()
        self.custom_rows = QSpinBox()
        for spin in (self.custom_cols, self.custom_rows):
            spin.setRange(1, MAX_DIMENSION)
        self.fps_combo = _combo(_FPS)
        self.charset_combo = _combo(_CHARSETS)
        self.custom_charset = QLineEdit()
        self.custom_charset.setPlaceholderText("characters, any order")
        self.brightness = _spin(-1.0, 1.0, 0.05)
        self.contrast = _spin(0.0, 3.0, 0.05)
        self.gamma = _spin(0.1, 4.0, 0.05)
        self.saturation = _spin(0.0, 3.0, 0.05)
        self.sharpness = _spin(0.0, 3.0, 0.05)
        self.invert_brightness = QCheckBox("Invert brightness (dense glyphs on dark pixels)")
        self.invert_colors = QCheckBox("Invert colors (negative)")
        self.depth_combo = _combo(_DEPTHS)
        self.sampling_combo = _combo(_SAMPLING)
        self.dithering_combo = _combo(_DITHERING)
        self.foreground_button = QPushButton()
        self.background_button = QPushButton()
        self.foreground_button.clicked.connect(lambda: self._pick_color(True))
        self.background_button.clicked.connect(lambda: self._pick_color(False))

        tabs = QTabWidget()
        tabs.addTab(
            self._form(
                ("Output mode", self.mode_combo),
                ("Resolution (max grid)", self.resolution_combo),
                ("Custom columns", self.custom_cols),
                ("Custom rows", self.custom_rows),
                ("FPS", self.fps_combo),
                ("Character set", self.charset_combo),
                ("Custom characters", self.custom_charset),
            ),
            "Output",
        )
        tabs.addTab(
            self._form(
                ("Brightness", self.brightness),
                ("Contrast", self.contrast),
                ("Gamma", self.gamma),
                ("Saturation", self.saturation),
                ("Sharpness", self.sharpness),
                ("", self.invert_brightness),
                ("", self.invert_colors),
            ),
            "Adjustments",
        )
        tabs.addTab(
            self._form(
                ("Color depth", self.depth_combo),
                ("Color sampling", self.sampling_combo),
                ("Dithering", self.dithering_combo),
                ("Monochrome color", self.foreground_button),
                ("Background", self.background_button),
            ),
            "Color",
        )

        self.error_label = QLabel()
        self.error_label.setWordWrap(True)
        self.error_label.setStyleSheet("color: #f87171;")
        self.error_label.setVisible(False)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.RestoreDefaults | QDialogButtonBox.StandardButton.Close
        )
        buttons.button(QDialogButtonBox.StandardButton.RestoreDefaults).clicked.connect(self._reset)
        buttons.rejected.connect(self.reject)

        layout = QVBoxLayout(self)
        layout.addWidget(tabs)
        layout.addWidget(self.error_label)
        layout.addWidget(buttons)

        self._load(settings)
        for combo in (
            self.mode_combo, self.resolution_combo, self.fps_combo, self.charset_combo,
            self.depth_combo, self.sampling_combo, self.dithering_combo,
        ):
            combo.currentIndexChanged.connect(self._on_changed)
        for spin in (self.custom_cols, self.custom_rows, self.brightness, self.contrast,
                     self.gamma, self.saturation, self.sharpness):
            spin.valueChanged.connect(self._on_changed)
        for check in (self.invert_brightness, self.invert_colors):
            check.toggled.connect(self._on_changed)
        self.custom_charset.textChanged.connect(self._on_changed)

    def settings(self) -> RenderSettings:
        """The last valid settings."""
        return self._current

    def read_settings(self) -> RenderSettings:
        """Build settings from the widgets as they are now (not validated)."""
        return RenderSettings(
            output_mode=self.mode_combo.currentData(),
            resolution=self.resolution_combo.currentData(),
            custom_cols=self.custom_cols.value(),
            custom_rows=self.custom_rows.value(),
            fps=self.fps_combo.currentData(),
            charset=self.charset_combo.currentData(),
            custom_charset=self.custom_charset.text(),
            brightness=round(self.brightness.value(), 2),
            contrast=round(self.contrast.value(), 2),
            gamma=round(self.gamma.value(), 2),
            saturation=round(self.saturation.value(), 2),
            sharpness=round(self.sharpness.value(), 2),
            invert_brightness=self.invert_brightness.isChecked(),
            invert_colors=self.invert_colors.isChecked(),
            foreground=self._foreground,
            background=self._background,
            color_depth=self.depth_combo.currentData(),
            color_sampling=self.sampling_combo.currentData(),
            dithering=self.dithering_combo.currentData(),
        )

    @staticmethod
    def _form(*rows: tuple[str, QWidget]) -> QWidget:
        page = QWidget()
        form = QFormLayout(page)
        for label, widget in rows:
            form.addRow(label, widget)
        return page

    def _load(self, settings: RenderSettings) -> None:
        self._loading = True
        try:
            for combo, value in (
                (self.mode_combo, settings.output_mode),
                (self.resolution_combo, settings.resolution),
                (self.fps_combo, settings.fps),
                (self.charset_combo, settings.charset),
                (self.depth_combo, settings.color_depth),
                (self.sampling_combo, settings.color_sampling),
                (self.dithering_combo, settings.dithering),
            ):
                combo.setCurrentIndex(max(0, combo.findData(value)))
            self.custom_cols.setValue(settings.custom_cols)
            self.custom_rows.setValue(settings.custom_rows)
            self.custom_charset.setText(settings.custom_charset)
            self.brightness.setValue(settings.brightness)
            self.contrast.setValue(settings.contrast)
            self.gamma.setValue(settings.gamma)
            self.saturation.setValue(settings.saturation)
            self.sharpness.setValue(settings.sharpness)
            self.invert_brightness.setChecked(settings.invert_brightness)
            self.invert_colors.setChecked(settings.invert_colors)
            self._foreground = settings.foreground
            self._background = settings.background
            self._paint_color_buttons()
        finally:
            self._loading = False
        self._current = settings
        self._update_enabled()

    def _paint_color_buttons(self) -> None:
        for button, value in (
            (self.foreground_button, self._foreground),
            (self.background_button, self._background),
        ):
            dark = QColor(value).lightness() < 128
            button.setText(value)
            button.setStyleSheet(
                f"background-color: {value}; color: {'white' if dark else 'black'};"
            )

    def _update_enabled(self) -> None:
        custom_grid = self.resolution_combo.currentData() == "custom"
        self.custom_cols.setEnabled(custom_grid)
        self.custom_rows.setEnabled(custom_grid)
        self.custom_charset.setEnabled(self.charset_combo.currentData() == "custom")
        self.foreground_button.setEnabled(self.mode_combo.currentData() == "mono")

    def _pick_color(self, foreground: bool) -> None:
        initial = QColor(self._foreground if foreground else self._background)
        color = QColorDialog.getColor(initial, self, "Choose color")
        if not color.isValid():
            return
        if foreground:
            self._foreground = color.name()
        else:
            self._background = color.name()
        self._paint_color_buttons()
        self._on_changed()

    def _reset(self) -> None:
        self._load(RenderSettings())
        self._on_changed()

    def _on_changed(self, *_args: object) -> None:
        if self._loading:
            return
        self._update_enabled()
        try:
            settings = self.read_settings()
            settings.validate()
            if settings.charset == "custom":
                get_glyphs("custom", settings.custom_charset)
        except (SettingsError, CharsetError) as exc:
            self.error_label.setText(str(exc))
            self.error_label.setVisible(True)
            return
        self.error_label.setText("")
        self.error_label.setVisible(False)
        self._current = settings
        self.settings_changed.emit(settings)
