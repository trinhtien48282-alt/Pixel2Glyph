"""Shared pytest setup."""

import os

# Qt must run without a display in CI and over SSH.
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")


import pytest  # noqa: E402


@pytest.fixture
def clip(tmp_path):
    """A 2 s, 24 FPS, 64x48 synthetic video (skips when PyAV is missing)."""
    pytest.importorskip("av")
    from clipmaker import write_clip

    return write_clip(tmp_path / "clip.mp4")
