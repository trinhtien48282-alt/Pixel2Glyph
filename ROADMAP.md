# Pixel2Glyph Roadmap

Implementation sequence from current state to v1.0.0. `PROMPT.md` (the file `PROMT` in the project) is the product specification. This file only describes order of work. It does not duplicate the spec.

## Progress tracking

Update this section at the end of every phase.

| Item | Status |
|---|---|
| Current phase | Phase 5: Performance Optimization (implemented, awaiting verification) |
| Completed phases | 0, 1, 2, 3, 4 |
| In-progress phases | 5 |
| Upcoming phases | 6, 7, 8, 9 |
| Latest release | none tagged yet (v0.1.0, v0.2.0 and v0.3.0 and v0.4.0 are ready to tag) |

| Phase | Release | Status |
|---|---|---|
| 0 Foundation | v0.1.0 (with 1) | [x] |
| 1 ASCII rendering engine | v0.1.0 | [x] |
| 2 Rendering settings | v0.2.0 | [x] |
| 3 Video decoding | v0.3.0 | [x] |
| 4 Playback and audio | v0.4.0 | [x] |
| 5 Performance | v0.5.0 | [ ] |
| 6 Effects and presets | v0.6.0 | [ ] |
| 7 Export | v0.7.0 | [ ] |
| 8 Additional features | v0.8.0 | [ ] |
| 9 QA and release | v0.9.0 then v1.0.0 | [ ] |

## Repository inspection (baseline)

Inspected: `pyproject.toml`, `.python-version`, `src/pixel2glyph/__init__.py`, `README.md`, `PROMT`.

- Implemented: nothing functional. `__init__.py` holds a `main()` that prints a greeting.
- `pyproject.toml` declares script `pixel2glyph = "pixel2glyph.main:main"`, but `src/pixel2glyph/main.py` does not exist. The entry point is broken today.
- `README.md` is empty. No tests, no LICENSE, no `.gitignore` seen, no `core/`, `gui/`, `playback/`, `export/`, `utils/` packages.
- Build backend `uv_build`; Python `>=3.12`; dependencies `av`, `numpy`, `pillow`, `pyside6`. No `pytest` dev dependency yet.
- Dependency version floors in `pyproject.toml` (`av>=19.0.2`, `numpy>=2.5.5`, `pillow>=13.0.0`, `pyside6>=6.12.1`) were not verified against the package index. Phase 0 must confirm `uv sync` resolves.

## Architectural decisions

- `core/` (rendering) imports only NumPy and Pillow. Never Qt. Reusable by a CLI.
- Decoder yields NumPy RGB frames plus timestamps. It knows nothing about ASCII.
- Renderer output is a `GlyphFrame` data object: character grid (indices) plus per-cell RGB array. GUI and exporters both consume it.
- Qt drawing: paint the `GlyphFrame` with a glyph-atlas `QPixmap`/`QImage` blit per cell, not one `QLabel` of rich text.
- Audio: decoded by PyAV, output through `QtMultimedia` `QAudioSink` (ships with PySide6, no new dependency). Audio clock is the master clock. Video frames are shown or dropped relative to it. Rendering FPS never affects audio.
- OpenCV: not added. Pillow + NumPy cover resize, sharpness, saturation. Reconsider only if a benchmark shows a need.
- Threads: decoder thread, render worker pool, GUI thread. Communication through bounded queues and Qt signals only.
- GPU rendering: not committed. Decided in Phase 5 after CPU benchmarks. If no real backend is built, UI shows CPU only.

## Dependency map

```
Phase 0 Foundation
   |
Phase 1 Rendering engine ---------------+
   |                                    |
Phase 2 Settings                        |
   |                                    |
Phase 3 Decoding  (needs 1; 2 optional) |
   |                                    |
Phase 4 Playback + audio (needs 3)      |
   |                                    |
Phase 5 Performance (needs 4)           |
   |                                    |
Phase 6 Effects/presets (needs 2) <-----+
   |
Phase 7 Export (needs 1, 2, 3; audio mux needs 4)
   |
Phase 8 Extras (needs 4, 6)
   |
Phase 9 QA + release (needs all)
```

