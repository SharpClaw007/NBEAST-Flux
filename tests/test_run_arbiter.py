"""The run arbiter: one computation at a time, and model editing locks while it runs."""

import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
pytest.importorskip("PySide6")

from nbeast.gui.main_window import MainWindow  # noqa: E402
from nbeast.gui.run_arbiter import RunArbiter  # noqa: E402


@pytest.fixture(scope="module")
def qapp():
    from PySide6.QtWidgets import QApplication

    app = QApplication.instance() or QApplication([])
    yield app


@pytest.fixture
def win(qapp, tmp_path):
    w = MainWindow(run_root=tmp_path, project_dir=tmp_path / "p", mode="guided")
    w.set_template("Pin cell")
    yield w
    w.close()


def test_acquire_release_cancel(qapp):
    arb = RunArbiter()
    seen = []
    arb.changed.connect(seen.append)
    hits = []
    assert arb.acquire("a", lambda: hits.append("a")) and arb.busy and arb.owner == "a"
    assert not arb.acquire("b", lambda: hits.append("b"))
    arb.cancel()
    assert hits == ["a"]
    arb.release("b")
    assert arb.busy            # not the holder
    arb.release("a")
    assert not arb.busy and arb.owner is None
    assert seen == [True, False]


def test_baseline_run_locks_editing(win, monkeypatch):
    monkeypatch.setattr(win.controller, "start", lambda *a, **k: None)
    pitch = win.doc.current_params["pitch"]
    win.start_run()
    assert win.arbiter.owner == "baseline" and win.edit_locked
    assert not win.run_action.isEnabled() and win.stop_action.isEnabled()
    assert not win.guided.pages["geometry"].isEnabled()
    win.set_param("pitch", pitch + 0.1)
    win.set_template("Godiva")
    assert win.doc.current_params["pitch"] == pitch and win._template == "Pin cell"
    assert win.statusBar().currentMessage() == win.EDIT_LOCKED_MESSAGE
    win._on_failed("boom")
    assert not win.arbiter.busy and not win.edit_locked and win.run_action.isEnabled()


def test_stop_cancels_whoever_holds_the_arbiter(win):
    hits = []
    win.arbiter.acquire("study-002", lambda: hits.append(1))
    win.stop_run()
    assert hits == [1]


def test_undo_and_study_run_are_disabled_while_locked(win):
    win.set_param("pitch", 1.5)
    win.arbiter.acquire("x", lambda: None)
    assert not win._undo_action.isEnabled() and not win._redo_action.isEnabled()
    assert not win.study_pane._run_btn.isEnabled()
    win.arbiter.release("x")
    assert win._undo_action.isEnabled() and win.study_pane._run_btn.isEnabled()
