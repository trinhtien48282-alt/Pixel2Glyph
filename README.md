# Pixel2Glyph

Desktop media player that renders video as colored ASCII.

**Status: Phase 2 (rendering settings).** Opens a still image and shows it as ASCII with configurable rendering. No video or audio yet. See [ROADMAP.md](ROADMAP.md).

## Requirements

- Python 3.12+
- [uv](https://docs.astral.sh/uv/)

## Install and run

```bash
uv sync
uv run pixel2glyph
uv run pixel2glyph --debug    # also print debug logs to the terminal
```

## Use

- `File > Open File...` (Ctrl+O): open a PNG, JPEG, BMP, GIF (first frame), WebP or TIFF image.
- `View > Settings...` (Ctrl+,): change rendering; the image updates live and settings are saved on exit.

### Settings

| Tab | Setting | Effect |
|---|---|---|
| Output | Output mode | Colored ASCII keeps each cell's color; Monochrome uses one color |
| Output | Resolution | Smol 80x45, Normie 160x90, Big Ass 320x180, 4K 640x360 are the **largest** grid; the real grid keeps the image aspect for the viewport font. Custom allows up to 230,400 characters |
| Output | FPS | 15, 30, 60 or native. Stored now, used by playback in a later phase |
| Output | Character set | Standard, Extended, Blocks, Binary, or Custom (sorted by measured ink coverage; characters Pillow's built-in font cannot draw are rejected) |
| Adjustments | Brightness, contrast, gamma, saturation, sharpness | Applied to the sampled cell colors |
| Adjustments | Invert brightness / colors | Invert brightness flips glyph density; invert colors makes a negative |
| Color | Color depth | Truecolor, 256-color (xterm table) or 16-color palette |
| Color | Color sampling | Average, dominant or center pixel of each cell |
| Color | Dithering | None, ordered (Bayer) or Floyd-Steinberg. Applies to glyph density and to reduced palettes; Floyd-Steinberg is slow on large grids |
| Color | Monochrome color, Background | Used in Monochrome mode and for the viewport background |

Palette depth does not apply in Monochrome mode (it has a single color).

## Test

```bash
uv run pytest
```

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
  core/            rendering engine (NumPy + Pillow only, no Qt)
  gui/             Qt widgets and theme
  utils/           config, logging, platform paths
tests/
```

## License

MIT. See [LICENSE](LICENSE).