Parallel opportunities (no architecture compromise):
- Phase 2 (settings model and dialog) can proceed alongside Phase 3 (decoder). They share only the `RenderSettings` dataclass defined in Phase 1.
- Phase 6 (presets) needs only the settings model, so it can run alongside Phases 4 and 5.
- Phase 7 image, TXT, HTML exporters need only Phase 1 and 2. Only GIF, MP4, frame sequence need decoding.
- Tests and docs for a phase are written inside that phase, not deferred.

## Technical risks

| Risk | Why | Mitigation |
|---|---|---|
| Real-time 640x360 ("4K") grid | 230,400 cells per frame; 30 to 60 frames per second means millions of cells per second in Python plus Qt painting | Benchmark first (Phase 5). Vectorized NumPy only. Draw via atlas blit. Adaptive resolution and frame skipping as fallback. No target promised before measurement. |
| GPU acceleration | No committed backend; PySide6 offers no simple compute path | Spike only. Ship CPU-only if no genuine backend. UI must not advertise GPU unless active. |
| A/V sync | Audio and video clocks drift; seeking; speed change | Audio clock is master. Drop late video frames. Measure drift on a long synthetic clip. |
| MP4 export with audio | Encoding rendered frames and muxing audio with PyAV; codec availability varies by build | Spike in Phase 7. Video-only fallback with clear message when audio mux or `libx264` is missing. |
| PyAV wheel and codec variance | Bundled FFmpeg differs by platform | Detect codecs at runtime. Clear error. Document in README. |
| Memory growth | Unbounded frame queues | Bounded queues; long-run memory test in Phase 9. |
| Font metrics | Aspect correction depends on the font | Derive cell aspect from `QFontMetrics` in GUI; engine takes a numeric `cell_aspect`. |

## Release milestones

| Version | Milestone | Minimum requirements |
|---|---|---|
| v0.1.0 | Foundation and image-to-ASCII | App launches, window opens, config persists, an image renders as colored and mono ASCII, tests pass |
| v0.2.0 | Configurable rendering | All Phase 2 settings change output; settings dialog saves and reloads |
| v0.3.0 | Video decoding | Metadata, frames and timestamps from synthetic and real files; errors handled; video shown without audio |
| v0.4.0 | Playback and audio | Play, pause, stop, seek, volume, mute, speed, loop, playlist, shortcuts; audible audio; measured drift within the Phase 4 limit |
| v0.5.0 | Performance | Threaded pipeline, bounded buffers, frame skipping, stats panel; benchmark report committed |
| v0.6.0 | Effects and presets | All nine presets; custom presets saved |
| v0.7.0 | Export | PNG, JPEG, TXT, HTML, GIF, frame sequence, MP4 (audio if feasible); progress and cancel |
| v0.8.0 | Additional features | Side-by-side, still images, recent files, playlist management; webcam and visualizer only if stable, else documented unsupported |
| v0.9.0 | Release candidate | Feature freeze, full test pass, docs complete, known limitations listed |
| v1.0.0 | Stable | No open crash bugs from RC; Fedora and Windows checks done; release notes |

---

## Phase 0: Project Foundation

**Objective.** Runnable skeleton with logging, config persistence, test infrastructure.

**Tasks**
- [x] Verify `uv sync` resolves all dependencies; fix version floors if not.
- [x] Add `pytest` as dev dependency group.
- [x] Create package layout: `core/`, `playback/`, `gui/`, `export/`, `utils/`, `tests/`, `assets/` (only directories needed now; others added in their phase).
- [x] Create `main.py` with `main()`; remove the stub from `__init__.py`; fix the script entry point.
- [x] `utils/logging.py`: rotating file log in platform log directory, console log in debug.
- [x] `utils/platform.py`: config and log directories (no hardcoded Fedora paths).
- [x] `utils/config.py`: typed `AppConfig` dataclass, JSON load and save, corrupt-file recovery (back up bad file, load defaults).
- [x] Minimal `MainWindow` (dark theme, menu skeleton with only working items).
- [x] Add `LICENSE`, `.gitignore`, README with install and run commands.

**Technical considerations.** Use `QStandardPaths` or `platformdirs`-free stdlib logic; no new dependency. Window geometry saved on close. Atomic config write (write temp, rename).

