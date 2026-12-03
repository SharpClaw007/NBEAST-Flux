"""The guided shell and the Guided / Expert mode switch."""

import os
import subprocess
import sys
from types import SimpleNamespace

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
pytest.importorskip("PySide6")

from PySide6.QtCore import QSettings  # noqa: E402

from nbeast.core import materials  # noqa: E402
from nbeast.gui.main_window import MainWindow  # noqa: E402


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


def test_guided_is_the_default_and_hosts_the_views(win):
    assert win.mode == "guided" and win._shell_stack.currentWidget() is win.guided
    assert win.guided.viewport_slot.isAncestorOf(win.tabs) and win.tabs.tabBar().isHidden()
    assert win.guided.current() == "template" and win.tabs.currentWidget() is win.geometry_view


def test_steps_show_the_right_view(win):
    win.guided.go_to("run")
    assert win.tabs.currentWidget() is win.monitor
    win.guided.go_to("settings")
    assert win.guided.preview_stack.currentIndex() == 1
    win.guided.go_to("geometry")
    assert win.guided.preview_stack.currentIndex() == 0
    assert win.tabs.currentWidget() is win.geometry_view


def test_results_is_locked_until_a_result_exists(win):
    assert win.guided.go_to("results") is False and win.guided.current() == "template"
    win._statepoint = "x/statepoint.h5"
    win.stateChanged.emit()
    win.guided.refresh()
    assert win.guided.go_to("results") is True


def test_back_and_next_name_their_neighbours(win):
    win.guided.go_to("materials")
    assert win.guided.back_button.text() == "← Template"
    assert win.guided.next_button.text() == "Geometry →"
    win.guided.next_button.click()
    assert win.guided.current() == "geometry"
    win.guided.go_to("run")
    assert not win.guided.next_button.isEnabled() and win.guided.next_button.toolTip()


def test_step_bar_reflects_edits(win, monkeypatch):
    monkeypatch.setattr(materials, "available_names", lambda *_a, **_k: set())
    win.guided.refresh()
    assert win.guided.step_bar.button("materials").property("state") == "attention"


def test_results_step_leaves_when_results_clear(win):
    win._statepoint = "x/statepoint.h5"
    win.guided.refresh()
    win.guided.go_to("results")
    win._freshness = "fresh"
    win._run_signature_done = "something else"
    win._mark_config_changed()
    win.guided.refresh()
    assert win.guided.current() == "run" and win.tabs.currentWidget() is win.monitor
    assert win.guided.pages["run"].status.text() == win._FRESHNESS["stale"][0]


def test_run_step_keeps_the_monitor_when_results_clear(win):
    win.guided.go_to("run")
    win._clear_results()
    assert win.guided.current() == "run" and win.tabs.currentWidget() is win.monitor


def test_view_menu_shortcut_navigates_steps(win):
    win.view_actions[1].trigger()                           # Convergence
    assert win.guided.current() == "run"


def test_mode_switch_moves_views_and_keeps_state(win):
    p = win.spec.params_in("Geometry")[0]
    win.set_param(p.key, p.default + p.step)
    win.guided.go_to("geometry")
    win.set_mode("expert")
    assert win.mode == "expert" and win._expert_viewport_slot.isAncestorOf(win.tabs)
    assert not win.tabs.tabBar().isHidden() and win.tabs.count() == 5
    assert win.model_tree.currentItem() is win.model_tree.model_group("Geometry")
    assert win._settings_stack.currentWidget() is win.properties and win.properties.rowCount() > 0
    assert win._param_values[win._template][p.key] == pytest.approx(p.default + p.step)
    assert win.doc.undo_stack.count() == 1
    win.model_tree.setCurrentItem(win.model_tree.model_group("Materials"))
    win.set_mode("guided")
    assert win.guided.current() == "materials" and win.guided.viewport_slot.isAncestorOf(win.tabs)


def test_mode_switch_during_run_keeps_updating(win):
    win.guided.go_to("run")
    win._on_started(10)
    win._on_batch(SimpleNamespace(batch=1, keff=1.0, keff_std=0.1, entropy=None))
    win.set_mode("expert")
    win._on_batch(SimpleNamespace(batch=2, keff=1.0, keff_std=0.1, entropy=None))
    win.set_mode("guided")
    assert win.monitor.point_count == 2 and win.run_bar.batch_label.text() == "batch 2 / 10"


