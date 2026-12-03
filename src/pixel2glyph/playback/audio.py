"""Audio for playback: PyAV decoding to PCM, and output through QAudioSink.

``AudioDecoder`` and ``AudioWorker`` use no Qt. ``AudioOutput`` pushes the PCM
into the default output device and reports how much of it the device has played,
which the player uses as the master clock.
"""

from __future__ import annotations

import logging
import queue
import threading
import time
from collections.abc import Iterator
from pathlib import Path
from types import TracebackType

import av
from PySide6.QtCore import QIODevice
from PySide6.QtMultimedia import QAudioFormat, QAudioSink, QMediaDevices

from pixel2glyph.core.decoder import (
    _AV_ERRORS,
    MediaError,
    UnsupportedMediaError,
    _check_file,
    _classify,
)

log = logging.getLogger(__name__)

SAMPLE_RATE = 48_000
CHANNELS = 2
FRAME_BYTES = CHANNELS * 2  # signed 16-bit samples
_BUFFER_SECONDS = 0.25  # device buffer; also the most audio that sits unplayed in it
_MAX_SILENCE_SECONDS = 5.0  # cap on padding for an audio stream that starts late
_STALL_SECONDS = 0.5  # no device progress for this long: stop trusting its position
_PUT_TIMEOUT = 0.05


class AudioError(Exception):
    """Audio cannot be played. The message is readable by the user."""


class AudioDecoder:
    """Decodes the first audio stream of a file to 48 kHz 16-bit stereo PCM.

    Not thread safe: use from one thread at a time, and ``close()`` it. Raises a
    MediaError subclass when the file has no usable audio.
    """

    def __init__(self, path: Path) -> None:
        self._container: av.container.InputContainer | None = None
        path = Path(path)
        _check_file(path)
        try:
            container = av.open(str(path))
        except _AV_ERRORS as exc:
            raise _classify(exc, path) from exc
        try:
            streams = container.streams.audio
            if not streams:
                raise UnsupportedMediaError(f"{path.name} has no audio stream.")
            self._stream = streams[0]
            try:
                log.debug("Audio codec: %s", self._stream.codec_context.name)
            except (*_AV_ERRORS, AttributeError) as exc:
                raise UnsupportedMediaError(
                    f"No decoder available for the audio in {path.name}."
                ) from exc
            self._origin = _origin(container, self._stream)
        except BaseException:
            container.close()
            raise
        self._container = container

    def chunks(self, start: float = 0.0) -> Iterator[bytes]:
        """Yield PCM from media time ``start`` (seconds) to the end.

        Every chunk is a whole number of sample frames. Audio before ``start``
        is dropped, and a stream that begins after ``start`` is padded with
        silence so audio stays on the same timeline as the video.
        """
        container = self._container
        if container is None:
            raise MediaError("The audio is closed.")
        start = max(0.0, start)
        if start > 0.0:
            self._seek(container, start)
        resampler = av.AudioResampler(format="s16", layout="stereo", rate=SAMPLE_RATE)
        first = True
        expected = start  # start time of the next frame when it has no timestamp
        for packet in container.demux(self._stream):
            try:
                frames = packet.decode()
            except _AV_ERRORS as exc:
                log.warning("Skipping undecodable audio packet: %s", exc)
                continue
            for frame in frames:
                begin = self._frame_start(frame, expected)
                expected = begin + frame.samples / frame.sample_rate
                if expected <= start:
                    continue
                data = _pcm(resampler.resample(frame))
                if begin < start:
                    cut = int((start - begin) * SAMPLE_RATE) * FRAME_BYTES
                    data = data[min(len(data), cut) :]
                elif first and begin > start:
                    gap = min(begin - start, _MAX_SILENCE_SECONDS)
                    yield bytes(int(gap * SAMPLE_RATE) * FRAME_BYTES)
                first = False
                if data:
                    yield data
        tail = _pcm(resampler.resample(None))
        if tail:
            yield tail

    def close(self) -> None:
        """Release the file. Safe to call more than once."""
        container, self._container = self._container, None
        if container is not None:
            container.close()

    def __enter__(self) -> AudioDecoder:
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> None:
        self.close()

    def _seek(self, container: av.container.InputContainer, seconds: float) -> None:
        try:
            target = int((seconds + self._origin) / float(self._stream.time_base))
            container.seek(target, stream=self._stream, backward=True, any_frame=False)
        except _AV_ERRORS as exc:
            raise MediaError(f"Cannot seek the audio to {seconds:.2f} s: {exc}") from exc

    def _frame_start(self, frame: av.audio.frame.AudioFrame, expected: float) -> float:
        if frame.pts is None:
            return expected
        time_base = frame.time_base or self._stream.time_base
        return float(frame.pts * time_base) - self._origin


def _origin(container: av.container.InputContainer, audio: av.audio.stream.AudioStream) -> float:
    """Start of the video stream in seconds, so audio and video share one timeline."""
    videos = container.streams.video
    stream = videos[0] if videos else audio
    if stream.start_time is None or stream.time_base is None:
        return 0.0
    return float(stream.start_time * stream.time_base)


def _pcm(frames: list[av.audio.frame.AudioFrame]) -> bytes:
    """Packed s16 bytes of resampled frames."""
    return b"".join(frame.to_ndarray().tobytes() for frame in frames)