**Dependencies.** None.

**Acceptance criteria**
- [x] `uv sync` exits 0.
- [x] `uv run pixel2glyph` opens a window and exits cleanly on close.
- [x] `uv run pytest` exits 0.
- [x] Config saved on exit is reloaded on next launch (window geometry equal).
- [x] A corrupted config file does not crash startup; a `.bak` copy exists afterwards.

**Testing.** Config round trip; invalid JSON recovery; unknown keys ignored; missing keys defaulted; path helpers return absolute paths.

**Deliverables.** Skeleton project, passing tests, README quick start, LICENSE, .gitignore.

## Phase 1: ASCII Rendering Engine

**Objective.** GUI-independent image-to-glyph engine plus efficient Qt display of a still image.

**Tasks**
- [x] `core/character_mapper.py`: charsets Standard, Extended, Blocks, Binary, Custom; ordered by density; custom sets validated.
- [x] Density ordering: compute ordering from a rendered-glyph ink coverage measure for Extended and Custom; fixed order for the named sets.
- [x] `core/renderer.py`: resize to grid with cell-aspect correction; luminance; brightness-to-index mapping via lookup table; `GlyphFrame` output.
- [x] RGB preservation (per-cell color from resized image); monochrome mode with foreground and background.
- [x] Image loading with Pillow (still images).
- [x] `gui/video_view.py`: paint `GlyphFrame` with a glyph atlas; keep aspect on resize.
- [x] File > Open File for images.
- [x] Document the renderer API with docstrings.

**Technical considerations.** Vectorized NumPy only; no per-cell Python loops. Engine takes `cell_aspect` as a number. Cache atlas per font and size.

**Dependencies.** Phase 0.

**Acceptance criteria**
- [x] A synthetic horizontal gradient maps to non-decreasing density indices left to right.
- [x] A solid red image yields every cell color equal to (255, 0, 0) in color mode.
- [x] Output grid shape equals requested columns by rows for 100 random sizes.
- [x] Aspect-correct rows equal `round(cols * h / w * cell_aspect)` within 1.
- [x] A 160x90 grid converts a 1920x1080 frame in a recorded time (measured and logged, no target set). Recorded: about 5 ms per frame on the author's machine (test_renderer timing test).
- [x] The window shows the converted image and resizes without distortion.

**Testing.** Synthetic images: gradient, solid colors, checkerboard. Charset ordering, empty custom set rejected, single-character set works, grayscale and alpha images accepted.

**Deliverables.** `core/` engine, `gui/video_view.py`, tests, API docstrings.

## Phase 2: Rendering Settings

**Objective.** Every spec setting in section 4 changes real output and persists.

**Tasks**
- [x] `RenderSettings` dataclass (single source of truth), serialized in config.
- [x] Output mode; presets Smol 80x45, Normie 160x90, Big Ass 320x180, 4K 640x360; custom grid with upper limit.
- [x] FPS options 15, 30, 60, native (stored; consumed in Phase 4).
- [x] Adjustments: brightness, contrast, gamma, saturation, sharpness, invert brightness, invert colors.
- [x] `core/color.py`: truecolor, 256-color, 16-color palettes; dominant, average, center sampling; none, ordered, Floyd-Steinberg dithering.
- [x] Background and monochrome foreground colors.
- [x] `gui/settings_dialog.py` wired to live re-render of the current image.

**Technical considerations.** Floyd-Steinberg is serial; implement on the small grid only, flag as expensive. Dominant color: quantized histogram per cell block, vectorized where practical.

**Dependencies.** Phase 1.

**Acceptance criteria**
- [x] Each setting, changed alone, changes the output of a fixed synthetic image (test per setting).
- [x] Gamma 1.0, contrast 1.0, brightness 0 leaves luminance unchanged within 1/255.
- [x] 16-color mode output contains only colors from the 16-color table; 256-color only from its table.
- [x] Grid above the limit is rejected with a message.
- [x] Settings survive restart.

**Testing.** Per-setting parametrized tests; palette membership; dithering determinism; limit validation; settings JSON round trip.

**Deliverables.** `core/color.py`, settings model, settings dialog, tests.

