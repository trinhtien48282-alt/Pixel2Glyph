"""Performance helpers: settings, statistics, frame pacing, adaptive resolution. No Qt."""

from __future__ import annotations

import logging
import os
import time
from collections import deque
from collections.abc import Callable, Mapping
from dataclasses import dataclass, fields
from typing import Any

log = logging.getLogger(__name__)

MAX_THREADS = 32
MAX_BUFFER = 30
_AUTO_THREAD_CAP = 4
_DEFAULT_FPS = 30.0  # used when a file does not report its frame rate
_LIMITS = {"max_threads": (0, MAX_THREADS), "frame_buffer": (1, MAX_BUFFER)}


@dataclass(frozen=True)
class PerformanceSettings:
    """Processing options, saved with the app settings.

    ``max_threads`` 0 means automatic. ``frame_buffer`` is the number of decoded
    frames the decoder may queue. ``adaptive_resolution`` lets the player lower
    the character grid when rendering cannot keep up. ``hardware_decode`` asks
    for hardware video decoding; the decoder falls back to software when it fails.
    """

    max_threads: int = 0
    frame_buffer: int = 6
    adaptive_resolution: bool = False
    hardware_decode: bool = False

    def thread_count(self) -> int:
        """Render threads to use."""
        if self.max_threads > 0:
            return self.max_threads
        return max(1, min(_AUTO_THREAD_CAP, os.cpu_count() or 1))

    @classmethod
    def from_mapping(cls, raw: Mapping[str, Any]) -> PerformanceSettings:
        """Build settings from parsed JSON, using defaults for bad or missing values."""
        defaults = cls()
        values: dict[str, Any] = {}
        for field in fields(cls):
            if field.name not in raw:
                continue
            value = raw[field.name]
            ok = type(value) is type(getattr(defaults, field.name))  # also rejects bool for int
            if ok and field.name in _LIMITS:
                low, high = _LIMITS[field.name]
                ok = low <= value <= high
            if ok:
                values[field.name] = value
            else:
                log.warning("Ignoring performance setting %r=%r", field.name, value)
        return cls(**values)


def effective_fps(setting: str, source_fps: float) -> float:
    """Frame rate the renderer aims for: the FPS setting, never above the source rate."""
    source = source_fps if source_fps > 0 else _DEFAULT_FPS
    if setting == "native":
        return source
    return min(float(setting), source)


class FrameGate:
    """Skips frames so rendering does not exceed the FPS setting. Uses wall time.

    "native", or a setting at or above the source rate, lets every frame through,
    so no work is skipped needlessly. A frame arriving a little early (jitter)
    still passes: the gap must reach 75% of the target interval to be refused.
    """

    _TOLERANCE = 0.75

    def __init__(self, now: Callable[[], float] = time.perf_counter) -> None:
        self._now = now
        self._last: float | None = None

    def accept(self, setting: str, source_fps: float) -> bool:
        """True when the frame arriving now should be rendered."""
        if setting == "native" or source_fps <= 0 or float(setting) >= source_fps:
            return True
        now = self._now()
        if self._last is not None and now - self._last < self._TOLERANCE / float(setting):
            return False
        self._last = now
        return True


class AdaptiveScale:
    """Picks a grid scale from measured render times.

    Cost grows with the square of the scale. When the smoothed render time is
    above the budget the scale steps down; it steps back up only when the
    predicted time at the larger scale is well inside the budget. After every
    change it waits ``cooldown`` frames so the new cost can settle.
    """

    LEVELS = (1.0, 0.75, 0.5, 0.35, 0.25)
    _ALPHA = 0.2
    _HEADROOM = 0.7

    def __init__(self, cooldown: int = 20) -> None:
        self._cooldown = cooldown
        self.reset()

    @property
    def scale(self) -> float:
        """Current grid scale, 1.0 = full size."""
        return self.LEVELS[self._level]

    def reset(self) -> None:
        """Back to full size."""
        self._level = 0
        self._ema: float | None = None
        self._since = 0

    def observe(self, ms: float, budget_ms: float) -> bool:
        """Feed one frame's render time. Returns True when the scale changed."""
        self._ema = ms if self._ema is None else self._ema * (1 - self._ALPHA) + ms * self._ALPHA
        self._since += 1
        if self._since < self._cooldown:
            return False
        if self._ema > budget_ms and self._level < len(self.LEVELS) - 1:
            self._level += 1
        elif self._level > 0 and self._ema <= budget_ms:
            ratio = (self.LEVELS[self._level - 1] / self.LEVELS[self._level]) ** 2
            if self._ema * ratio >= budget_ms * self._HEADROOM:
                return False
            self._level -= 1
        else:
            return False
        self._ema = None
        self._since = 0
        return True


class PerfStats:
    """Render FPS and smoothed render time. GUI thread only."""

    _ALPHA = 0.2

    def __init__(self, now: Callable[[], float] = time.perf_counter, window: float = 2.0) -> None:
        self._now = now
        self._window = window
        self._shown: deque[float] = deque()
        self._ms: float | None = None

    def reset(self) -> None:
        """Forget everything."""
        self._shown.clear()
        self._ms = None

    def record_shown(self) -> None:
        """A rendered frame was put on screen."""
        self._shown.append(self._now())
        self._trim()

    def record_render(self, ms: float) -> None:
        """One frame took ``ms`` milliseconds to render."""
        self._ms = ms if self._ms is None else self._ms * (1 - self._ALPHA) + ms * self._ALPHA

    @property
    def process_ms(self) -> float:
        """Smoothed render time per frame in milliseconds (0 before the first frame)."""
        return self._ms or 0.0

    @property
    def render_fps(self) -> float:
        """Frames put on screen per second over the last few seconds."""
        self._trim()
        if len(self._shown) < 2:
            return 0.0
        span = self._shown[-1] - self._shown[0]
        return (len(self._shown) - 1) / span if span > 0 else 0.0

    def _trim(self) -> None:
        cutoff = self._now() - self._window
        while self._shown and self._shown[0] < cutoff:
            self._shown.popleft()


class StallProbe:
    """Measures how long the GUI thread went without running a timer.

    Call ``tick`` from a regular timer of ``interval`` seconds. ``longest_stall``
    is the worst delay beyond that interval over the last ``window`` seconds.
    """

    def __init__(
        self, interval: float = 0.01, window: float = 10.0,
        now: Callable[[], float] = time.perf_counter,
    ) -> None:
        self._interval = interval
        self._window = window
        self._now = now
        self._last: float | None = None
        self._gaps: deque[tuple[float, float]] = deque()

    def tick(self) -> None:
        """Record one timer firing."""
        now = self._now()
        if self._last is not None:
            self._gaps.append((now, now - self._last))
        self._last = now
        while self._gaps and self._gaps[0][0] < now - self._window:
            self._gaps.popleft()

    def longest_stall(self) -> float:
        """Worst delay in seconds beyond the timer interval, 0 when there is no data."""
        worst = max((gap for _, gap in self._gaps), default=0.0)
        return max(0.0, worst - self._interval)
