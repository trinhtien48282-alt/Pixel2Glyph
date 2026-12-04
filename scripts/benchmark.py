"""Render benchmark: milliseconds per frame for each grid preset, and thread-pool throughput.

Run from the project root:

    uv run python scripts/benchmark.py

It renders a synthetic 1920x1080 frame (no Qt, no files) with the default settings and
writes a Markdown report to docs/BENCHMARK.md. It measures the glyph conversion only:
rasterizing and painting in the Qt viewport are not included.
"""

from __future__ import annotations

import argparse
import os
import platform
import statistics
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np

from pixel2glyph.core.character_mapper import get_glyphs
from pixel2glyph.core.pipeline import render_image
from pixel2glyph.core.settings import PRESETS, RenderSettings

CELL_ASPECT = 0.5
WARMUP = 3


def synthetic_frame(width: int = 1920, height: int = 1080) -> np.ndarray:
    """A deterministic colorful frame: gradients plus noise."""
    rng = np.random.default_rng(0)
    x = np.linspace(0, 255, width, dtype=np.float32)[None, :]
    y = np.linspace(0, 255, height, dtype=np.float32)[:, None]
    frame = np.stack(
        [np.broadcast_to(x, (height, width)), np.broadcast_to(y, (height, width)),
         np.broadcast_to((x + y) / 2, (height, width))],
        axis=-1,
    )
    noise = rng.integers(-20, 20, size=frame.shape)
    return np.clip(frame + noise, 0, 255).astype(np.uint8)


def time_single(image: np.ndarray, settings: RenderSettings, glyphs: str, frames: int) -> list[float]:
    for _ in range(WARMUP):
        render_image(image, settings, CELL_ASPECT, glyphs=glyphs)
    times = []
    for _ in range(frames):
        started = time.perf_counter()
        render_image(image, settings, CELL_ASPECT, glyphs=glyphs)
        times.append((time.perf_counter() - started) * 1000.0)
    return times


def throughput(image: np.ndarray, settings: RenderSettings, glyphs: str, frames: int, threads: int) -> float:
    """Frames per second when ``frames`` renders are spread over ``threads`` threads."""
    with ThreadPoolExecutor(max_workers=threads) as pool:
        list(pool.map(lambda _: render_image(image, settings, CELL_ASPECT, glyphs=glyphs), range(WARMUP)))
        started = time.perf_counter()
        list(pool.map(lambda _: render_image(image, settings, CELL_ASPECT, glyphs=glyphs), range(frames)))
        return frames / (time.perf_counter() - started)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--frames", type=int, default=40, help="frames per measurement (default 40)")
    parser.add_argument("--out", type=Path, default=Path("docs/BENCHMARK.md"))
    args = parser.parse_args()

    image = synthetic_frame()
    cpus = os.cpu_count() or 1
    thread_counts = sorted({1, 2, 4, cpus})
    rows = []
    for name in PRESETS:
        settings = RenderSettings(resolution=name)
        glyphs = get_glyphs(settings.charset, settings.custom_charset)
        grid = render_image(image, settings, CELL_ASPECT, glyphs=glyphs)
        times = time_single(image, settings, glyphs, args.frames)
        fps = [throughput(image, settings, glyphs, args.frames, n) for n in thread_counts]
        rows.append((name, f"{grid.cols}x{grid.rows}", statistics.median(times), max(times), fps))
        print(f"{name:8} {grid.cols}x{grid.rows:<4} median {rows[-1][2]:7.1f} ms   "
              + "  ".join(f"{n}t {f:6.1f} fps" for n, f in zip(thread_counts, fps)))

    header = "| Preset | Grid for 16:9 | Median ms/frame | Worst ms | " + " | ".join(
        f"fps, {n} thread{'s' if n > 1 else ''}" for n in thread_counts) + " |"
    lines = [
        "# Render benchmark",
        "",
        f"- Python {platform.python_version()}, NumPy {np.__version__}, {platform.system()} {platform.machine()}, "
        f"{cpus} logical CPUs",
        f"- Source frame 1920x1080 (synthetic), default render settings, {args.frames} frames per measurement",
        "- Glyph conversion only: rasterizing and painting in the Qt viewport are not included",
        "- Thread columns show frames per second with that many render threads (this is what the render pool does)",
        "",
        header,
        "|" + "---|" * (4 + len(thread_counts)),
    ]
    for name, grid, median, worst, fps in rows:
        lines.append(f"| {name} | {grid} | {median:.1f} | {worst:.1f} | " + " | ".join(f"{f:.1f}" for f in fps) + " |")
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"\nWrote {args.out}")


if __name__ == "__main__":
    main()
