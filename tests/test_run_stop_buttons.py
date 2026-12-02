"""The toolbar Run/Stop are prominent green/red buttons that mirror their actions."""

import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
pytest.importorskip("PySide6")


@pytest.fixture(scope="module")
def qapp():
    from PySide6.QtWidgets import QApplication

    app = QApplication.instance() or QApplication([])
    yield app


def _win(tmp_path):
    from nbeast.gui.main_window import MainWindow

    return MainWindow(run_root=tmp_path, project_dir=tmp_path / "p")


def test_buttons_exist_and_are_colored(qapp, tmp_path):
    from PySide6.QtWidgets import QPushButton

    from nbeast.gui import theme

    win = _win(tmp_path)
    assert isinstance(win.run_button, QPushButton)
    assert isinstance(win.stop_button, QPushButton)
    assert win.run_button.property("role") == "run"
    assert win.stop_button.property("role") == "stop"
    sheet = theme.build_stylesheet(theme.current())
    assert "#34c759" in sheet and "#ff3b30" in sheet            # system green / red
    assert "Run" in win.run_button.text() and "Stop" in win.stop_button.text()
    win.close()


def test_buttons_start_in_run_ready_state(qapp, tmp_path):
    win = _win(tmp_path)
    win.set_template("Pin cell")
    assert win.run_button.isEnabled()
    assert not win.stop_button.isEnabled()      # nothing running yet
    win.close()


def test_buttons_mirror_action_enabled_state(qapp, tmp_path):
    win = _win(tmp_path)
    # simulate a run starting: run disabled, stop enabled
    win.run_action.setEnabled(False)
    win.stop_action.setEnabled(True)
    assert not win.run_button.isEnabled() and win.stop_button.isEnabled()
    # simulate a run finishing
    win.run_action.setEnabled(True)
    win.stop_action.setEnabled(False)
    assert win.run_button.isEnabled() and not win.stop_button.isEnabled()
    win.close()


def test_button_click_triggers_the_action(qapp, tmp_path, monkeypatch):
    """Clicking a button fires the same slot as the action — stub the slots (patched
    on the class before construction, so the actions bind to the stubs) to avoid
    actually launching OpenMC."""
    from nbeast.gui.main_window import MainWindow

    calls = []
    monkeypatch.setattr(MainWindow, "start_run", lambda self: calls.append("run"))
    monkeypatch.setattr(MainWindow, "stop_run", lambda self: calls.append("stop"))
    win = MainWindow(run_root=tmp_path, project_dir=tmp_path / "p")
    win.stop_action.setEnabled(True)
    win.run_button.click()
    win.stop_button.click()
    assert calls == ["run", "stop"]
    win.close()


def test_shortcuts_still_registered(qapp, tmp_path):
    win = _win(tmp_path)
    assert win.run_action.shortcut().toString() in ("Ctrl+R", "⌘R")
    assert win.stop_action.shortcut().toString() in ("Ctrl+.", "⌘.")
    # actions are on the window so the shortcuts fire even though not in the toolbar
    assert win.run_action in win.actions() and win.stop_action in win.actions()
    win.close()
