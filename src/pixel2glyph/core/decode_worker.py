"""Decode a video on a worker thread and hand frames over through a bounded queue."""

from __future__ import annotations

import logging
import queue
import threading
from dataclasses import dataclass

from pixel2glyph.core.decoder import CorruptMediaError, DecodedFrame, MediaError, VideoDecoder

log = logging.getLogger(__name__)

_PUT_TIMEOUT = 0.05  # how often a blocked worker re-checks for a stop request


@dataclass(frozen=True)
class WorkerEnd:
    """Last queue item: the video ended (``error`` is None) or decoding failed."""

    error: MediaError | None = None


class DecodeWorker:
    """Runs a VideoDecoder on its own thread; the queue never holds more than ``buffer`` frames.

    The worker owns the decoder from ``start()`` on and closes it when it
    finishes or is stopped. Consumers call ``get()``; the final item is a WorkerEnd.
    """

    def __init__(self, decoder: VideoDecoder, start: float = 0.0, buffer: int = 6) -> None:
        if buffer < 1:
            raise ValueError("buffer must be at least 1")
        self._decoder = decoder
        self._start_at = start
        self._queue: queue.Queue[DecodedFrame | WorkerEnd] = queue.Queue(maxsize=buffer)
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._run, name="pixel2glyph-decode", daemon=True)
        self._started = False

    def start(self) -> None:
        """Begin decoding. Call once."""
        self._started = True
        self._thread.start()

    def get(self) -> DecodedFrame | WorkerEnd | None:
        """Return the next item without waiting, or None when nothing is ready."""
        try:
            return self._queue.get_nowait()
        except queue.Empty:
            return None

    @property
    def alive(self) -> bool:
        """True while the thread is running."""
        return self._thread.is_alive()

    def stop(self, timeout: float = 2.0) -> bool:
        """Ask the thread to finish and wait up to ``timeout`` seconds.

        Returns True when the thread has ended and the decoder is closed.
        """
        self._stop.set()
        if not self._started:
            self._decoder.close()
            return True
        self._thread.join(timeout)
        if self._thread.is_alive():
            log.warning("Decode thread did not stop within %.1f s", timeout)
            return False
        return True

    def _run(self) -> None:
        try:
            end = WorkerEnd()
            try:
                for frame in self._decoder.frames(self._start_at):
                    if not self._put(frame):
                        return
            except MediaError as exc:
                log.exception("Decoding failed")
                end = WorkerEnd(exc)
            except Exception as exc:  # thread boundary: report instead of dying silently
                log.exception("Decode thread crashed")
                end = WorkerEnd(CorruptMediaError(f"Decoding failed: {exc}"))
            self._put(end)
        finally:
            self._decoder.close()

    def _put(self, item: DecodedFrame | WorkerEnd) -> bool:
        """Queue ``item``, waiting for room; False if a stop was requested first."""
        while not self._stop.is_set():
            try:
                self._queue.put(item, timeout=_PUT_TIMEOUT)
            except queue.Full:
                continue
            return True
        return False
