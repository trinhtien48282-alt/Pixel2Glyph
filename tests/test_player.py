"""Player state machine and sync policy, with a fake decoder and a fake clock.

The fake video is 10 frames at 10 fps (0.0 to 0.9 s), no audio.
"""

from collections import deque
from pathlib import Path

import numpy as np
import pytest
from PySide6.QtCore import QCoreApplication

import pixel2glyph.playback.player as player_module
from pixel2glyph.core.decode_worker import WorkerEnd
from pixel2glyph.core.decoder import DecodedFrame, VideoInfo
from pixel2glyph.playback.clock import MediaClock
from pixel2glyph.playback.player import PlayerState, VideoPlayer

INFO = VideoInfo(
    path=Path("fake.mp4"), width=2, height=2, fps=10.0, duration=1.0,
    video_codec="fake", audio_codec=None,
)
IMAGE = np.zeros((2, 2, 3), dtype=np.uint8)


class FakeDecoder:
    def __init__(self, path, hw=False):
        self.info = INFO

    def close(self):
        pass


class FakeWorker:
    def __init__(self, decoder, start=0.0, buffer=6):
        times = [i / 10 for i in range(10) if i / 10 >= start - 1e-3]
        self._items = deque([DecodedFrame(t, IMAGE) for t in times] + [WorkerEnd()])

    def start(self):
        pass

    def get(self):
        return self._items.popleft() if self._items else None

    def stop(self, timeout=2.0):
        return True


class Env:
    def __init__(self, player, now, frames, finished):
        self.player, self.now, self.frames, self.finished = player, now, frames, finished

    def tick(self, advance=0.0):
        self.now[0] += advance
        self.player._tick()


@pytest.fixture
def env(monkeypatch):
    app = QCoreApplication.instance() or QCoreApplication([])  # noqa: F841 (kept alive)
    monkeypatch.setattr(player_module, "VideoDecoder", FakeDecoder)
    monkeypatch.setattr(player_module, "DecodeWorker", FakeWorker)
    now = [100.0]
    player = VideoPlayer(clock=MediaClock(now=lambda: now[0]))
    frames, finished = [], []
    player.frame_ready.connect(lambda frame: frames.append(frame.time))
    player.finished.connect(lambda: finished.append(True))
    player.open(Path("fake.mp4"))
    yield Env(player, now, frames, finished)
    player.close()


def test_open_reports_info_and_stays_stopped(env):
    assert env.player.info is INFO
    assert env.player.state is PlayerState.STOPPED
    assert env.frames == []


def test_first_frame_shows_at_once(env):
    env.player.play()
    assert env.player.state is PlayerState.PLAYING
    env.tick()
    assert env.frames == [0.0]


def test_late_frames_are_dropped_and_early_frames_wait(env):
    env.player.play()
    env.tick()
    env.tick(0.35)  # frames 0.1, 0.2 are late: only the newest due frame (0.3) is shown
    assert env.frames == [0.0, 0.3]
    env.tick(0.01)  # 0.4 is still early
    assert env.frames == [0.0, 0.3]
    env.tick(0.1)
    assert env.frames == [0.0, 0.3, 0.4]


def test_pause_holds_and_resume_continues(env):
    env.player.play()
    env.tick()
    env.player.pause()
    assert env.player.state is PlayerState.PAUSED
    env.tick(5.0)
    assert env.frames == [0.0]  # time passing while paused shows nothing
    env.player.play()
    env.tick(0.15)
    assert env.frames == [0.0, 0.1]


def test_frame_step_forward_while_paused(env):
    env.player.play()
    env.tick()
    env.player.pause()
    env.player.step()
    env.tick()
    assert env.frames == [0.0, 0.1]
    assert env.player.state is PlayerState.PAUSED
    env.player.play()  # continues from the stepped frame, no freeze
    env.tick(0.12)
    assert env.frames[-1] == 0.2


def test_frame_step_back_shows_previous_frame(env):
    env.player.play()
    env.tick()
    env.tick(0.35)
    env.player.pause()
    env.player.step(forward=False)
    env.tick()
    assert env.frames[-1] == pytest.approx(0.2)
    assert env.player.state is PlayerState.PAUSED


