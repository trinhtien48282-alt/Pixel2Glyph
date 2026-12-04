"""Video decoding through PyAV. Yields RGB frames with timestamps; knows nothing about glyphs.

Only the stable core of the PyAV API is used (``av.open``, ``demux``, ``seek``,
``to_ndarray``) so it behaves the same across PyAV releases. Hardware decoding
is optional: it is tried only on request, confirmed by decoding a real frame,
and silently replaced by software decoding when it fails.
"""

from __future__ import annotations

import logging
import math
import os
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path
from types import TracebackType

import av
import numpy as np

log = logging.getLogger(__name__)

_AV_ERRORS: tuple[type[BaseException], ...] = (
    OSError,
    ValueError,
    getattr(av.error, "FFmpegError", RuntimeError),
)
_MAX_BAD_PACKETS = 50  # consecutive undecodable packets before giving up
_TIME_EPSILON = 1e-3


class MediaError(Exception):
    """Base class. Every message is readable by the user."""


class MediaNotFoundError(MediaError):
    """The file does not exist."""


class MediaAccessError(MediaError):
    """The file exists but cannot be read."""


class UnsupportedMediaError(MediaError):
    """No video stream, or no decoder for its codec."""


class CorruptMediaError(MediaError):
    """The file is empty, damaged, or not a media file."""


@dataclass(frozen=True)
class VideoInfo:
    """What is known about a video file after opening it."""

    path: Path
    width: int  # as displayed (after rotation)
    height: int
    fps: float  # average frame rate; 0.0 when unknown
    duration: float | None  # seconds; None when the container does not say
    video_codec: str
    audio_codec: str | None
    hw_decoder: str | None = None  # hardware device in use; None means software decoding

    @property
    def has_audio(self) -> bool:
        """True when the file also holds an audio stream."""
        return self.audio_codec is not None


@dataclass(frozen=True)
class DecodedFrame:
    """One video frame: presentation time in seconds from the start, RGB pixels."""

    time: float
    image: np.ndarray  # (height, width, 3) uint8


def hardware_devices() -> tuple[str, ...]:
    """Hardware decode device types this PyAV build knows (empty when none or unsupported).

    Knowing a device type does not mean it works on this machine: that is only
    confirmed when a file is opened with ``VideoDecoder(path, hw=True)``.
    """
    try:
        from av.codec.hwaccel import hwdevices_available

        return tuple(sorted(hwdevices_available()))
    except Exception as exc:  # optional PyAV feature: any failure means "none"
        log.debug("Hardware decoding not supported by this PyAV build: %s", exc)
        return ()


