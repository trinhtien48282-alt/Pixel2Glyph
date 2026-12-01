# Pixel2Glyph

Desktop media player that renders video as colored ASCII.

**Status: Phase 1 (rendering engine).** Opens a still image and shows it as ASCII, colored or monochrome. No video or audio yet. See [ROADMAP.md](ROADMAP.md).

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
- `View > Monochrome`: switch between per-character color and a single green.
- Grid is fixed at 160 columns; rows follow the viewport font's cell shape. Settings come in Phase 2.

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
