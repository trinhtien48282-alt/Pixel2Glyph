"""Logging setup."""

import logging
from collections.abc import Iterator
from pathlib import Path

import pytest

from pixel2glyph.utils.logging import LOG_FILE_NAME, setup_logging


@pytest.fixture(autouse=True)
def _remove_handlers() -> Iterator[None]:
    yield
    root = logging.getLogger()
    for handler in list(root.handlers):
        if handler.name == "pixel2glyph":
            root.removeHandler(handler)
            handler.close()


def test_setup_is_idempotent_and_writes_file(tmp_path: Path) -> None:
    log_path = setup_logging(tmp_path)
    setup_logging(tmp_path)
    ours = [h for h in logging.getLogger().handlers if h.name == "pixel2glyph"]
    assert len(ours) == 2
    assert log_path == tmp_path / LOG_FILE_NAME

    logging.getLogger("pixel2glyph.test").info("marker-line")
    for handler in ours:
        handler.flush()
    assert "marker-line" in log_path.read_text(encoding="utf-8")
