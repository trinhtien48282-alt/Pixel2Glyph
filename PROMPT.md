# Project: Pixel2Glyph
## Complete Software Development Specification

You are acting as a senior Python software engineer, desktop application architect, multimedia developer, and UI/UX designer.

Your task is to design and implement a complete, functional, polished desktop media player called **Pixel2Glyph**.

This is not a mockup, prototype, or collection of disconnected code snippets. Build a real application with a modular architecture, functional controls, proper error handling, and a working multimedia pipeline.

---

# 1. Project Overview

Pixel2Glyph is a desktop media player that converts video frames into ASCII characters and symbols while preserving their visual colors.

Instead of displaying conventional video pixels, the application renders individual characters whose brightness, density, and color represent the original image.

The result should be animated, synchronized with the source video's audio, and playable in a dedicated graphical desktop interface.

The application should feel like a modern multimedia player with a distinctive terminal-inspired visual identity.

## Primary objectives

- Play local video and audio files.
- Convert video frames into ASCII representations in real time.
- Support colored and monochrome rendering.
- Offer configurable rendering resolution and FPS.
- Preserve original RGB colors in colored mode.
- Synchronize audio and video playback.
- Provide a modern, intuitive desktop interface.
- Export rendered content in multiple formats.

---

# 2. Technology Stack

Use the following technologies unless a compelling technical limitation requires an alternative.

- Python 3.12+
- PySide6 for the graphical interface.
- PyAV or FFmpeg for multimedia decoding.
- NumPy for image processing.
- OpenCV where useful for image manipulation.
- Pillow for image loading and export.
- uv for dependency and project management.
- pytest for automated testing.

Do not introduce unnecessary dependencies.

Prefer maintained libraries with permissive licenses.

The application must target Linux first, particularly Fedora KDE, but should maintain cross-platform compatibility with Windows where practical.

Do not assume access to the user's local environment.

---

# 3. Main Interface

Design a polished dark-themed interface.

The interface should contain:

## Main video viewport

- Large central rendering area.
- Display converted ASCII frames.
- Maintain proper aspect ratio.
- Support resizing.
- Render smoothly without unnecessary flickering.
- Support fullscreen mode.
- Provide a loading indicator while media is being opened.

## Playback controls

- Play/Pause.
- Stop.
- Seek bar.
- Current playback timestamp.
- Total duration.
- Volume slider.
- Mute button.
- Playback speed selection.
- Previous and next playlist items.
- Fullscreen toggle.

## Menu structure

Suggested menu organization:

File:
- Open File
- Open Folder
- Open Recent
- Export
- Exit

Playback:
- Play/Pause
- Stop
- Playback Speed
- Loop
- Frame Step

View:
- Fullscreen
- Show Original Video
- Side-by-Side Comparison
- Settings

Help:
- About Pixel2Glyph
- Version Information

---

# 4. Rendering Settings

Create a dedicated settings interface.

All settings must actually affect rendering.

## 4.1 Output Mode

Provide two options:

1. Colored ASCII
2. Monochrome

Colored ASCII:
- Preserve RGB color information.
- Each character may have its own foreground color.
- Avoid unnecessarily expensive color calculations.
- Support truecolor output.

Monochrome:
- Render characters in a single configurable foreground color.
- Support configurable background color.
- Provide brightness-based character mapping.

## 4.2 Resolution

Provide four presets:

| Preset | Character Grid |
|---|---|
| Smol | 80 × 45 |
| Normie | 160 × 90 |
| Big Ass | 320 × 180 |
| 4K | 640 × 360 |

These are character-grid dimensions, not conventional video resolutions.

The renderer must maintain the correct visual aspect ratio, accounting for the dimensions of the selected font.

Provide an optional custom resolution mode.

Prevent rendering configurations from exceeding reasonable resource limits.

## 4.3 FPS

Provide:

- 15 FPS
- 30 FPS
- 60 FPS
- Native FPS

Native FPS should follow the source video's frame rate.

The rendering scheduler should avoid unnecessary work when the requested FPS exceeds the source frame rate.

Audio playback must remain independent of rendering FPS.

## 4.4 Character Settings

Provide configurable character sets:

Standard:
@%#*+=-:.

Blocks:
█▓▒░

Binary:
10

Extended:
Use a predefined density-ordered character set.

Custom:
Allow users to enter their own character sequence.

Map image brightness to character density.

Ensure that characters are ordered according to their approximate visual density rather than relying on arbitrary ordering.

## 4.5 Image Adjustments

Include:

- Brightness.
- Contrast.
- Gamma.
- Saturation.
- Sharpness.
- Invert brightness.
- Color inversion.
- Background color.
- Foreground color for monochrome mode.

Use sensible defaults.

## 4.6 Color Settings

Include:

- Truecolor RGB.
- 256-color palette.
- 16-color palette.
- Dominant color sampling.
- Average color sampling.
- Center pixel sampling.
- Optional dithering.

Dithering options:
- None.
- Ordered dithering.
- Floyd-Steinberg.