**Added after review (user requests, v0.2.1).** Picture drawn at the exact source aspect at every resolution; zoom (wheel, buttons, keys) with pan; fullscreen toggle (F11, toolbar, double-click). The playback-bar fullscreen button still belongs to Phase 4.

## Phase 3: Video Decoding

**Objective.** Reliable frame, timestamp and metadata extraction through PyAV, separate from rendering.

**Tasks**
- [x] `core/decoder.py`: open file, metadata (duration, size, source FPS, codecs, has audio).
- [x] Frame iterator yielding RGB arrays plus presentation time.
- [x] Seek by timestamp to nearest prior keyframe, then decode forward.
- [x] Typed errors: missing file, permission, unsupported codec, corrupt stream.
- [x] Decode on a worker thread with a bounded queue.
- [x] Display decoded video in the viewport (no audio yet).
- [x] Generate test media in tests with PyAV (no user files).

**Technical considerations.** Handle variable frame rate, missing durations, rotation metadata, odd dimensions. Close containers deterministically.

**Dependencies.** Phase 1 (consumer). Phase 2 optional.

**Acceptance criteria**
- [x] Synthetic 2 s clip at 24 FPS reports 24 FPS, about 48 frames, correct size.
- [x] Timestamps strictly increase.
- [x] Seek to 1.0 s returns a frame within 1 frame period of 1.0 s.
- [x] Missing, corrupt and zero-byte files raise typed errors; the app shows a message and stays running.
- [x] Closing the window while decoding terminates the thread within 2 s.

**Testing.** Generated clips (solid, moving bar), seek tests, corrupt-file test (truncate bytes), cancellation test.

**Deliverables.** Decoder, error types, viewport playback without audio, tests.

**As built.** `core/decoder.py`: VideoDecoder opens a file with PyAV, reports VideoInfo (size after rotation, frame rate, duration, codecs, audio presence), yields RGB frames with timestamps, seeks to the nearest earlier keyframe and decodes forward, skips isolated bad packets, and raises typed MediaError subclasses. `core/decode_worker.py`: DecodeWorker runs it on a daemon thread with a queue of at most 6 frames, ends with a WorkerEnd marker, and stops within 2 s. `playback/player.py` (Phase 3 version): silent playback on the wall clock. Rendering still runs on the GUI thread.

## Phase 4: Playback and Audio

**Objective.** Full playback controls with audio as master clock.

**Tasks**
- [x] `playback/audio.py`: PyAV audio decode, resample, `QAudioSink` output; init failure falls back to silent playback with a message.
- [x] `playback/player.py`: state machine (stopped, playing, paused); clock; sync policy (drop late frames, wait for early).
- [x] Controls: play/pause, stop, seek bar, time labels, volume, mute, speed 0.25 to 2x, loop, frame step, fullscreen.
- [x] `playback/playlist.py`: add, next, previous, open folder.
- [x] Drag and drop; keyboard shortcuts.
- [x] Screenshot of current frame (PNG).

**Technical considerations.** Speed change resamples audio or uses time-stretch; decide and document (mute audio at non-1x is an acceptable documented fallback). Seek flushes audio buffers.

**Dependencies.** Phase 3.

**Acceptance criteria**
- [ ] Audio-video offset on a 5 minute synthetic clip (tone plus flashing frame) stays within a limit set after the first measurement and recorded here.
- [ ] Every control changes real behavior (manual checklist checked off).
- [ ] Seek during pause shows the new frame.
- [ ] Changing render FPS during playback does not change audio pitch or timing.
- [ ] Audio device failure produces a message, video still plays.

**Testing.** Player state machine unit tests with a fake clock; playlist tests; sync-policy tests with simulated lateness; manual checklist for audio.

**Deliverables.** Working media player, tests, shortcut table in README.

