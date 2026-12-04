"""RenderPool: bounded in-flight work, ordered delivery, invalidation, shutdown."""

import threading

import pytest

import pixel2glyph.core.render_pool as pool_module
from pixel2glyph.core.render_pool import RenderPool

WAIT = 5.0


class Collector:
    """Receives results; lets a test wait for a number of them."""

    def __init__(self):
        self.results = []
        self._cond = threading.Condition()

    def __call__(self, result):
        with self._cond:
            self.results.append(result)
            self._cond.notify_all()

    def wait_for(self, count):
        with self._cond:
            return self._cond.wait_for(lambda: len(self.results) >= count, WAIT)


@pytest.fixture
def controlled(monkeypatch):
    """Replace the renderer: an image named "slow" blocks until ``release`` is set."""
    release = threading.Event()
    started = threading.Semaphore(0)

    def fake_render(image, settings, cell_aspect, scale, glyphs):
        started.release()
        if image == "slow":
            assert release.wait(WAIT)
        if image == "boom":
            raise ValueError("bad frame")
        return f"frame-{image}"

    monkeypatch.setattr(pool_module, "render_image", fake_render)
    return release, started


def wait_until(predicate):
    done = threading.Event()
    waited = 0.0
    while not predicate() and waited < WAIT:
        done.wait(0.01)
        waited += 0.01
    return predicate()


def submit(pool, image):
    return pool.submit(image, None, 0.5, "ab")


def test_rejects_zero_threads():
    with pytest.raises(ValueError):
        RenderPool(0, lambda result: None)


def test_renders_and_reports_timing(controlled):
    collector = Collector()
    pool = RenderPool(1, collector)
    assert submit(pool, "a")
    assert collector.wait_for(1)
    pool.shutdown()
    result = collector.results[0]
    assert result.frame == "frame-a"
    assert result.error is None
    assert result.ms >= 0.0


def test_refuses_work_when_every_thread_is_busy(controlled):
    release, started = controlled
    collector = Collector()
    pool = RenderPool(2, collector)
    assert submit(pool, "slow")
    assert submit(pool, "slow")
    assert started.acquire(timeout=WAIT) and started.acquire(timeout=WAIT)
    assert submit(pool, "c") is False
    assert pool.dropped == 1
    release.set()
    assert collector.wait_for(1)  # at least one of the two finishes in order; the other may be stale
    pool.shutdown()


def test_in_flight_slot_is_freed_after_a_render(controlled):
    collector = Collector()
    pool = RenderPool(1, collector)
    for count, name in enumerate(("a", "b", "c"), start=1):
        assert submit(pool, name)
        assert collector.wait_for(count)
    pool.shutdown()
    assert [r.frame for r in collector.results] == ["frame-a", "frame-b", "frame-c"]


def test_a_frame_finishing_after_a_newer_one_is_discarded(controlled):
    release, started = controlled
    collector = Collector()
    pool = RenderPool(2, collector)
    assert submit(pool, "slow")  # sequence 1, blocks
    assert started.acquire(timeout=WAIT)
    assert submit(pool, "fast")  # sequence 2, finishes first
    assert collector.wait_for(1)
    release.set()  # sequence 1 now finishes: older than what was delivered
    assert wait_until(lambda: pool.dropped == 1)
    pool.shutdown()
    assert [r.frame for r in collector.results] == ["frame-fast"]


def test_invalidate_discards_renders_in_flight(controlled):
    release, started = controlled
    collector = Collector()
    pool = RenderPool(1, collector)
    assert submit(pool, "slow")
    assert started.acquire(timeout=WAIT)
    pool.invalidate()
    release.set()
    pool.shutdown()
    assert collector.results == []
    assert pool.dropped == 0  # discarded on purpose, not a dropped frame


def test_renders_after_invalidate_are_delivered(controlled):
    collector = Collector()
    pool = RenderPool(1, collector)
    pool.invalidate()
    assert submit(pool, "a")
    assert collector.wait_for(1)
    pool.shutdown()


def test_render_errors_are_reported_not_raised(controlled):
    collector = Collector()
    pool = RenderPool(1, collector)
    assert submit(pool, "boom")
    assert collector.wait_for(1)
    pool.shutdown()
    result = collector.results[0]
    assert result.frame is None
    assert isinstance(result.error, ValueError)


def test_a_failing_callback_does_not_stop_the_pool(controlled):
    collector = Collector()
    failed = []

    def flaky(result):
        collector(result)
        if not failed:
            failed.append(True)
            raise RuntimeError("callback bug")

    pool = RenderPool(1, flaky)
    assert submit(pool, "a")
    assert collector.wait_for(1)
    assert submit(pool, "b")  # the slot was freed despite the exception
    assert collector.wait_for(2)
    pool.shutdown()


def test_shutdown_refuses_new_work_and_is_repeatable(controlled):
    pool = RenderPool(1, lambda result: None)
    pool.shutdown()
    pool.shutdown()
    assert submit(pool, "a") is False
