"""Video playback: state machine, drift-corrected clock, frame dropping, seek and frame step.

Decoding runs on worker threads (video in ``DecodeWorker``, audio in
``AudioOutput``). Everything here runs on the GUI thread, driven by a short timer.
"""

from __future__ import annotations

import logging
from enum import StrEnum
from pathlib import Path

from PySide6.QtCore import QObject, QTimer, Signal

from pixel2glyph.core.decode_worker import DecodeWorker, WorkerEnd
from pixel2glyph.core.decoder import DecodedFrame, MediaError, VideoDecoder, VideoInfo
from pixel2glyph.playback.audio import AudioError, AudioOutput
from pixel2glyph.playback.clock import MediaClock

log = logging.getLogger(__name__)

SPEEDS = (0.25, 0.5, 1.0, 1.5, 2.0)
_TICK_MS = 4
_FALLBACK_PERIOD = 0.04  # seconds per frame when the file does not report a frame rate


class PlayerState(StrEnum):
    """Where the player is."""

    STOPPED = "stopped"
    PLAYING = "playing"
    PAUSED = "paused"


class VideoPlayer(QObject):
    """Plays one video at a time.

    Signals (all on the GUI thread): ``frame_ready(DecodedFrame)`` for each frame
    to show, ``position_changed(float)`` with that frame's time in seconds,
    ``state_changed(PlayerState)``, ``finished()`` after the last frame,
    ``failed(str)`` when decoding breaks, ``audio_failed(str)`` when audio cannot
    play (video continues without it).

    Sync policy: the media clock anchors on the first frame; audio, when
    present, pulls the clock toward the device position. A frame later than the
    clock is dropped in favour of the newest due frame; an early frame waits.
    Audio plays only at 1x; at any other speed the video plays silently.

    ``lead`` (seconds) makes frames come due that much early, so a frame that
    takes ``lead`` to render is on screen at its time. ``dropped`` counts frames
    skipped because a newer one was already due.
    """

    frame_ready = Signal(object)
    position_changed = Signal(float)
    state_changed = Signal(object)
    finished = Signal()
    failed = Signal(str)
    audio_failed = Signal(str)

    def __init__(self, parent: QObject | None = None, clock: MediaClock | None = None) -> None:
        super().__init__(parent)
        self.info: VideoInfo | None = None
        self._path: Path | None = None
        self._clock = clock or MediaClock()
        self._state = PlayerState.STOPPED
        self._worker: DecodeWorker | None = None
        self._audio: AudioOutput | None = None
        self._pending: DecodedFrame | None = None
        self._position = 0.0  # time of the frame last shown
        self._want = 0  # frames to show while paused (seek and frame step)
        self._shown = False  # a frame was shown since the worker started
        self._speed = 1.0
        self._loop = False
        self._volume = 1.0
        self._muted = False
        self._audio_failed = False
        self._lead = 0.0
        self._dropped = 0
        self._buffer = 6
        self._hardware = False
        self._hw_decoder: str | None = None
        self._timer = QTimer(self)
        self._timer.setInterval(_TICK_MS)
        self._timer.timeout.connect(self._tick)

    @property
    def state(self) -> PlayerState:
        """Current state."""
        return self._state

    @property
    def playing(self) -> bool:
        """True while playing (not paused or stopped)."""
        return self._state is PlayerState.PLAYING

    @property
    def duration(self) -> float | None:
        """Length in seconds, or None when unknown or nothing is open."""
        return self.info.duration if self.info is not None else None

    @property
    def lead(self) -> float:
        """Seconds by which frames are released early (render latency compensation)."""
        return self._lead

    @lead.setter
    def lead(self, seconds: float) -> None:
        self._lead = max(0.0, seconds)

    @property
    def dropped(self) -> int:
        """Frames skipped since the file was opened because a newer one was due."""
        return self._dropped

    @property
    def hw_decoder(self) -> str | None:
        """Hardware device decoding the current video, or None when decoding is in software."""
        return self._hw_decoder

    def set_buffer(self, frames: int) -> None:
        """Decoded frames the decoder may queue. Applies from the next play or seek."""
        self._buffer = max(1, frames)

    def set_hardware(self, enabled: bool) -> None:
        """Ask for hardware decoding (software is the fallback). Applies from the next play or seek."""
        self._hardware = enabled

    @property
    def position(self) -> float:
        """Current media time in seconds."""
        if self._state is PlayerState.PLAYING and self._clock.running:
            seconds = self._clock.time()
        else:
            seconds = self._position
        limit = self.duration
        return min(seconds, limit) if limit is not None else seconds

    def open(self, path: Path) -> VideoInfo:
        """Open ``path``, stopping any current video. Raises MediaError on failure."""
        self.close()
        decoder = VideoDecoder(path)
        try:
            info = decoder.info
        finally:
            decoder.close()
        self.info = info
        self._path = Path(path)
        self._audio_failed = False
        self._dropped = 0
        self._hw_decoder = None
        return info

    def close(self) -> None:
        """Stop and forget the open video."""
        self.stop()
        self.info = None
        self._path = None

    def play(self) -> None:
        """Start from the beginning when stopped; resume when paused."""
        if self._path is None or self._state is PlayerState.PLAYING:
            return
        if self._state is PlayerState.PAUSED and self._worker is not None:
            self._want = 0
            self._set_state(PlayerState.PLAYING)
            self._clock.resume()
            self._start_audio(self._clock.time())
            return
        self._begin(0.0, playing=True)

    def pause(self) -> None:
        """Pause. The audio device is released and reopened on resume."""
        if self._state is not PlayerState.PLAYING:
            return
        self._clock.pause()
        self._stop_audio()
        self._set_state(PlayerState.PAUSED)

    def toggle(self) -> None:
        """Pause when playing, otherwise play."""
        if self._state is PlayerState.PLAYING:
            self.pause()
        else:
            self.play()

    def stop(self) -> None:
        """Stop, release the file and return to the start."""
        self._teardown()
        self._position = 0.0
        self._clock.stop(0.0)
        self._set_state(PlayerState.STOPPED)
        self.position_changed.emit(0.0)

    def seek(self, seconds: float) -> None:
        """Jump to ``seconds``. Keeps playing if playing; otherwise shows that frame, paused."""
        if self._path is None:
            return
        target = max(0.0, seconds)
        if self.duration is not None:
            target = min(target, self.duration)
        self._begin(target, playing=self._state is PlayerState.PLAYING)

    def step(self, forward: bool = True) -> None:
        """Show the next (or previous) frame. Pauses first when playing."""
        if self._path is None:
            return
        if self._state is PlayerState.PLAYING:
            self.pause()
        if self._state is PlayerState.PAUSED and self._worker is not None:
            if forward:
                self._want += 1
            else:
                self._begin(max(0.0, self._position - self._period()), playing=False)
            return
        self._begin(0.0, playing=False)

    @property
    def speed(self) -> float:
        """Playback speed, 1.0 = normal."""
        return self._speed

    def set_speed(self, speed: float) -> None:
        """Set the speed (one of SPEEDS). Audio is silent at anything but 1x."""
        self._clock.set_speed(speed)
        self._speed = speed
        if self._state is PlayerState.PLAYING:
            self._stop_audio()
            self._start_audio(self._clock.time())

    @property
    def loop(self) -> bool:
        """True when the current video restarts at its end."""
        return self._loop

    def set_loop(self, loop: bool) -> None:
        """Restart the current video at its end instead of finishing."""
        self._loop = loop

    def set_volume(self, volume: float) -> None:
        """Set the volume, 0 to 1."""
        self._volume = max(0.0, min(1.0, volume))
        if self._audio is not None:
            self._audio.set_volume(self._volume, self._muted)

    def set_muted(self, muted: bool) -> None:
        """Mute or unmute."""
        self._muted = muted
        if self._audio is not None:
            self._audio.set_volume(self._volume, self._muted)

    def _period(self) -> float:
        if self.info is not None and self.info.fps > 0:
            return 1.0 / self.info.fps
        return _FALLBACK_PERIOD

    def _set_state(self, state: PlayerState) -> None:
        if state is not self._state:
            self._state = state
            self.state_changed.emit(state)

    def _begin(self, at: float, playing: bool) -> None:
        """(Re)start decoding at ``at``; paused starts show one frame and hold."""
        if self._path is None:
            return
        self._teardown()
        try:
            decoder = VideoDecoder(self._path, hw=self._hardware)
        except MediaError as exc:
            log.exception("Could not reopen %s", self._path)
            self._set_state(PlayerState.STOPPED)
            self.failed.emit(str(exc))
            return
        self._hw_decoder = decoder.info.hw_decoder
        self._worker = DecodeWorker(decoder, start=at, buffer=self._buffer)
        self._worker.start()
        self._shown = False
        self._position = at
        self._clock.stop(at)
        if playing:
            self._start_audio(at)
        else:
            self._want = 1
        self._set_state(PlayerState.PLAYING if playing else PlayerState.PAUSED)
        self._timer.start()

    def _teardown(self) -> None:
        self._timer.stop()
        worker, self._worker = self._worker, None
        if worker is not None:
            worker.stop()
        self._stop_audio()
        self._pending = None
        self._want = 0

    def _wants_audio(self) -> bool:
        return (
            self.info is not None
            and self.info.has_audio
            and self._speed == 1.0
            and not self._audio_failed
        )

    def _start_audio(self, at: float) -> None:
        if self._path is None or not self._wants_audio():
            return
        audio = AudioOutput(self._path)
        audio.set_volume(self._volume, self._muted)
        try:
            audio.start(at)
        except AudioError as exc:
            log.warning("Audio unavailable: %s", exc)
            self._audio_failed = True
            self.audio_failed.emit(str(exc))
            return
        self._audio = audio

    def _stop_audio(self) -> None:
        audio, self._audio = self._audio, None
        if audio is not None:
            audio.stop()

    def _show(self, frame: DecodedFrame) -> None:
        self._shown = True
        self._position = frame.time
        self.frame_ready.emit(frame)
        self.position_changed.emit(frame.time)

    def _tick(self) -> None:
        worker = self._worker
        if worker is None:
            return
        audio = self._audio
        if audio is not None:
            audio.pump()
            if self._clock.running:
                reference = audio.position()
                if reference is not None:
                    self._clock.correct(reference)
        if self._state is PlayerState.PAUSED:
            if self._want > 0:
                self._serve_step(worker)
            return
        due: DecodedFrame | None = None
        end: WorkerEnd | None = None
        while True:
            if self._pending is None:
                item = worker.get()
                if item is None:
                    break
                if isinstance(item, WorkerEnd):
                    end = item
                    break
                self._pending = item
                if not self._clock.running:  # first frame: start the clock here
                    self._clock.start(item.time)
            if self._pending.time > self._clock.time() + self._lead:
                break  # early: wait
            if due is not None:
                self._dropped += 1  # a newer due frame replaces it
            due, self._pending = self._pending, None
        if due is not None:
            self._show(due)
        if end is not None:
            self._on_end(end)

    def _serve_step(self, worker: DecodeWorker) -> None:
        """Show one wanted frame while paused (after a seek or a frame step)."""
        frame = self._pending
        if frame is None:
            item = worker.get()
            if item is None:
                return
            if isinstance(item, WorkerEnd):
                self._on_end(item)
                return
            frame = item
        self._pending = None
        self._want -= 1
        self._clock.stop(frame.time)  # so a later play continues from this frame
        self._show(frame)

    def _on_end(self, end: WorkerEnd) -> None:
        if end.error is None and self._loop and self._shown and self._state is PlayerState.PLAYING:
            self._begin(0.0, playing=True)
            return
        self._teardown()
        self._position = 0.0
        self._clock.stop(0.0)
        self._set_state(PlayerState.STOPPED)
        self.position_changed.emit(0.0)
        if end.error is None:
            self.finished.emit()
        else:
            self.failed.emit(str(end.error))
