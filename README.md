# Pixel2Glyph

Desktop media player that renders video as colored ASCII.

**Status: Phase 0 (foundation).** Window, settings, logging. No media playback yet. See [ROADMAP.md](ROADMAP.md).

## Requirements

- Python 3.12+
- [uv](https://docs.astral.sh/uv/)

## Install and run

```bash
uv sync
uv run pixel2glyph
uv run pixel2glyph --debug    # also print debug logs to the terminal
```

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
  gui/             Qt widgets and theme
  utils/          config, logging, platform paths
tests/
```

## License

MIT. See [LICENSE](LICENSE).
