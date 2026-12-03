"""Time formatting used by the control bar."""

import pytest

from pixel2glyph.gui.controls import format_time


@pytest.mark.parametrize(
    ("seconds", "text"),
    [(0, "0:00"), (5.9, "0:05"), (65, "1:05"), (600, "10:00"), (3600, "1:00:00"), (3725, "1:02:05"), (-3, "0:00")],
)
def test_format_time(seconds, text):
    assert format_time(seconds) == text
