"""Settings dialog behaviour (offscreen Qt)."""

from dataclasses import replace

import pytest

pytest.importorskip("PySide6")

from PySide6.QtWidgets import QApplication  # noqa: E402

from pixel2glyph.core.settings import RenderSettings  # noqa: E402
from pixel2glyph.gui.settings_dialog import SettingsDialog  # noqa: E402


@pytest.fixture(scope="module")
def qapp() -> QApplication:
    return QApplication.instance() or QApplication([])


def collect(dialog: SettingsDialog) -> list[RenderSettings]:
    seen: list[RenderSettings] = []
    dialog.settings_changed.connect(seen.append)
    return seen


def test_widgets_reflect_the_given_settings(qapp: QApplication) -> None:
    settings = replace(
        RenderSettings(), output_mode="mono", resolution="custom", custom_cols=120,
        custom_rows=60, fps="native", charset="blocks", gamma=1.8, invert_colors=True,
        foreground="#ff8800", background="#101010", color_depth="16", dithering="ordered",
    )
    dialog = SettingsDialog(settings)
    assert dialog.read_settings() == settings
    assert dialog.settings() == settings


def test_a_change_emits_new_settings(qapp: QApplication) -> None:
    dialog = SettingsDialog(RenderSettings())
    seen = collect(dialog)
    dialog.contrast.setValue(1.5)
    dialog.mode_combo.setCurrentIndex(dialog.mode_combo.findData("mono"))
    assert seen[0].contrast == 1.5
    assert seen[-1].output_mode == "mono"
    assert dialog.settings() == seen[-1]


def test_grid_over_the_limit_is_rejected_with_a_message(qapp: QApplication) -> None:
    dialog = SettingsDialog(RenderSettings())
    seen = collect(dialog)
    dialog.resolution_combo.setCurrentIndex(dialog.resolution_combo.findData("custom"))
    dialog.custom_cols.setValue(900)  # 900 x 90 is still under the limit
    assert dialog.error_label.text() == ""
    count = len(seen)
    dialog.custom_rows.setValue(900)  # 900 x 900 is over it
    assert "limit" in dialog.error_label.text()
    assert len(seen) == count
    assert dialog.settings().custom_rows == 90


def test_unusable_custom_charset_is_rejected_with_a_message(qapp: QApplication) -> None:
    dialog = SettingsDialog(RenderSettings())
    seen = collect(dialog)
    dialog.charset_combo.setCurrentIndex(dialog.charset_combo.findData("custom"))
    assert dialog.error_label.text() != ""  # empty custom set
    count = len(seen)
    dialog.custom_charset.setText("@ .")
    assert dialog.error_label.text() == ""
    assert len(seen) > count and seen[-1].custom_charset == "@ ."


def test_restore_defaults(qapp: QApplication) -> None:
    dialog = SettingsDialog(replace(RenderSettings(), gamma=2.5, dithering="ordered"))
    seen = collect(dialog)
    dialog._reset()
    assert dialog.settings() == RenderSettings()
    assert seen[-1] == RenderSettings()