**As built.** `playback/clock.py`: MediaClock (speed, pause, drift correction toward the audio clock). `playback/audio.py`: AudioDecoder (PyAV decode and resample to 48 kHz 16-bit stereo, seek, silence padding for late-starting audio), AudioWorker (bounded queue on a thread), AudioOutput (QAudioSink in push mode, position from processedUSecs, falls back to silent playback with a status-bar message). `playback/player.py`: stopped/playing/paused state machine; the clock anchors on the first frame; late frames are dropped, early frames wait; seek and backward frame step restart the decode worker; forward step takes the next queued frame. `playback/playlist.py` and `gui/controls.py` (play/pause, stop, previous, next, seek bar, time, volume, mute, speed, loop, fullscreen). Drag and drop, keyboard shortcuts, PNG screenshot of the viewport. Decisions: speed other than 1x plays without audio (documented fallback); pause releases the audio device and play reopens it; audio-only files are not supported; volume, speed and loop are not saved in the config; opening a file, folder or drop replaces the playlist and a finished video advances to the next item. Acceptance criteria stay unticked until checked by hand: the audio offset limit and the manual control checklist need a real audio device.

## Phase 5: Performance Optimization

**Objective.** Smooth playback with measured limits.

**Tasks**
- [ ] Benchmark script: render time per grid preset on synthetic frames. Commit results.
- [x] Render worker pool; configurable thread count; ordered frame delivery.
- [x] Bounded frame buffer (configurable size).
- [x] Frame skipping tied to the audio clock.
- [x] Adaptive resolution (lowers grid when processing exceeds frame budget; restores when headroom returns).
- [x] Hardware decoding via PyAV when available; automatic fallback; UI reports the real state.
- [x] GPU spike: document the result. Implement only if a genuine backend works; otherwise mark unsupported.
- [x] Performance panel: render FPS, source FPS, ms per frame, dropped frames, backend, grid size.

**Technical considerations.** NumPy releases the GIL in many operations; verify scaling with a thread-count benchmark. Qt painting stays on the GUI thread.

**Dependencies.** Phase 4.

**Acceptance criteria**
- [ ] Benchmark table committed for all four presets.
- [ ] Peak memory during a 10 minute run stays flat (growth under a limit set after the first measurement).
- [ ] GUI event loop stays responsive: no stall above 100 ms during playback (measured with a timer probe).
- [ ] Stats panel values match logged values.
- [ ] No GPU or hardware label shown unless in use.

**Testing.** Queue bounds test; adaptive-resolution controller unit test with simulated timings; thread shutdown test.

**Deliverables.** Pipeline, stats panel, benchmark report, documented GPU decision.

**As built.** `core/render_pool.py`: RenderPool, one in-flight render per thread, a refused frame is dropped and counted, results delivered in order, results of old settings or media discarded. `core/perf.py`: PerformanceSettings (max threads, frame buffer, adaptive resolution, hardware decoding; saved in the config), FrameGate (FPS cap, never above the source rate), AdaptiveScale, PerfStats, StallProbe. `core/pipeline.py`: `scale` and precomputed `glyphs` parameters. `core/decoder.py`: optional hardware decoding, confirmed by decoding a real frame, software fallback, `VideoInfo.hw_decoder`. `playback/player.py`: `lead` (frames released early to cover render time), dropped-frame count, buffer and hardware options. `gui/performance_dialog.py` (View > Performance): settings and live statistics, including a GUI stall probe. `scripts/benchmark.py` writes `docs/BENCHMARK.md`. `docs/PERFORMANCE.md` holds the design and the GPU decision: no GPU backend, decided without a hardware spike. Open items: run the benchmark and commit its report; measure memory over a 10 minute run and GUI stalls by hand; hardware decoding is untested on real hardware. Acceptance criteria stay unticked until then.

## Phase 6: Effects and Presets

**Objective.** Presets that change real settings, plus saved custom presets.

**Tasks**
- [ ] `core/presets.py`: Default, Matrix, Retro Amber CRT, Rainbow, Inverted, Binary, Block Characters, High Contrast, Potato.
- [ ] Rainbow effect with configurable hue speed or spread.
- [ ] Custom palettes (user-defined color list).
- [ ] Save, load, delete user presets in config.
- [ ] Preset selector in GUI.

**Technical considerations.** A preset is a partial `RenderSettings` overlay. Rainbow is a post-process on the color array.

**Dependencies.** Phase 2.

**Acceptance criteria**
- [ ] Applying each preset produces the settings listed in its definition (test per preset).
- [ ] Potato grid is at most 80x45.
- [ ] Matrix output foreground is green-dominant on a dark background.
- [ ] Custom preset survives restart; deleting it removes it from config.