def test_step_when_stopped_shows_first_frame_paused(env):
    env.player.step()
    env.tick()
    assert env.frames == [0.0]
    assert env.player.state is PlayerState.PAUSED


def test_seek_while_paused_shows_the_new_frame(env):
    env.player.play()
    env.tick()
    env.player.pause()
    env.player.seek(0.5)
    env.tick()
    assert env.frames[-1] == pytest.approx(0.5)
    assert env.player.state is PlayerState.PAUSED
    assert env.player.position == pytest.approx(0.5)


def test_seek_while_playing_keeps_playing(env):
    env.player.play()
    env.tick()
    env.player.seek(0.6)
    assert env.player.state is PlayerState.PLAYING
    env.tick()
    assert env.frames[-1] == pytest.approx(0.6)


def test_seek_is_clamped_to_the_duration(env):
    env.player.play()
    env.tick()
    env.player.seek(99.0)
    env.player.seek(-5.0)  # no exception, restarts at 0
    env.tick()
    assert env.frames[-1] == 0.0


def test_speed_scales_the_clock(env):
    env.player.set_speed(2.0)
    env.player.play()
    env.tick()
    env.tick(0.26)  # 0.26 s of wall time is 0.52 s of media
    assert env.frames[-1] == pytest.approx(0.5)


def test_stop_returns_to_start(env):
    env.player.play()
    env.tick()
    env.tick(0.35)
    env.player.stop()
    assert env.player.state is PlayerState.STOPPED
    assert env.player.position == 0.0


def test_finishes_after_the_last_frame(env):
    env.player.play()
    env.tick()
    env.tick(5.0)
    assert env.frames[-1] == pytest.approx(0.9)
    assert env.finished == [True]
    assert env.player.state is PlayerState.STOPPED


def test_loop_restarts_instead_of_finishing(env):
    env.player.set_loop(True)
    env.player.play()
    env.tick()
    env.tick(5.0)
    assert env.finished == []
    assert env.player.state is PlayerState.PLAYING
    env.tick()
    assert env.frames[-1] == 0.0


def test_play_after_finish_starts_over(env):
    env.player.play()
    env.tick()
    env.tick(5.0)
    env.player.play()
    env.tick()
    assert env.frames[-1] == 0.0
    assert env.player.state is PlayerState.PLAYING


def test_state_changes_are_signalled_once_each(env):
    states = []
    env.player.state_changed.connect(states.append)
    env.player.play()
    env.player.pause()
    env.player.pause()
    env.player.play()
    env.player.stop()
    assert states == [
        PlayerState.PLAYING, PlayerState.PAUSED, PlayerState.PLAYING, PlayerState.STOPPED,
    ]


def test_dropped_frames_are_counted(env):
    env.player.play()
    env.tick()
    env.tick(0.35)  # 0.1, 0.2 dropped; 0.3 shown
    assert env.player.dropped == 2


def test_lead_releases_frames_early(env):
    env.player.lead = 0.08
    env.player.play()
    env.tick()
    env.tick(0.35)  # due up to 0.43: 0.4 is shown, 0.1 to 0.3 are dropped
    assert env.frames == [0.0, 0.4]
    assert env.player.dropped == 3


def test_negative_lead_is_clamped(env):
    env.player.lead = -1.0
    assert env.player.lead == 0.0


def test_buffer_and_hardware_options_reach_the_decoder(env, monkeypatch):
    seen = {}

    class SpyDecoder(FakeDecoder):
        def __init__(self, path, hw=False):
            seen["hw"] = hw
            super().__init__(path)

    class SpyWorker(FakeWorker):
        def __init__(self, decoder, start=0.0, buffer=6):
            seen["buffer"] = buffer
            super().__init__(decoder, start, buffer)

    monkeypatch.setattr(player_module, "VideoDecoder", SpyDecoder)
    monkeypatch.setattr(player_module, "DecodeWorker", SpyWorker)
    env.player.set_buffer(11)
    env.player.set_hardware(True)
    env.player.play()
    assert seen == {"hw": True, "buffer": 11}
    assert env.player.hw_decoder is None  # the fake decoder reports software
