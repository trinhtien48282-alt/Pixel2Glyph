"""DecodeWorker: delivery, bounded queue, fast shutdown, error reporting."""

import time

import pytest

pytest.importorskip("av")

from clipmaker import write_clip  # noqa: E402

from pixel2glyph.core.decode_worker import DecodeWorker, WorkerEnd  # noqa: E402
from pixel2glyph.core.decoder import MediaError, VideoDecoder  # noqa: E402


def drain(worker: DecodeWorker, timeout: float = 10.0) -> list:
    items = []
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        item = worker.get()
        if item is None:
            time.sleep(0.002)
            continue
        items.append(item)
        if isinstance(item, WorkerEnd):
            return items
    raise AssertionError("worker did not finish in time")


def test_delivers_every_frame_then_an_end_marker(clip) -> None:
    worker = DecodeWorker(VideoDecoder(clip.path), buffer=4)
    worker.start()
    items = drain(worker)
    assert isinstance(items[-1], WorkerEnd) and items[-1].error is None
    frames = items[:-1]
    assert abs(len(frames) - clip.frames) <= 1
    assert all(b.time > a.time for a, b in zip(frames, frames[1:]))
    assert worker.stop() is True


def test_start_position_is_honoured(clip) -> None:
    worker = DecodeWorker(VideoDecoder(clip.path), start=1.0)
    worker.start()
    items = drain(worker)
    assert items[0].time >= 1.0 - 1e-3
    worker.stop()


def test_queue_is_bounded_and_stop_is_fast(tmp_path) -> None:
    long_clip = write_clip(tmp_path / "long.mp4", seconds=6.0)
    worker = DecodeWorker(VideoDecoder(long_clip.path), buffer=2)
    worker.start()
    time.sleep(0.5)  # nobody consumes: the worker must block on the full queue
    assert worker._queue.qsize() <= 2
    assert worker.alive
    started = time.monotonic()
    assert worker.stop() is True
    assert time.monotonic() - started < 2.0
    assert not worker.alive


def test_stop_before_start_closes_the_decoder(clip) -> None:
    decoder = VideoDecoder(clip.path)
    worker = DecodeWorker(decoder)
    assert worker.stop() is True
    with pytest.raises(MediaError):
        next(decoder.frames())


def test_decoder_errors_become_an_end_marker(clip) -> None:
    class Broken:
        info = None

        def frames(self, start: float = 0.0):
            raise MediaError("boom")
            yield  # pragma: no cover

        def close(self) -> None:
            pass

    worker = DecodeWorker(Broken())  # type: ignore[arg-type]
    worker.start()
    end = drain(worker)[-1]
    assert isinstance(end, WorkerEnd) and "boom" in str(end.error)
    worker.stop()


def test_buffer_must_be_positive(clip) -> None:
    with pytest.raises(ValueError):
        DecodeWorker(VideoDecoder(clip.path), buffer=0)
