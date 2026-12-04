"""Thread pool that renders frames to glyphs. Bounded, ordered, Qt-free.

At most ``threads`` frames are in flight. A frame submitted while every thread
is busy is refused (the caller drops it), so memory stays flat. Results are
delivered in submission order: a frame that finishes after a newer one was
already delivered is discarded.
"""

from __future__ import annotations

import logging
import threading
import time
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass

import numpy as np

from pixel2glyph.core.pipeline import render_image
from pixel2glyph.core.renderer import GlyphFrame
from pixel2glyph.core.settings import RenderSettings

log = logging.getLogger(__name__)


@dataclass(frozen=True)
class RenderResult:
    """A finished render: the frame (None on failure), milliseconds spent, or the error."""

    frame: GlyphFrame | None
    ms: float
    error: Exception | None = None


class RenderPool:
    """Renders images on worker threads and reports results through ``on_result``.

    ``on_result`` runs on a worker thread while the pool lock is held, so it must
    be quick and must not call back into the pool (emitting a Qt signal is fine).
    """

    def __init__(self, threads: int, on_result: Callable[[RenderResult], None]) -> None:
        if threads < 1:
            raise ValueError("threads must be at least 1")
        self._threads = threads
        self._on_result = on_result
        self._executor = ThreadPoolExecutor(
            max_workers=threads, thread_name_prefix="pixel2glyph-render"
        )
        self._lock = threading.Lock()
        self._in_flight = 0
        self._seq = 0
        self._delivered = 0
        self._generation = 0
        self._closed = False
        self._dropped = 0

    @property
    def threads(self) -> int:
        """Number of worker threads."""
        return self._threads

    @property
    def dropped(self) -> int:
        """Frames refused because every thread was busy, plus frames that finished out of order."""
        return self._dropped

    def submit(
        self, image: np.ndarray, settings: RenderSettings, cell_aspect: float,
        glyphs: str, scale: float = 1.0,
    ) -> bool:
        """Queue one render. False when every thread is busy (the frame is dropped) or closed."""
        with self._lock:
            if self._closed:
                return False
            if self._in_flight >= self._threads:
                self._dropped += 1
                return False
            self._in_flight += 1
            self._seq += 1
            seq, generation = self._seq, self._generation
        self._executor.submit(
            self._job, seq, generation, image, settings, cell_aspect, glyphs, scale
        )
        return True

    def invalidate(self) -> None:
        """Discard results of renders already in flight (settings or media changed)."""
        with self._lock:
            self._generation += 1

    def shutdown(self) -> None:
        """Stop accepting work and wait for running renders. Safe to call twice."""
        with self._lock:
            self._closed = True
        self._executor.shutdown(wait=True, cancel_futures=True)

    def _job(
        self, seq: int, generation: int, image: np.ndarray, settings: RenderSettings,
        cell_aspect: float, glyphs: str, scale: float,
    ) -> None:
        started = time.perf_counter()
        frame: GlyphFrame | None = None
        error: Exception | None = None
        try:
            frame = render_image(image, settings, cell_aspect, scale, glyphs)
        except Exception as exc:  # thread boundary: report to the caller instead of dying silently
            log.exception("Render failed")
            error = exc
        ms = (time.perf_counter() - started) * 1000.0
        with self._lock:
            self._in_flight -= 1
            if self._closed or generation != self._generation:
                return
            if seq <= self._delivered:
                self._dropped += 1
                return
            self._delivered = seq
            try:
                self._on_result(RenderResult(frame, ms, error))
            except Exception:  # a broken callback must not kill the worker thread
                log.exception("Render result callback failed")