Make expensive processing optional.

---

# 5. Performance Settings

Provide a dedicated performance section.

Include:

- CPU rendering.
- GPU rendering, only if a genuinely supported backend is implemented.
- Multithreaded frame processing.
- Frame skipping.
- Adaptive resolution.
- Configurable frame buffer.
- Hardware video decoding when available.
- Maximum processing threads.
- Performance statistics.

Display:
- Current rendering FPS.
- Source FPS.
- Processing time per frame.
- Dropped frames.
- CPU/GPU backend.
- Current character-grid resolution.

Do not advertise hardware acceleration if the application is actually using software processing.

Implement graceful fallback when a feature or hardware backend is unavailable.

Avoid blocking the GUI thread during decoding or rendering.

Use worker threads or an appropriate asynchronous architecture.

Ensure safe communication between the media decoder, renderer, and GUI.

---

# 6. Playback Features

Implement:

- Play/Pause.
- Stop.
- Seeking.
- Volume.
- Mute.
- Playback speed: 0.25x, 0.5x, 1x, 1.5x, 2x.
- Loop current media.
- Playlist.
- Drag-and-drop media files.
- Frame-by-frame stepping.
- Screenshot current frame.
- Fullscreen.
- Keyboard shortcuts.

Audio and video must remain synchronized.

The player should support common media formats through FFmpeg/PyAV, subject to installed codec availability.

Do not implement playback controls that only look functional.

---

# 7. Visual Effects and Presets

Provide optional rendering presets:

- Default ASCII.
- Matrix Mode.
- Retro Amber CRT.
- Rainbow.
- Inverted.
- Binary.
- Block Characters.
- High Contrast.
- Potato Mode.

Potato Mode should use a very low character resolution.

Matrix Mode should use green characters on a dark background.

Retro Amber CRT should use an amber monochrome palette.

Rainbow should apply a configurable color effect.

Presets must modify actual rendering settings.

Users should be able to save custom presets.

---

# 8. Export System

Implement an export menu.

Supported export targets:

1. PNG screenshot.
2. JPEG screenshot.
3. Animated GIF.
4. MP4 video.
5. Plain TXT.
6. HTML with colored ASCII.
7. Frame sequence.

For HTML:
- Preserve individual character colors.
- Use a monospace font.
- Include appropriate background styling.
- Produce a self-contained HTML file where practical.

For TXT:
- Export the current ASCII frame.
- Do not pretend plain text supports RGB colors.

For MP4:
- Encode the rendered ASCII output as an actual video.
- Preserve audio where technically possible.
- Provide export progress and cancellation.

For GIF:
- Generate an actual animated GIF.
- Account for GIF palette limitations.

Exports should not freeze the GUI.

---

# 9. Additional Features

Implement these if they fit cleanly into the architecture:

## Side-by-side comparison
Display original video and ASCII output simultaneously.

## Webcam input
Allow webcam frames to be processed through the same rendering pipeline.

## Audio visualizer
Provide an optional audio-reactive visualization.

## Custom palettes
Allow users to define color palettes.

## Image input
Support still images, not just videos.

## Screenshot
Capture the currently rendered ASCII frame.

## Recent files
Remember recently opened media.

---

# 10. Architecture

Use a modular architecture.

Suggested structure:

Pixel2Glyph/
├── src/
│   └── pixel2glyph/
│       ├── __init__.py
│       ├── main.py
│       ├── core/
│       │   ├── __init__.py
│       │   ├── decoder.py
│       │   ├── renderer.py
│       │   ├── color.py
│       │   ├── character_mapper.py
│       │   ├── pipeline.py
│       │   └── presets.py
│       ├── playback/
│       │   ├── __init__.py
│       │   ├── player.py
│       │   ├── audio.py
│       │   └── playlist.py
│       ├── gui/
│       │   ├── __init__.py
│       │   ├── main_window.py
│       │   ├── video_view.py
│       │   ├── controls.py
│       │   ├── settings_dialog.py
│       │   ├── dialogs.py
│       │   └── theme.py
│       ├── export/
│       │   ├── __init__.py
│       │   ├── image.py
│       │   ├── video.py
│       │   ├── gif.py
│       │   ├── html.py
│       │   └── text.py
│       └── utils/
│           ├── __init__.py
│           ├── config.py
│           ├── logging.py
│           └── platform.py
├── tests/
├── assets/
├── pyproject.toml
├── README.md
├── LICENSE
└── .gitignore

You may modify this structure if there is a clear architectural reason.

Keep the rendering engine independent of the GUI.

The same rendering engine should eventually be reusable by a CLI application or Python API.

Avoid circular imports and oversized modules.

---

# 11. Configuration

Store application settings persistently.

Use a suitable configuration format such as JSON.

Settings should survive application restarts.

Include:
- Output mode.
- Resolution.
- FPS.
- Character set.
- Color settings.
- Image adjustments.
- Performance settings.
- Last-used media directory.
- Window geometry.
- Custom presets.

