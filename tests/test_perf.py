"""Performance helpers: settings, frame pacing, adaptive scale, statistics, stall probe."""

import pytest

from pixel2glyph.core.perf import (
    AdaptiveScale,
    FrameGate,
    PerfStats,
    PerformanceSettings,
    StallProbe,
    effective_fps,
)


class Clock:
    def __init__(self):
        self.t = 10.0

    def __call__(self):
        return self.t


def test_defaults_are_conservative():
    settings = PerformanceSettings()
    assert settings.max_threads == 0
    assert not settings.adaptive_resolution
    assert not settings.hardware_decode
    assert 1 <= settings.thread_count() <= 4


def test_explicit_thread_count_is_used():
    assert PerformanceSettings(max_threads=7).thread_count() == 7


def test_from_mapping_keeps_good_values_and_defaults_bad_ones():
    raw = {"max_threads": 3, "frame_buffer": 0, "adaptive_resolution": "yes", "hardware_decode": True, "junk": 1}
    settings = PerformanceSettings.from_mapping(raw)
    assert settings.max_threads == 3
    assert settings.frame_buffer == PerformanceSettings().frame_buffer  # 0 is below the minimum
    assert settings.adaptive_resolution is False  # a string is not a bool
    assert settings.hardware_decode is True


def test_from_mapping_rejects_bool_for_int_and_huge_values():
    settings = PerformanceSettings.from_mapping({"max_threads": True, "frame_buffer": 10_000})
    assert settings == PerformanceSettings()


@pytest.mark.parametrize(
    ("setting", "source", "expected"),
    [("native", 24.0, 24.0), ("60", 30.0, 30.0), ("15", 30.0, 15.0), ("30", 0.0, 30.0), ("native", 0.0, 30.0)],
)
def test_effective_fps(setting, source, expected):
    assert effective_fps(setting, source) == expected


def test_gate_lets_everything_through_when_the_cap_is_not_below_the_source():
    gate = FrameGate(now=Clock())
    assert all(gate.accept("native", 30.0) for _ in range(5))
    assert all(gate.accept("60", 30.0) for _ in range(5))
    assert all(gate.accept("30", 30.0) for _ in range(5))


def test_gate_halves_a_30_fps_source_at_15_fps():
    clock = Clock()
    gate = FrameGate(now=clock)
    accepted = []
    for _ in range(10):
        accepted.append(gate.accept("15", 30.0))
        clock.t += 1 / 30
    assert accepted == [True, False] * 5


def test_gate_tolerates_timing_jitter():
    clock = Clock()
    gate = FrameGate(now=clock)
    assert gate.accept("30", 60.0)
    clock.t += 0.030  # 3 ms early for a 33 ms interval: still accepted
    assert gate.accept("30", 60.0)


def test_adaptive_scale_starts_full_and_steps_down_when_over_budget():
    scale = AdaptiveScale(cooldown=3)
    assert scale.scale == 1.0
    changes = [scale.observe(50.0, 20.0) for _ in range(3)]
    assert changes == [False, False, True]
    assert scale.scale == 0.75


def test_adaptive_scale_waits_for_the_cooldown_after_a_change():
    scale = AdaptiveScale(cooldown=3)
    for _ in range(3):
        scale.observe(50.0, 20.0)
    assert scale.observe(50.0, 20.0) is False  # cooldown restarts
    assert scale.scale == 0.75


def test_adaptive_scale_stops_at_the_smallest_level():
    scale = AdaptiveScale(cooldown=1)
    for _ in range(50):
        scale.observe(1000.0, 1.0)
    assert scale.scale == AdaptiveScale.LEVELS[-1]


def test_adaptive_scale_recovers_when_there_is_headroom():
    scale = AdaptiveScale(cooldown=1)
    scale.observe(50.0, 20.0)
    assert scale.scale == 0.75
    # at 0.75 a frame takes 5 ms; at 1.0 it would take 5 / 0.5625 = 8.9 ms, well under 20 ms
    scale.observe(5.0, 20.0)
    assert scale.scale == 1.0


def test_adaptive_scale_does_not_flap_near_the_budget():
    scale = AdaptiveScale(cooldown=1)
    scale.observe(50.0, 20.0)
    assert scale.scale == 0.75
    for _ in range(20):
        scale.observe(12.0, 20.0)  # 12 / 0.5625 = 21 ms at full size: would be over budget
    assert scale.scale == 0.75


def test_adaptive_scale_reset():
    scale = AdaptiveScale(cooldown=1)
    scale.observe(50.0, 20.0)
    scale.reset()
    assert scale.scale == 1.0


def test_stats_render_fps_over_a_window():
    clock = Clock()
    stats = PerfStats(now=clock, window=2.0)
    assert stats.render_fps == 0.0
    for _ in range(11):
        stats.record_shown()
        clock.t += 0.1
    assert stats.render_fps == pytest.approx(10.0)
    clock.t += 5.0  # playback stopped
    assert stats.render_fps == 0.0


def test_stats_process_time_is_smoothed():
    stats = PerfStats(now=Clock())
    assert stats.process_ms == 0.0
    stats.record_render(10.0)
    assert stats.process_ms == 10.0
    stats.record_render(20.0)
    assert 10.0 < stats.process_ms < 20.0
    stats.reset()
    assert stats.process_ms == 0.0


def test_stall_probe_reports_delay_beyond_the_interval():
    clock = Clock()
    probe = StallProbe(interval=0.01, window=10.0, now=clock)
    assert probe.longest_stall() == 0.0
    for gap in (0.01, 0.01, 0.15, 0.01):
        probe.tick()
        clock.t += gap
    probe.tick()
    assert probe.longest_stall() == pytest.approx(0.14)


def test_stall_probe_forgets_old_gaps():
    clock = Clock()
    probe = StallProbe(interval=0.01, window=1.0, now=clock)
    probe.tick()
    clock.t += 5.0
    probe.tick()  # a 5 s stall
    clock.t += 2.0
    probe.tick()  # 2 s later the 5 s stall is outside the 1 s window
    assert probe.longest_stall() == pytest.approx(2.0 - 0.01)
