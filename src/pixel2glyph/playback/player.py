"""Silent video playback on the wall clock. No audio, pause or seek yet (Phase 4)."""

from __future__ import annotations

import logging
import time
from pathlib import Path

from PySide6.QtCore import QObject, QTimer, Signal

from pixel2glyph.core.decode_worker import DecodeWorker, WorkerEnd
from pixel2glyph.core.decoder import DecodedFrame, VideoDecoder, VideoInfo

log = logging.getLogger(__name__)

_TICK_MS = 4


class VideoPlayer(QObject):
    """Plays one video: decoding runs on a worker thread, frames appear on time.

    Signals (all emitted on the GUI thread): ``frame_ready(DecodedFrame)`` for each
    frame that is due, ``finished()`` after the last frame, ``failed(str)`` when
    decoding breaks. A frame that is already late when its turn comes is skipped
    in favour of the newest due frame.
    """

    frame_ready = Signal(object)
    finished = Signal()
    failed = Signal(str)

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self.info: VideoInfo | None = None
        self._worker: DecodeWorker | None = None
        self._pending: DecodedFrame | None = None
        self._anchor: tuple[float, float] | None = None  # (wall clock, media time)
        self._timer = QTimer(self)
        self._timer.setInterval(_TICK_MS)
        self._timer.timeout.connect(self._tick)

    @property
    def playing(self) -> bool:
        """True while a video is being played."""
        return self._worker is not None

    def open(self, path: Path) -> VideoInfo:
        """Open ``path`` (stopping any current video). Raises MediaError on failure."""
        self.stop()
        decoder = VideoDecoder(path)
        self.info = decoder.info
        self._worker = DecodeWorker(decoder)
        return decoder.info

    def play(self) -> None:
        """Start the opened video from the beginning."""
        if self._worker is not None:
            self._worker.start()
            self._timer.start()

    def stop(self) -> None:
        """Stop playback and release the file. Waits up to 2 s for the thread."""
        self._timer.stop()
        worker, self._worker = self._worker, None
        if worker is not None:
            worker.stop()
        self._pending = None
        self._anchor = None

    def _tick(self) -> None:
        worker = self._worker
        if worker is None:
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
                if self._anchor is None:
                    self._anchor = (time.perf_counter(), item.time)
            wall, media = self._anchor  # type: ignore[misc]  # set with the first frame
            if self._pending.time > media + (time.perf_counter() - wall):
                break
            due, self._pending = self._pending, None
        if due is not None:
            self.frame_ready.emit(due)
        if end is not None:
            self.stop()
            if end.error is not None:
                self.failed.emit(str(end.error))
            else:
                self.finished.emit()
