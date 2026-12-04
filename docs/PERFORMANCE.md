# Performance design

How Pixel2Glyph keeps playback smooth, what it measures, and what it does not do.
Measured numbers live in `docs/BENCHMARK.md`, written by `scripts/benchmark.py`.
No speed target is promised before that benchmark has been run on your machine.

## Pipeline

```
decode thread -> bounded queue (frame buffer) -> GUI thread picks the due frame
   -> render pool (threads) -> ordered result -> GUI thread paints it
```

- **Decoding** runs on one thread and queues at most *frame buffer* frames (default 6).
- **Picking** runs on the GUI thread every 4 ms. The media clock decides which frame is due. Audio is the master clock; late frames are dropped, early frames wait.
- **Rendering** (image to glyphs) runs on a pool of worker threads. At most one frame per thread is in flight, so memory stays flat. When every thread is busy the new frame is dropped and counted.
- **Ordered delivery.** Results carry a sequence number. A frame that finishes after a newer one was already shown is discarded. Changing settings or opening other media discards every render still in flight.
- **Latency compensation.** The player releases frames `lead` seconds early, where `lead` is the smoothed render time (at most 0.15 s). A frame that takes 20 ms to render is on screen at its time instead of 20 ms late.
- **Painting** stays on the GUI thread (Qt requirement).

## Frame skipping

Always on. Frames are skipped when:

1. the media clock is ahead of them (a newer frame is already due),
2. every render thread is busy,
3. the FPS setting is lower than the source rate. Rendering never goes above the source rate, whatever the setting says, so "60 FPS" on a 30 FPS video renders 30 frames per second. Audio is not affected by any of this.

Only 1 and 2 count as *dropped frames* in the statistics. Frames skipped on purpose by the FPS setting do not.

## Adaptive resolution (off by default)

When on, the character grid shrinks in steps (100%, 75%, 50%, 35%, 25%) while the smoothed render time is above the budget, and grows back when the predicted time at the larger size is under 70% of the budget. The budget is the frame period times the thread count times 0.85. Cost grows with the square of the scale. After each change it waits 20 frames. The picture still fills the viewport, only with larger characters. The statistics show the current scale.

The 0.85 factor assumes threads scale well. Check the thread columns in `docs/BENCHMARK.md`: NumPy releases the GIL in many operations but not all, so scaling may be lower than linear on your machine.

## Hardware decoding (off by default)

When on, each hardware device type the PyAV build knows is tried in turn. A device counts only if it decodes and converts a real frame; otherwise decoding falls back to software without any message. The statistics show the decoder actually in use ("hardware (vaapi)" or "software"). Whether it works depends on the PyAV build, drivers and codec, and was not tested on real hardware by the author of this phase. It applies from the next play or seek. A device that fails in the middle of a video stops playback with an error; turn the option off in that case.

## GPU rendering: not implemented

Decision, made without a hardware spike: there is no GPU backend and the UI never offers one. PySide6 has no simple compute path, and a real GPU path (OpenCL, CUDA or Vulkan compute) would add a heavy, platform-specific dependency for a conversion that vectorized NumPy already does in milliseconds at the default grid. The statistics say "CPU (NumPy)". If a benchmark on the 4K preset ever shows the CPU path cannot be made fast enough, revisit this with a real prototype.

## Statistics (View > Performance...)

| Row | Meaning |
|---|---|
| Render FPS | Rendered frames put on screen per second, over the last 2 seconds |
| Source FPS | Frame rate the file reports |
| Process time | Smoothed render time of one frame on a worker thread |
| Dropped frames | Frames skipped by rules 1 and 2 above since the file was opened |
| Backend | CPU (NumPy) and the render thread count |
| Decoder | Hardware device in use, or software |
| Character grid | Current grid, and the adaptive scale when it is below 100% |
| GUI stall (10 s) | Longest delay of a 10 ms GUI timer beyond its interval in the last 10 seconds. Measured only while the dialog is open |

## Manual checks still needed

- Memory over a 10 minute run stays flat (watch the process in a system monitor; growth is a bug).
- GUI stall stays under 100 ms during playback.
- The statistics match the debug log (`uv run pixel2glyph --debug`).
