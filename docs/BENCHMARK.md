# Render benchmark

- Python 3.12.16, NumPy 2.5.5, Linux x86_64, 8 logical CPUs
- Source frame 1920x1080 (synthetic), default render settings, 40 frames per measurement
- Glyph conversion only: rasterizing and painting in the Qt viewport are not included
- Thread columns show frames per second with that many render threads (this is what the render pool does)

| Preset | Grid for 16:9 | Median ms/frame | Worst ms | fps, 1 thread | fps, 2 threads | fps, 4 threads | fps, 8 threads |
|---|---|---|---|---|---|---|---|
| smol | 80x22 | 4.3 | 5.0 | 222.5 | 359.5 | 503.2 | 550.5 |
| normie | 160x45 | 4.8 | 5.6 | 212.3 | 367.6 | 442.1 | 536.0 |
| big_ass | 320x90 | 5.5 | 9.9 | 181.4 | 307.3 | 361.4 | 486.8 |
| 4k | 640x180 | 7.5 | 8.2 | 132.2 | 246.6 | 332.1 | 390.4 |
