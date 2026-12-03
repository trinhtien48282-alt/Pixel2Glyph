"""Generate small synthetic video files with PyAV so tests never need real media."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import numpy as np


@dataclass(frozen=True)
class Clip:
    """A generated video: where it is and what it should contain."""

    path: Path
    frames: int
    fps: int
    width: int
    height: int
    seconds: float


def write_clip(
    path: Path,
    seconds: float = 2.0,
    fps: int = 24,
    size: tuple[int, int] = (64, 48),
    codec: str = "mpeg4",
) -> Clip:
    """Write a video of a white bar sweeping left to right on black, and describe it.

    ``size`` must be even (yuv420p).
    """
    import av

    width, height = size
    count = round(seconds * fps)
    with av.open(str(path), mode="w") as container:
        stream = container.add_stream(codec, rate=fps)
        stream.width = width
        stream.height = height
        stream.pix_fmt = "yuv420p"
        for index in range(count):
            image = np.zeros((height, width, 3), dtype=np.uint8)
            left = index * (width - 8) // max(1, count - 1)
            image[:, left : left + 8] = 255
            frame = av.VideoFrame.from_ndarray(image, format="rgb24")
            frame.pts = index
            for packet in stream.encode(frame):
                container.mux(packet)
        for packet in stream.encode():
            container.mux(packet)
    return Clip(path, count, fps, width, height, seconds)