class AudioWorker:
    """Runs ``AudioDecoder.chunks`` on a thread; the queue never holds more than ``buffer`` chunks.

    The worker closes the decoder when it ends or is stopped.
    """

    def __init__(self, decoder: AudioDecoder, start: float = 0.0, buffer: int = 64) -> None:
        self._decoder = decoder
        self._start_at = start
        self._queue: queue.Queue[bytes] = queue.Queue(maxsize=buffer)
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._run, name="pixel2glyph-audio", daemon=True)

    def start(self) -> None:
        """Begin decoding. Call once."""
        self._thread.start()

    def get(self) -> bytes:
        """Return the next chunk, or ``b""`` when none is ready."""
        try:
            return self._queue.get_nowait()
        except queue.Empty:
            return b""

    @property
    def finished(self) -> bool:
        """True when the thread has ended and every chunk was taken."""
        return not self._thread.is_alive() and self._queue.empty()

    def stop(self, timeout: float = 2.0) -> bool:
        """Ask the thread to finish and wait up to ``timeout`` seconds."""
        self._stop.set()
        self._thread.join(timeout)
        if self._thread.is_alive():
            log.warning("Audio thread did not stop within %.1f s", timeout)
            return False
        return True

    def _run(self) -> None:
        try:
            for chunk in self._decoder.chunks(self._start_at):
                if not self._put(chunk):
                    return
        except Exception:  # thread boundary: log; the video keeps playing without audio
            log.exception("Audio decoding failed")
        finally:
            self._decoder.close()

    def _put(self, chunk: bytes) -> bool:
        while not self._stop.is_set():
            try:
                self._queue.put(chunk, timeout=_PUT_TIMEOUT)
            except queue.Full:
                continue
            return True
        return False


class AudioOutput:
    """Plays one file's audio on the default output device. GUI thread only.

    ``start(at)`` begins playback from media time ``at``; call ``pump()`` often
    (the player does, every few milliseconds) to move decoded audio into the
    device. ``stop()`` releases the device. Create a new object per start.
    """

    def __init__(self, path: Path) -> None:
        self._path = path
        self._volume = 1.0
        self._muted = False
        self._sink: QAudioSink | None = None
        self._io: QIODevice | None = None
        self._worker: AudioWorker | None = None
        self._pending = b""
        self._start = 0.0
        self._last_processed = 0
        self._last_change = 0.0

    def set_volume(self, volume: float, muted: bool) -> None:
        """Set the volume (0 to 1, perceptual) and mute state."""
        self._volume = max(0.0, min(1.0, volume))
        self._muted = muted
        if self._sink is not None:
            self._sink.setVolume(self._linear())

    def start(self, at: float) -> None:
        """Open the device and start decoding from ``at``. Raises AudioError on failure."""
        device = QMediaDevices.defaultAudioOutput()
        if device.isNull():
            raise AudioError("No audio output device found.")
        fmt = QAudioFormat()
        fmt.setSampleRate(SAMPLE_RATE)
        fmt.setChannelCount(CHANNELS)
        fmt.setSampleFormat(QAudioFormat.SampleFormat.Int16)
        if not device.isFormatSupported(fmt):
            raise AudioError("The audio device does not accept 48 kHz 16-bit stereo.")
        try:
            decoder = AudioDecoder(self._path)
        except MediaError as exc:
            raise AudioError(str(exc)) from exc
        sink = QAudioSink(device, fmt)
        sink.setBufferSize(int(SAMPLE_RATE * FRAME_BYTES * _BUFFER_SECONDS))
        sink.setVolume(self._linear())
        io = sink.start()
        if io is None:
            decoder.close()
            raise AudioError("The audio device could not be opened.")
        self._sink, self._io = sink, io
        self._start = at
        self._last_processed = 0
        self._last_change = time.perf_counter()
        self._worker = AudioWorker(decoder, at)
        self._worker.start()

    def pump(self) -> None:
        """Write as much decoded audio as the device has room for."""
        sink, io, worker = self._sink, self._io, self._worker
        if sink is None or io is None or worker is None:
            return
        while True:
            if not self._pending:
                self._pending = worker.get()
                if not self._pending:
                    return
            room = sink.bytesFree()
            room -= room % FRAME_BYTES
            if room <= 0:
                return
            written = io.write(self._pending[:room])
            if written <= 0:
                return
            self._pending = self._pending[written:]

    def position(self) -> float | None:
        """Media time the device has played up to, or None when it is not a usable clock.

        None before the first sample plays, after the audio ran out, and when
        the device stalls.
        """
        sink, worker = self._sink, self._worker
        if sink is None or worker is None or (worker.finished and not self._pending):
            return None
        processed = sink.processedUSecs()
        now = time.perf_counter()
        if processed != self._last_processed:
            self._last_processed = processed
            self._last_change = now
        if processed <= 0 or now - self._last_change > _STALL_SECONDS:
            return None
        return self._start + processed / 1_000_000

    def stop(self) -> None:
        """Stop decoding and release the device. Safe to call more than once."""
        worker, self._worker = self._worker, None
        if worker is not None:
            worker.stop()
        sink, self._sink = self._sink, None
        self._io = None
        self._pending = b""
        if sink is not None:
            sink.stop()

    def _linear(self) -> float:
        """Device volume: squared, so the slider feels even to the ear."""
        return 0.0 if self._muted else self._volume**2
