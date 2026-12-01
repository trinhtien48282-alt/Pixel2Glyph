"""Shared pytest setup."""

import os

# Qt must run without a display in CI and over SSH.
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
