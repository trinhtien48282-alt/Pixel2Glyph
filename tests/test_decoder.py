"""VideoDecoder: metadata, frames, seeking, errors. Uses generated clips only."""

import itertools
import os
from pathlib import Path

import pytest

pytest.importorskip("av")

from pixel2glyph.core.decoder import (  # noqa: E402
    CorruptMediaError,
    MediaAccessError,
    MediaError,
    MediaNotFoundError,
    VideoDecoder,
)


def test_metadata_matches_the_clip(clip) -> None:
    with VideoDecoder(clip.path) as decoder:
        info = decoder.info
    assert (info.width, info.height) == (clip.width, clip.height)
    assert info.fps == pytest.approx(24.0, abs=0.01)
    assert info.duration == pytest.approx(clip.seconds, abs=0.15)
    assert "mpeg4" in info.video_codec
    assert info.has_audio is False
    assert info.path == clip.path


def test_all_frames_with_strictly_increasing_times(clip) -> None:
    with VideoDecoder(clip.path) as decoder:
        frames = list(decoder.frames())
    assert abs(len(frames) - clip.frames) <= 1
    times = [f.time for f in frames]
    assert all(b > a for a, b in itertools.pairwise(times))
    assert times[0] == pytest.approx(0.0, abs=0.05)
    assert times[-1] == pytest.approx(clip.seconds - 1 / clip.fps, abs=0.1)
    first = frames[0].image
    assert first.shape == (clip.height, clip.width, 3) and first.dtype.name == "uint8"


def test_frame_content_is_decoded(clip) -> None:
    with VideoDecoder(clip.path) as decoder:
        frames = list(decoder.frames())
    first, last = frames[0].image, frames[-1].image
    assert first[:, :8].mean() > 150  # the bar starts at the left...
    assert last[:, -8:].mean() > 150  # ...and ends at the right
    assert first[:, -8:].mean() < 60


def test_seek_lands_within_one_frame_period(clip) -> None:
    period = 1 / clip.fps
    with VideoDecoder(clip.path) as decoder:
        frame = next(decoder.frames(start=1.0))
    assert 1.0 - 1e-3 <= frame.time <= 1.0 + period + 1e-3


def test_frames_can_be_restarted_and_seek_back(clip) -> None:
    with VideoDecoder(clip.path) as decoder:
        late = next(decoder.frames(start=1.5))
        early = next(decoder.frames(start=0.0))
        again = list(itertools.islice(decoder.frames(start=0.5), 3))
    assert early.time < 0.1 < late.time
    assert again[0].time >= 0.5 - 1e-3 and len(again) == 3


def test_seek_past_the_end_yields_nothing(clip) -> None:
    with VideoDecoder(clip.path) as decoder:
        assert list(decoder.frames(start=100.0)) == []


def test_close_is_idempotent_and_blocks_further_use(clip) -> None:
    decoder = VideoDecoder(clip.path)
    decoder.close()
    decoder.close()
    with pytest.raises(MediaError):
        next(decoder.frames())


def test_missing_file(tmp_path: Path) -> None:
    with pytest.raises(MediaNotFoundError):
        VideoDecoder(tmp_path / "nope.mp4")


def test_zero_byte_file(tmp_path: Path) -> None:
    empty = tmp_path / "empty.mp4"
    empty.write_bytes(b"")
    with pytest.raises(CorruptMediaError):
        VideoDecoder(empty)


def test_garbage_file(tmp_path: Path) -> None:
    junk = tmp_path / "junk.mp4"
    junk.write_text("this is not a video at all", encoding="utf-8")
    with pytest.raises(MediaError):
        VideoDecoder(junk)


def test_truncated_file(clip, tmp_path: Path) -> None:
    cut = tmp_path / "cut.mp4"
    cut.write_bytes(clip.path.read_bytes()[: clip.path.stat().st_size // 3])
    with pytest.raises(MediaError):
        with VideoDecoder(cut) as decoder:
            list(decoder.frames())


def test_unreadable_file(clip) -> None:
    os.chmod(clip.path, 0)
    try:
        if os.access(clip.path, os.R_OK):
            pytest.skip("permissions are not enforced here (running as root?)")
        with pytest.raises(MediaAccessError):
            VideoDecoder(clip.path)
    finally:
        os.chmod(clip.path, 0o644)