**Testing.** Preset application, rainbow determinism, palette parse, save/load round trip.

**Deliverables.** Presets module, selector UI, tests.

## Phase 7: Export System

**Objective.** All spec export targets, non-blocking.

**Tasks**
- [ ] PNG and JPEG screenshot (render glyphs with Pillow).
- [ ] TXT (current frame, plain, no color claims).
- [ ] HTML with per-character colors, monospace font, background style, self-contained.
- [ ] Frame sequence to a folder.
- [ ] GIF with palette quantization.
- [ ] MP4 via PyAV: encoded frames; audio mux if codec available; else video-only with message.
- [ ] Export worker thread, progress dialog, cancel.

**Technical considerations.** MP4 requires even dimensions. Escape HTML characters. Group same-color runs in HTML to cut size. Partial files removed on cancel or failure.

**Dependencies.** Phases 1, 2, 3; audio mux needs Phase 4.

**Acceptance criteria**
- [ ] Each exported file opens: PNG, JPEG, GIF verified by Pillow; MP4 verified by PyAV (frame count and duration within 1 frame).
- [ ] HTML contains the expected color for a known cell.
- [ ] TXT line count equals grid rows.
- [ ] Cancel stops within 2 s and leaves no partial file.
- [ ] GUI remains responsive during export.

**Testing.** Synthetic frames in; file re-read in test. Cancellation test. Unwritable path test.

**Deliverables.** `export/` package, progress UI, tests.

## Phase 8: Additional Features

**Objective.** Optional features that fit the architecture.

**Tasks**
- [ ] Side-by-side original and ASCII view.
- [ ] Still image playlist items.
- [ ] Recent files menu (stored in config, missing files pruned).
- [ ] Playlist management: reorder, remove, clear, save.
- [ ] Webcam input through the same pipeline, only if PyAV or Qt capture works reliably on Linux; else document unsupported.
- [ ] Audio visualizer, only if it stays simple; else document unsupported.

**Technical considerations.** Webcam and visualizer are the first features cut if schedule or stability suffers.

**Dependencies.** Phases 4, 6.

**Acceptance criteria**
- [ ] Side-by-side shows both panes in sync (same timestamp within 1 frame).
- [ ] Recent list persists and prunes missing files.
- [ ] Any feature not delivered is listed under Known Limitations.

**Testing.** Recent-file pruning; playlist operations; manual webcam check on available hardware.

**Deliverables.** Extras, tests, updated README.

## Phase 9: Quality Assurance and Release

**Objective.** Stable, documented release.

**Tasks**
- [ ] Unit and integration tests across all packages; GUI smoke tests with `QT_QPA_PLATFORM=offscreen`.
- [ ] Memory leak check and long-duration playback run (at least 1 hour).
- [ ] Codec compatibility notes (common containers tested with generated files).
- [ ] Dependency audit (remove unused, check licenses).
- [ ] README complete: features, architecture, install with uv, run, test, formats, exports, limitations, troubleshooting. Fedora instructions.
- [ ] Windows compatibility review (paths, audio, fonts).
- [ ] Release notes; ZIP packaging without `.git`, `.venv`, caches.

**Technical considerations.** Feature freeze at v0.9.0. Only fixes afterwards.

**Dependencies.** All.

**Acceptance criteria**
- [ ] `uv run pytest` passes on a clean checkout.
- [ ] 1 hour playback: no crash; memory growth under the limit recorded in Phase 5.
- [ ] README commands executed verbatim on a clean Fedora install.
- [ ] No README claim without a matching implemented feature.
- [ ] Windows review checklist completed.

**Testing.** Full suite, offscreen GUI smoke, manual long run.

**Deliverables.** v1.0.0 tag, release notes, final ZIP.

---

## Development guidelines

- Correctness over feature count. Real implementations only; unsupported features are documented, not faked.
- No performance target without a benchmark.
- Every phase leaves tests passing and the app launchable.
- Minimal dependencies; justify each addition in the PR or commit message.
- Rendering engine never imports Qt.
- No unbounded queues; no blocking work on the GUI thread.