def test_mode_controls_stay_in_sync_and_persist(win, tmp_path, monkeypatch):
    path = str(tmp_path / "s.ini")
    monkeypatch.setattr(MainWindow, "_qsettings",
                        staticmethod(lambda: QSettings(path, QSettings.IniFormat)))
    monkeypatch.delenv("NBEAST_UI_MODE", raising=False)
    win.mode_buttons["expert"].click()
    assert win.mode == "expert" and win.mode_actions["expert"].isChecked()
    assert QSettings(path, QSettings.IniFormat).value("interface/mode") == "expert"
    other = MainWindow(run_root=tmp_path / "r2", project_dir=tmp_path / "p2")
    assert other.mode == "expert"
    other.close()


@pytest.mark.parametrize("junk", ["tabs", ["guided", "expert"], 3])
def test_bad_saved_mode_falls_back_to_guided(qapp, tmp_path, monkeypatch, junk):
    path = str(tmp_path / "s.ini")
    monkeypatch.setattr(MainWindow, "_qsettings",
                        staticmethod(lambda: QSettings(path, QSettings.IniFormat)))
    monkeypatch.delenv("NBEAST_UI_MODE", raising=False)
    QSettings(path, QSettings.IniFormat).setValue("interface/mode", junk)
    w = MainWindow(run_root=tmp_path, project_dir=tmp_path / "p")
    assert w.mode == "guided"
    w.close()


def test_env_override_and_bad_argument(qapp, tmp_path, monkeypatch):
    monkeypatch.setenv("NBEAST_UI_MODE", "expert")
    w = MainWindow(run_root=tmp_path, project_dir=tmp_path / "p")
    assert w.mode == "expert"
    with pytest.raises(ValueError):
        w.set_mode("wizard")
    w.close()


def test_top_bar_shows_project_and_template(win):
    assert win._project_label.text() == win.project.name
    assert win._template_label.text() == "Pin cell"
    win.set_template("Godiva")
    assert win._template_label.text() == "Godiva"


def test_interim_analyze_opens_the_study_in_expert_mode(win):
    win._add_study("sweep")
    sid = [c.study_id for c in win.studies.configs() if c.kind == "sweep"][0]
    assert sid
    win.guided.go_to("analyze")
    page = win.guided.pages["analyze"]
    page.refresh()
    page.studies.setCurrentRow(0)
    page.open_button.click()
    assert win.mode == "expert" and win._settings_stack.currentWidget() is win.study_pane



def test_screenshot_script_shoots_each_guided_step(tmp_path):
    out = tmp_path / "shots"
    env = {**os.environ, "QT_QPA_PLATFORM": "offscreen"}
    done = subprocess.run([sys.executable, "scripts/gui_screenshots.py", "--theme", "dark",
                           "--mode", "guided", "--out", str(out)],
                          env=env, capture_output=True, text=True)
    assert done.returncode == 0, done.stdout + done.stderr
    for step in ("template", "materials", "geometry", "settings", "run"):
        assert (out / f"guided-{step}.png").stat().st_size > 5_000


# ---- final review fixes ---------------------------------------------------------
def test_typing_is_not_rewritten_by_a_refresh(win):
    """A refresh between keystrokes must leave the text the user is typing alone."""
    win.guided.go_to("geometry")
    form = win.guided.pages["geometry"].form
    p = next(q for q in win.spec.params_in("Geometry") if q.kind != "int")
    editor = form.editor(p.key)
    from PySide6.QtTest import QTest

    line = editor.lineEdit()
    editor.setFocus()
    editor.selectAll()
    QTest.keyClicks(editor, "1")               # a real keystroke: commits 1.0 as typed
    assert win._param_values[win._template][p.key] == pytest.approx(1.0)
    win.guided.refresh()
    assert line.text().startswith("1") and "1.000" not in line.text()   # not reformatted
    QTest.keyClicks(editor, ".5")              # ...so the rest of the number still goes in
    assert win._param_values[win._template][p.key] == pytest.approx(1.5)


def test_results_step_is_locked_while_a_run_is_in_progress(win):
    win._statepoint = "x/statepoint.h5"
    win._set_freshness("running")
    win.guided.refresh()
    assert not win.step_snapshot().has_result
    assert win.guided.go_to("results") is False


def test_clearing_results_clears_the_keff_readout(win):
    win.run_bar.set_keff(1.00012, 0.0009)
    win._clear_results()
    assert win.run_bar.readout_value.text() == "—"


def test_guided_shell_does_not_refresh_in_expert_mode_or_after_close(win):
    win.set_mode("expert")
    win.guided._refresh_timer.stop()           # drop anything queued while still guided
    win.stateChanged.emit()
    assert not win.guided._refresh_timer.isActive()
    win.set_mode("guided")
    win.close()
    win.stateChanged.emit()
    assert not win.guided._refresh_timer.isActive()
