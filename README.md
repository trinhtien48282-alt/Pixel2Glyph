# Pixel2Glyph

Desktop media player that renders video as colored ASCII.

**Status: Phase 5 (performance).** Plays videos with sound as ASCII, with pause, seek, volume, speed, loop, frame step and a playlist. Rendering runs on a thread pool with frame skipping, an FPS cap, optional adaptive resolution and hardware decoding, and a statistics panel. Images open as ASCII too. See [ROADMAP.md](ROADMAP.md).

## Requirements

- Python 3.12+
- [uv](https://docs.astral.sh/uv/)
- Audio output needs a working system audio device (PipeWire or PulseAudio on Linux). Without one, video still plays silently and the window says so.

## Install and run

```bash
uv sync
uv run pixel2glyph
uv run pixel2glyph --debug    # also print debug logs to the terminal
```

## Use

- `File > Open File...` (Ctrl+O): open an image (PNG, JPEG, BMP, GIF first frame, WebP, TIFF) or a video (MP4, M4V, MKV, WebM, AVI, MOV, FLV, WMV, MPG, TS; what actually opens depends on the codecs in your PyAV build).
- `File > Open Folder...` (Ctrl+Shift+O): put every video directly inside a folder in the playlist (natural name order) and play the first.
- Drag and drop files or folders onto the window. Dropped items replace the playlist.
- When a video ends, the next playlist item plays. Previous and Next buttons are enabled only when there is an item to go to.
- `View > Settings...` (Ctrl+,): change rendering; the picture updates live and settings are saved on exit.
- `View > Performance...` (Ctrl+Shift+P): render threads, frame buffer, adaptive resolution, hardware decoding, and live statistics. See [docs/PERFORMANCE.md](docs/PERFORMANCE.md).
- Zoom: mouse wheel (about the cursor), `Ctrl++` / `Ctrl+-`, `Ctrl+0` to fit; drag to pan when zoomed.
- Fullscreen: `F11`, the control bar button, or double-click the picture. `Esc` leaves fullscreen. Fullscreen hides the control bar; use the keys below.
- The picture is always drawn at the source image's aspect ratio, at every resolution.

### Playback keys

| Key | Action |
|---|---|
| Space | Play / pause |
| S | Stop (back to the start) |
| Left / Right | Seek 5 s back / forward |
| , / . | Previous / next frame (pauses playback) |
| P / N | Previous / next playlist item |
| Up / Down | Volume +5 / -5 |
| M | Mute |
| L | Loop the current video |
| Ctrl+S | Save screenshot (PNG) |

The seek bar jumps to where you click and seeks when you release. Speeds: 0.25x, 0.5x, 1x, 1.5x, 2x (`Playback > Playback Speed` or the control bar).

### How playback works

- Video and audio decode on worker threads. Rendering to glyphs runs on a pool of render threads (at most one frame in flight per thread, results shown in order). Painting stays on the GUI thread, so a very large window can still cost time there.
- Frames are skipped, never queued: a frame is dropped when a newer one is already due or when every render thread is busy.
- Audio is the master clock: the device position pulls the video clock, late frames are dropped, early frames wait. Without audio the video follows the wall clock.
- At any speed other than 1x the video plays **without sound**.
- Pause releases the audio device; play reopens it at the paused position.
- Seeking and frame stepping back restart decoding from the nearest earlier keyframe, so a seek in a long-GOP file can take a moment.
- Screenshot saves the viewport as painted (current frame, zoom and window size). Proper export comes in Phase 7.
- Volume, speed and loop are not saved between runs.
- Audio-only files (no video stream) are not supported yet.
- Audio output needs a device that accepts 48 kHz 16-bit stereo.

### Video decoding (Phase 3)

`core/decoder.py` opens a file with PyAV and reports size (after rotation), frame rate, duration and codecs. It yields RGB frames with timestamps from the first video stream, seeks to the nearest earlier keyframe, skips isolated bad packets, and raises typed errors (not found, no permission, unsupported, corrupt). `core/decode_worker.py` runs it on a thread with a queue of at most 6 frames and stops within 2 s.

### Settings

| Tab | Setting | Effect |
|---|---|---|
| Output | Output mode | Colored ASCII keeps each cell's color; Monochrome uses one color |
| Output | Resolution | Smol 80x45, Normie 160x90, Big Ass 320x180, 4K 640x360 are the **largest** grid; the real grid keeps the image aspect for the viewport font. Custom allows up to 230,400 characters |
| Output | FPS | 15, 30, 60 or native: the most frames rendered per second. Never above the source rate, so 60 on a 30 FPS video renders 30. Audio is not affected. Applies while playing |
| Output | Character set | Standard, Extended, Blocks, Binary, or Custom (sorted by measured ink coverage; characters Pillow's built-in font cannot draw are rejected) |
| Adjustments | Brightness, contrast, gamma, saturation, sharpness | Applied to the sampled cell colors |
| Adjustments | Invert brightness / colors | Invert brightness flips glyph density; invert colors makes a negative |
| Color | Color depth | Truecolor, 256-color (xterm table) or 16-color palette |
| Color | Color sampling | Average, dominant or center pixel of each cell |
| Color | Dithering | None, ordered (Bayer) or Floyd-Steinberg. Applies to glyph density and to reduced palettes; Floyd-Steinberg is slow on large grids |
| Color | Monochrome color, Background | Used in Monochrome mode and for the viewport background |

Palette depth does not apply in Monochrome mode (it has a single color).

### Performance (Phase 5)

| Option (`View > Performance...`) | Effect |
|---|---|
| Max render threads | 0 = automatic (up to 4). Changes apply at once |
| Frame buffer | Decoded frames queued ahead (1 to 30, default 6). Applies from the next play or seek |
| Adaptive resolution | Off by default. Shrinks the character grid in steps when rendering cannot keep up, and grows it back when there is headroom |
| Hardware decoding | Off by default. Tried on the next play or seek; falls back to software if no device works. The statistics show what is really in use |

Backend is always CPU (NumPy). There is no GPU rendering; see [docs/PERFORMANCE.md](docs/PERFORMANCE.md) for why. Frame skipping is always on and cannot be turned off.

Measure your machine:

```bash
uv run python scripts/benchmark.py
```

This writes `docs/BENCHMARK.md` (glyph conversion time per preset, and frames per second with 1, 2, 4 and all threads).

## Test

```bash
uv run pytest
```

Tests use generated media only (a WAV tone, a GIF, synthetic frames) and a fake decoder and clock for the player. `uv run pytest -n auto` also works if you have pytest-xdist.

## Troubleshooting

- No sound: check the system output device is set and not muted; the status bar shows why audio could not start. On Fedora, PipeWire with `pipewire-pulseaudio` (default) is expected.
- Video stutters at large grids: lower the resolution in Settings, or turn on Adaptive resolution in Performance. The statistics show the process time per frame and the dropped frames.
- Hardware decoding shows "software" in the statistics: this PyAV build or machine has no usable device for that codec. Nothing is wrong; leave the option off.

## Settings and logs

| OS | Settings file | Log file |
|---|---|---|
| Linux | `~/.config/pixel2glyph/config.json` (or `$XDG_CONFIG_HOME`) | `~/.local/state/pixel2glyph/logs/pixel2glyph.log` (or `$XDG_STATE_HOME`) |
| Windows | `%APPDATA%\Pixel2Glyph\config.json` | `%LOCALAPPDATA%\Pixel2Glyph\logs\pixel2glyph.log` |
| macOS | `~/Library/Application Support/Pixel2Glyph/config.json` | `~/Library/Logs/Pixel2Glyph/pixel2glyph.log` |

If the settings file is corrupt, it is moved to `config.json.bak` and defaults are used.

## Project layout

```
src/pixel2glyph/
  main.py          entry point
  core/            rendering engine, video decoder, render pool, performance helpers (NumPy, Pillow, PyAV; no Qt)
  playback/        player, clock, audio, playlist
  gui/             Qt widgets (viewport, control bar, settings, performance) and theme
  utils/           config, logging, platform paths
tests/
scripts/           benchmark script
docs/              performance notes and benchmark report
```

## License

MIT. See [LICENSE](LICENSE).