Use platform-appropriate configuration directories.

Do not hardcode Fedora-specific filesystem paths.

Include sensible defaults and configuration recovery if the settings file becomes invalid.

---

# 12. Error Handling

Handle:

- Missing FFmpeg components.
- Unsupported codecs.
- Corrupted media.
- Missing files.
- Permission errors.
- Invalid configuration.
- Decoder failures.
- Export failures.
- Unsupported rendering configurations.
- Audio initialization failures.

Display understandable error messages.

Write useful diagnostic information to a log file.

Never silently swallow important exceptions.

Do not crash the entire application because one media file fails to open.

---

# 13. Testing

Create meaningful pytest tests.

At minimum, test:

- Brightness-to-character mapping.
- Character density ordering.
- RGB preservation.
- Monochrome rendering.
- Resolution conversion.
- Aspect ratio correction.
- Gamma and contrast adjustments.
- Color sampling.
- Configuration loading and saving.
- Invalid configuration recovery.
- Export functionality.
- Preset loading.
- Error handling.

Use synthetic images and generated test media when possible.

Tests should not require access to the user's personal video files.

Avoid unnecessary external network dependencies during tests.

---

# 14. Documentation

Write a proper README.md.

Include:

- Project description.
- Screenshots placeholders.
- Features.
- Architecture overview.
- Requirements.
- Installation instructions using uv.
- Running instructions.
- Development setup.
- Testing instructions.
- Supported formats.
- Export capabilities.
- Known limitations.
- Troubleshooting.

Provide exact commands.

Do not claim compatibility or functionality that has not been implemented.

---

# 15. Code Quality Requirements

This is extremely important.

- Use type hints.
- Use clear naming.
- Follow PEP 8 where practical.
- Add docstrings to public APIs.
- Avoid unnecessary abstraction.
- Avoid giant functions.
- Avoid global mutable state.
- Avoid blocking the main GUI thread.
- Avoid unnecessary dependencies.
- Use pathlib for filesystem operations.
- Use logging rather than excessive print statements.
- Handle resource cleanup correctly.
- Ensure worker threads terminate safely.
- Avoid memory leaks during video playback.
- Avoid retaining unlimited decoded frames in memory.

Do not produce fake implementations.

Do not create buttons that do nothing.

Do not use placeholder functions for advertised core features.

If a feature cannot be implemented reliably, clearly document it as unsupported instead of pretending it works.

---

# 16. Deliverable: ZIP ARCHIVE

This requirement is mandatory.

I am using Claude Desktop and you cannot inspect my local Fedora environment.

You must work from the available GitHub repository context and your own implementation.

**I want the completed project delivered as a ZIP archive.**

Create:

Pixel2Glyph.zip

The ZIP must contain the complete project root, including:

- Source code.
- Tests.
- Assets.
- pyproject.toml.
- README.md.
- LICENSE.
- .gitignore.
- Any required configuration or supporting files.

The archive should be structured so I can:

1. Download the ZIP.
2. Extract it.
3. Copy or overwrite its contents into my existing project root.
4. Run the installation commands.
5. Launch the application.

Do not put the project inside multiple unnecessary nested directories.

The ZIP should have a clean root structure.

Do not include:
- .git/
- __pycache__/
- .pytest_cache/
- .venv/
- node_modules/
- Large temporary build artifacts.
- Personal machine-specific files.
- Absolute paths from your environment.

If the GitHub repository already contains useful files, inspect and preserve relevant existing work rather than blindly deleting it.

Do not assume access to my local files or installed dependencies.

If you cannot directly create a downloadable ZIP in your execution environment, provide the complete source in a form that can be assembled into one, and explicitly explain the limitation. Do not claim an archive exists if it does not.

---

# 17. Development Workflow

Follow this sequence:

1. Inspect the available GitHub repository context.
2. Identify existing files and architecture.
3. Plan the implementation.
4. Implement the application.
5. Implement the rendering engine.
6. Implement playback and audio.
7. Implement the GUI.
8. Implement settings and persistence.
9. Implement exports.
10. Implement tests.
11. Write documentation.
12. Review imports, dependencies, and project structure.
13. Run any tests available in your execution environment.
14. Fix discovered issues.
15. Generate the final ZIP archive.

Do not stop after creating a plan.

Do not merely describe what you would implement.

Actually create the files.

Do not claim tests passed unless you executed them.

In your final response, provide:

- A brief implementation summary.
- Implemented features.
- Known limitations.
- Tests actually executed and their results.
- Installation and launch commands.
- The downloadable ZIP archive.

---

# FINAL INSTRUCTION

Prioritize a working, stable, maintainable application over an enormous collection of half-functional features.

The rendering engine and basic video playback are the most important components.

Build the application as a cohesive product, not a disconnected feature checklist.

Make thoughtful engineering decisions independently where details are unspecified.

The finished result should feel like a legitimate desktop media player that happens to render videos as ASCII art.

**Now inspect the repository, implement Pixel2Glyph, and deliver the complete project as a ZIP archive.**
