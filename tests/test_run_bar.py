"""The run bar: Run / Stop, progress, k-eff readout, freshness badge and the Messages
button live in one strip under every view."""

import os
from types import SimpleNamespace

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
pytest.importorskip("PySide6")


@pytest.fixture(scope="module")
def qapp():
    from PySide6.QtWidgets import QApplication

    app = QApplication.instance() or QApplication([])
    yield app


@pytest.fixture
def win(qapp, tmp_path):
    from nbeast.gui.main_window import MainWindow

    w = MainWindow(run_root=tmp_path, project_dir=tmp_path / "p")
    w.set_template("Pin cell")
    yield w
    w.close()


def test_run_and_stop_live_in_the_run_bar(win):
    assert win.run_bar.isAncestorOf(win.run_button) and win.run_bar.isAncestorOf(win.stop_button)
    assert win.run_bar.isAncestorOf(win._fresh_badge)
    assert win.run_button.property("role") == "run" and win.stop_button.property("role") == "stop"


def test_progress_and_keff_follow_a_run(win):
    win._on_started(100)
    win._on_batch(SimpleNamespace(batch=12, keff=1.41023, keff_std=0.00087, entropy=None))
    assert win.run_bar.batch_label.text() == "batch 12 / 100"
    assert win.run_bar.progress.value() == 12
    assert win.run_bar.readout_value.text() == "1.41023 ± 0.00087"


def test_fixed_source_wording(win):
    win.set_template("Shield slab")
    assert win.run_bar.readout_caption.text() == "Fixed source"
    assert "k" not in win.run_bar.readout_value.text().lower()
    win.set_template("Pin cell")
    assert win.run_bar.readout_caption.text() == "k-eff"


def test_messages_button_counts_then_opens_on_error(win):
    win.show()
    assert not win.messages.isVisible()
    win.messages.log("note")
    win.messages.log("careful", "warning")
    assert win.run_bar.messages_button.text() == "Messages (2)"
    assert win.run_bar.messages_button.property("role") == "warning"
    win.messages.log("boom", "error")
    assert win.messages.isVisible() and win.run_bar.messages_button.isChecked()
    assert win.run_bar.messages_button.text() == "Messages"


def test_cmd_r_still_runs(win):
    assert win.run_action.shortcut().toString() == "Ctrl+R"
    assert win.run_action in win.actions()


def test_tabs_and_messages_keep_working(win):
    assert win.tabs.count() == 5 and win.tabs.currentWidget() is win.geometry_view
    win.messages.log("x")
    assert win.messages.list.count() == 1


def make_run_bar():
    from PySide6.QtWidgets import QLabel, QPushButton

    from nbeast.gui.messages import MessagesStrip
    from nbeast.gui.run_bar import RunBar

    return RunBar(QPushButton("Run"), QPushButton("Stop"), QLabel(), MessagesStrip())


def test_run_bar_shows_a_task(qapp):
    bar = make_run_bar()
    bar.start_task("Pitch sweep")
    assert not bar.progress.isHidden() and bar.progress.maximum() == 0
    assert bar.batch_label.text() == "Pitch sweep"
    bar.set_task(2, 7, "Run 3/7: 1.3")
    assert (bar.progress.value(), bar.progress.maximum()) == (2, 7)
    bar.finish()
    assert bar.progress.isHidden()
