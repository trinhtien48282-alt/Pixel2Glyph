"""Media clock: media time as a function of wall time, with speed, pause and drift correction."""

from __future__ import annotations

import time
from collections.abc import Callable


class MediaClock:
    """Media time that advances at ``speed`` media seconds per wall second while running.

    ``correct()`` nudges the time toward a reference clock (the audio device).
    That keeps audio the master clock without making video steps jittery,
    because audio devices report their position in coarse steps.
    """

    def __init__(self, now: Callable[[], float] = time.perf_counter) -> None:
        self._now = now
        self._base = 0.0
        self._anchor: float | None = None  # wall time of the last anchor; None when not running
        self._speed = 1.0

    @property
    def running(self) -> bool:
        """True between ``start``/``resume`` and ``pause``/``stop``."""
        return self._anchor is not None

    def time(self) -> float:
        """Current media time in seconds."""
        if self._anchor is None:
            return self._base
        return self._base + (self._now() - self._anchor) * self._speed

    def start(self, media_time: float) -> None:
        """Run from ``media_time``."""
        self._base = media_time
        self._anchor = self._now()

    def stop(self, media_time: float = 0.0) -> None:
        """Stop, holding ``media_time``."""
        self._base = media_time
        self._anchor = None

    def pause(self) -> None:
        """Stop, holding the current time."""
        self._base = self.time()
        self._anchor = None

    def resume(self) -> None:
        """Run on from the held time. No-op when already running."""
        if self._anchor is None:
            self._anchor = self._now()

    def set_speed(self, speed: float) -> None:
        """Change the speed without a jump in media time."""
        if speed <= 0:
            raise ValueError("speed must be positive")
        self._base = self.time()
        if self._anchor is not None:
            self._anchor = self._now()
        self._speed = speed

    def correct(self, reference: float, snap: float = 0.15, gain: float = 0.02) -> None:
        """Move toward ``reference`` media time. No-op when not running.

        An error above ``snap`` seconds is removed at once; a smaller one is
        removed by the fraction ``gain`` per call.
        """
        if self._anchor is None:
            return
        error = reference - self.time()
        self._base += error if abs(error) > snap else error * gain
