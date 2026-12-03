"""VideoPlayer: plays a generated clip to the end on the wall clock (offscreen Qt)."""

import time

import pytest

pytest.importorskip("av")
pytest.importorskip("PySide6")

from PySide6.QtWidgets import QApplication  # noqa: E402

from pixel2glyph.core.decoder import MediaNotFoundError  # noqa: E402
from pixel2glyph.playback.player import VideoPlayer  # noqa: E402


@pytest.fixture(scope="module")
def qapp() -> QApplication:
    return QApplication.instance() or QApplication([])


def pump(qapp: QApplication, done, timeout: float = 10.0) -> None:
    deadline = time.monotonic() + timeout
    while not done() and time.monotonic() < deadline:
        qapp.processEvents()
        time.sleep(0.003)


def test_plays_to_the_end_in_order_and_on_time(qapp: QApplication, clip) -> None:
    player = VideoPlayer()
    frames: list = []
    finished: list = []
    player.frame_ready.connect(frames.append)
    player.finished.connect(lambda: finished.append(True))
    info = player.open(clip.path)
    assert (info.width, info.height) == (clip.width, clip.height)
    started = time.monotonic()
    player.play()
    pump(qapp, lambda: bool(finished))
    elapsed = time.monotonic() - started
    assert finished
    assert len(frames) >= clip.frames // 4  # late frames may be skipped, never reordered
    assert all(b.time > a.time for a, b in zip(frames, frames[1:]))
    assert frames[-1].time > clip.seconds - 0.2
    assert 1.5 < elapsed < 4.0  # a 2 s clip takes about 2 s, not instantly
    assert not player.playing


def test_stop_releases_the_worker(qapp: QApplication, clip) -> None:
    player = VideoPlayer()
    player.open(clip.path)
    player.play()
    pump(qapp, lambda: False, timeout=0.2)
    started = time.monotonic()
    player.stop()
    assert time.monotonic() - started < 2.0
    assert not player.playing


def test_open_missing_file_raises(qapp: QApplication, tmp_path) -> None:
    with pytest.raises(MediaNotFoundError):
        VideoPlayer().open(tmp_path / "missing.mp4")