class VideoDecoder:
    """Opens one video file and decodes its first video stream.

    With ``hw=True`` each hardware device of the PyAV build is tried in turn; a
    device counts only if it decodes and converts a real frame. ``info.hw_decoder``
    names the device in use, or is None when decoding is in software.

    Not thread safe: use it from one thread at a time. Always ``close()`` it
    (or use ``with``). Raises a MediaError subclass when the file cannot be used.
    """

    def __init__(self, path: Path, hw: bool = False) -> None:
        self._container: av.container.InputContainer | None = None
        self._hw_name: str | None = None
        self._open(Path(path), hw)

    @property
    def info(self) -> VideoInfo:
        """Metadata of the opened file."""
        return self._info

    def frames(self, start: float = 0.0) -> Iterator[DecodedFrame]:
        """Yield frames from the first one at or after ``start`` seconds.

        Seeks to the nearest earlier keyframe, then decodes forward. Timestamps
        strictly increase. Isolated undecodable packets are skipped; a long run
        of them raises CorruptMediaError. May be called again to restart.
        """
        container = self._require_open()
        start = max(0.0, start)
        if start > 0.0 or not self._fresh:  # a just-opened file is already at the start
            self._seek(start)
        self._fresh = False
        last = -math.inf
        bad = 0
        for packet in container.demux(self._stream):
            try:
                decoded = packet.decode()
            except _AV_ERRORS as exc:
                bad += 1
                log.warning("Skipping undecodable packet (%d in a row): %s", bad, exc)
                if bad > _MAX_BAD_PACKETS:
                    raise CorruptMediaError(
                        f"{self._path.name} is damaged: too many undecodable packets."
                    ) from exc
                continue
            bad = 0
            for frame in decoded:
                moment = self._frame_time(frame, last)
                if moment < start - _TIME_EPSILON or moment <= last:
                    continue
                last = moment
                yield DecodedFrame(moment, self._to_rgb(frame))

    def close(self) -> None:
        """Release the file. Safe to call more than once."""
        container, self._container = self._container, None
        if container is not None:
            container.close()

    def __enter__(self) -> VideoDecoder:
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> None:
        self.close()

    def _open(self, path: Path, hw: bool) -> None:
        self._path = path
        self._fresh = True
        _check_file(path)
        container = self._open_hardware(path) if hw else None
        if container is None:
            container = self._open_software(path)
        try:
            self._stream = self._pick_stream(container, path)
            self._origin = _start_seconds(self._stream)
            self._rotation = _rotation_degrees(self._stream)
            self._info = self._build_info(container, path)
        except BaseException:
            container.close()
            raise
        self._container = container

    @staticmethod
    def _open_software(path: Path) -> av.container.InputContainer:
        try:
            return av.open(str(path))
        except FileNotFoundError as exc:
            raise MediaNotFoundError(f"File not found: {path}") from exc
        except PermissionError as exc:
            raise MediaAccessError(f"No permission to read: {path}") from exc
        except _AV_ERRORS as exc:
            raise _classify(exc, path) from exc

    def _open_hardware(self, path: Path) -> av.container.InputContainer | None:
        """Open ``path`` on the first hardware device that decodes a real frame, else None."""
        for name in hardware_devices():
            container = None
            try:
                from av.codec.hwaccel import HWAccel

                container = av.open(
                    str(path), hwaccel=HWAccel(device_type=name, allow_software_fallback=False)
                )
                _probe_frame(container)
            except Exception as exc:  # any failure: this device is unusable, try the next
                log.info("Hardware decoding with %s unavailable for %s: %s", name, path.name, exc)
                if container is not None:
                    container.close()
                continue
            self._hw_name = name
            self._fresh = False  # the probe consumed packets: the first frames() call must seek
            log.info("Decoding %s on hardware device %s", path.name, name)
            return container
        return None

    def _pick_stream(self, container: av.container.InputContainer, path: Path) -> av.video.stream.VideoStream:
        streams = container.streams.video
        if not streams:
            raise UnsupportedMediaError(f"{path.name} has no video stream.")
        stream = streams[0]
        if self._hw_name is None:
            try:
                stream.thread_type = "AUTO"  # faster decoding where the codec supports it
            except (AttributeError, ValueError) as exc:
                log.debug("Threaded decoding unavailable: %s", exc)
        return stream

    def _build_info(self, container: av.container.InputContainer, path: Path) -> VideoInfo:
        stream = self._stream
        try:
            video_codec = stream.codec_context.name
        except (*_AV_ERRORS, AttributeError) as exc:
            raise UnsupportedMediaError(f"No decoder available for the video in {path.name}.") from exc
        rate = stream.average_rate or stream.guessed_rate
        width, height = int(stream.width), int(stream.height)
        if self._rotation in (90, 270):
            width, height = height, width
        audio = container.streams.audio
        return VideoInfo(
            path=path,
            width=width,
            height=height,
            fps=float(rate) if rate else 0.0,
            duration=_duration_seconds(container, stream),
            video_codec=video_codec,
            audio_codec=_audio_codec_name(audio[0]) if audio else None,
            hw_decoder=self._hw_name,
        )

    def _require_open(self) -> av.container.InputContainer:
        if self._container is None:
            raise MediaError("The video is closed.")
        return self._container

    def _seek(self, seconds: float) -> None:
        container = self._require_open()
        try:
            target = int((seconds + self._origin) / float(self._stream.time_base))
            container.seek(target, stream=self._stream, backward=True, any_frame=False)
        except _AV_ERRORS as exc:
            raise CorruptMediaError(f"Cannot seek to {seconds:.2f} s: {exc}") from exc

    def _frame_time(self, frame: av.video.frame.VideoFrame, previous: float) -> float:
        if frame.pts is None:  # no timestamp: assume the next frame slot
            step = 1.0 / self._info.fps if self._info.fps > 0 else 0.04
            return 0.0 if previous == -math.inf else previous + step
        time_base = frame.time_base or self._stream.time_base
        return float(frame.pts * time_base) - self._origin

    def _to_rgb(self, frame: av.video.frame.VideoFrame) -> np.ndarray:
        image = frame.to_ndarray(format="rgb24")
        if self._rotation:
            image = np.rot90(image, k=-(self._rotation // 90))  # tag value is clockwise
        return np.ascontiguousarray(image)


def _probe_frame(container: av.container.InputContainer) -> None:
    """Decode and convert the first frame; raises if nothing can be decoded."""
    stream = container.streams.video[0]
    for packet in container.demux(stream):
        for frame in packet.decode():
            frame.to_ndarray(format="rgb24")
            return
    raise ValueError("no frame could be decoded")


def _check_file(path: Path) -> None:
    if not path.exists():
        raise MediaNotFoundError(f"File not found: {path}")
    if not path.is_file():
        raise UnsupportedMediaError(f"Not a file: {path}")
    if not os.access(path, os.R_OK):
        raise MediaAccessError(f"No permission to read: {path}")
    if path.stat().st_size == 0:
        raise CorruptMediaError(f"{path.name} is empty.")


def _classify(exc: BaseException, path: Path) -> MediaError:
    """Turn a PyAV open failure into the most helpful typed error."""
    kind = type(exc).__name__
    if kind in ("DecoderNotFoundError", "DemuxerNotFoundError"):
        return UnsupportedMediaError(f"{path.name} uses a format this build cannot read.")
    if kind == "InvalidDataError":
        return CorruptMediaError(f"{path.name} is damaged or is not a media file.")
    return CorruptMediaError(f"Could not open {path.name}: {exc}")


def _audio_codec_name(stream: av.audio.stream.AudioStream) -> str:
    try:
        return stream.codec_context.name
    except (*_AV_ERRORS, AttributeError):
        return "unknown"  # audio present but this build has no decoder for it


def _start_seconds(stream: av.video.stream.VideoStream) -> float:
    if stream.start_time is None or stream.time_base is None:
        return 0.0
    return float(stream.start_time * stream.time_base)


def _duration_seconds(
    container: av.container.InputContainer, stream: av.video.stream.VideoStream
) -> float | None:
    if stream.duration is not None and stream.time_base is not None:
        return float(stream.duration * stream.time_base)
    if container.duration is not None:
        return container.duration / 1_000_000  # container time base is microseconds
    return None


def _rotation_degrees(stream: av.video.stream.VideoStream) -> int:
    """Clockwise rotation from the file's ``rotate`` tag (0 when absent or odd)."""
    try:
        degrees = int(float(stream.metadata.get("rotate", 0))) % 360
    except (AttributeError, TypeError, ValueError):
        return 0
    return degrees if degrees in (90, 270, 180) else 0
