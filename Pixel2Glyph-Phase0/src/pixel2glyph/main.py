"""Application entry point."""

from __future__ import annotations

import logging
import sys

from PySide6.QtWidgets import QApplication

from pixel2glyph.gui.main_window import MainWindow
from pixel2glyph.gui.theme import apply_dark_theme
from pixel2glyph.utils.config import default_config_path, load_config, save_config
from pixel2glyph.utils.logging import install_exception_hook, setup_logging
from pixel2glyph.utils.platform import log_dir

log = logging.getLogger("pixel2glyph")


def main() -> int:
    """Run the application and return its exit code."""
    debug = "--debug" in sys.argv[1:]
    log_path = setup_logging(log_dir(), debug=debug)
    install_exception_hook()
    log.info("Starting Pixel2Glyph, log file: %s", log_path)

    config_path = default_config_path()
    config = load_config(config_path)

    app = QApplication(sys.argv)
    apply_dark_theme(app)
    window = MainWindow(config)
    window.show()

    exit_code = app.exec()

    window.write_geometry_to(config)
    try:
        save_config(config, config_path)
    except OSError:
        log.exception("Could not save settings to %s", config_path)
    log.info("Exiting with code %d", exit_code)
    return exit_code


if __name__ == "__main__":
    sys.exit(main())
