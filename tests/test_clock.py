"""MediaClock with a fake wall clock."""

import pytest

from pixel2glyph.playback.clock import MediaClock


def make():
    now = [50.0]
    return MediaClock(now=lambda: now[0]), now


def test_not_running_holds_its_time():
    clock, now = make()
    clock.stop(3.0)
    now[0] += 10
    assert clock.time() == 3.0
    assert not clock.running


def test_runs_at_wall_speed():
    clock, now = make()
    clock.start(2.0)
    now[0] += 1.5
    assert clock.time() == pytest.approx(3.5)


def test_pause_and_resume_do_not_count_paused_time():
    clock, now = make()
    clock.start(0.0)
    now[0] += 1.0
    clock.pause()
    now[0] += 100
    assert clock.time() == pytest.approx(1.0)
    clock.resume()
    now[0] += 0.5
    assert clock.time() == pytest.approx(1.5)


def test_speed_scales_time_without_a_jump():
    clock, now = make()
    clock.start(0.0)
    now[0] += 1.0
    clock.set_speed(2.0)
    assert clock.time() == pytest.approx(1.0)
    now[0] += 1.0
    assert clock.time() == pytest.approx(3.0)


def test_set_speed_while_stopped_applies_on_start():
    clock, now = make()
    clock.set_speed(0.5)
    clock.start(0.0)
    now[0] += 2.0
    assert clock.time() == pytest.approx(1.0)


def test_invalid_speed_rejected():
    clock, _ = make()
    with pytest.raises(ValueError):
        clock.set_speed(0)


def test_small_error_is_corrected_gradually():
    clock, _ = make()
    clock.start(0.0)
    clock.correct(0.1, snap=0.15, gain=0.5)
    assert clock.time() == pytest.approx(0.05)
    clock.correct(0.1, snap=0.15, gain=0.5)
    assert clock.time() == pytest.approx(0.075)


def test_large_error_snaps_both_directions():
    clock, _ = make()
    clock.start(1.0)
    clock.correct(2.0)
    assert clock.time() == pytest.approx(2.0)
    clock.correct(0.5)
    assert clock.time() == pytest.approx(0.5)


def test_correct_is_ignored_when_not_running():
    clock, _ = make()
    clock.stop(1.0)
    clock.correct(5.0)
    assert clock.time() == 1.0
