"""Shared test setup.

Ensures OpenMC runs cleanly when tests shell out via ``model.run()``:
  * FI_PROVIDER=tcp avoids the mpich/OFI finalize abort on macOS (bridge101).
  * The directory holding this Python (the conda env's bin) is put on PATH so the
    ``openmc`` executable is found even when the env isn't "activated".
"""

import os
import sys

import pytest

os.environ.setdefault("FI_PROVIDER", "tcp")

_bindir = os.path.dirname(sys.executable)
_path = os.environ.get("PATH", "")
if _bindir not in _path.split(os.pathsep):
    os.environ["PATH"] = _bindir + os.pathsep + _path


@pytest.fixture(autouse=True)
def _no_blocking_dialogs(monkeypatch):
    """Never let a modal dialog block a headless test run.

    A single ``QDialog.exec()`` with no one to close it hangs the whole suite forever
    (e.g. switching to the CAD template with no CAD env auto-opens the setup wizard).
    Neutralise every blocking modal primitive so tests exercise the code paths without
    stalling; an individual test can still monkeypatch these for a specific return value.
    """
    try:
        from PySide6.QtWidgets import (
            QDialog,
            QFileDialog,
            QInputDialog,
            QMenu,
            QMessageBox,
        )
    except Exception:  # noqa: BLE001 — non-GUI test runs without PySide6
        return

    for cls, name, value in (
        (QDialog, "exec", 0),
        (QDialog, "exec_", 0),
        (QMessageBox, "exec", QMessageBox.Ok),
        (QMessageBox, "exec_", QMessageBox.Ok),
        (QMessageBox, "question", QMessageBox.No),      # conservative: don't confirm
        (QMessageBox, "warning", QMessageBox.Ok),
        (QMessageBox, "information", QMessageBox.Ok),
        (QMessageBox, "critical", QMessageBox.Ok),
        (QMenu, "exec", None),
        (QMenu, "exec_", None),
        (QFileDialog, "getOpenFileName", ("", "")),
        (QFileDialog, "getOpenFileNames", ([], "")),
        (QFileDialog, "getSaveFileName", ("", "")),
        (QFileDialog, "getExistingDirectory", ""),
        (QInputDialog, "getText", ("", False)),
    ):
        monkeypatch.setattr(cls, name, lambda *a, _v=value, **k: _v, raising=False)
