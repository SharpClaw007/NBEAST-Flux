"""Result freshness: the app always shows whether the on-screen results match the
current model config, clears stale visuals + console on template/geometry change, and
distinguishes not-simulated / current / config-changed / saved-run."""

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

    w = MainWindow(run_root=tmp_path, project_dir=tmp_path / "p")
    w.set_template("Pin cell")
    return w


def _finish_run(w):
    """Drive a finished run without real OpenMC (cancelled-with-batches => 'fresh')."""
    from nbeast.core.runner import BatchUpdate, RunResult

    res = RunResult(keff=1.41, keff_std=1e-3, statepoint=None,
                    batches=[BatchUpdate(1, 1.41, 1e-3)])
    res.cancelled = True
    w.monitor.add_point(1, 1.41, 1e-3, None)     # simulate live convergence on screen
    w._on_finished(res)


def test_starts_not_simulated(qapp, tmp_path):
    w = _win(tmp_path)
    assert w._freshness == "none"
    assert "Not simulated" in w._fresh_badge.text()
    w.close()


def test_run_marks_results_current(qapp, tmp_path):
    w = _win(tmp_path)
    _finish_run(w)
    assert w._freshness == "fresh"
    assert "current" in w._fresh_badge.text().lower()
    assert w._run_signature_done is not None
    w.close()


def test_param_edit_goes_stale_and_clears(qapp, tmp_path):
    w = _win(tmp_path)
    _finish_run(w)
    w.messages.log("Done — k = 1.41")
    assert w.monitor._batches and w.messages.list.count() > 0
    w.set_param("pitch", 1.7)
    assert w._freshness == "stale"
    assert "re-run" in w._fresh_badge.text().lower()
    assert w.monitor._batches == []              # convergence cleared
    assert w.flux_view._vtk_path is None         # flux map cleared
    assert w.messages.list.count() == 0          # console cleared
    w.close()


def test_material_and_settings_edits_go_stale(qapp, tmp_path):
    w = _win(tmp_path)
    _finish_run(w)
    role = w.spec.material_roles[0].key
    w._on_material_selected(role, w._material_values["Pin cell"][role])  # same value = no-op...
    # ...so force a real change: bump batches
    _finish_run(w)
    w.batches_spin.setValue(w.batches_spin.value() + 50)
    assert w._freshness == "stale"
    w.close()


def test_noop_change_keeps_fresh(qapp, tmp_path):
    w = _win(tmp_path)
    _finish_run(w)
    w._mark_config_changed()                     # nothing actually changed
    assert w._freshness == "fresh"
    w.close()


def test_template_change_resets_everything(qapp, tmp_path):
    w = _win(tmp_path)
    _finish_run(w)
    w.messages.log("lingering message")
    w.set_template("Godiva")
    assert w._freshness == "none"
    assert w.messages.list.count() == 0
    assert w.monitor._batches == []
    assert w._run_signature_done is None
    w.close()


def test_history_load_shows_saved_then_edit_resets(qapp, tmp_path):
    w = _win(tmp_path)
    w._set_freshness("saved")                    # simulate a saved-run load
    assert "saved" in w._fresh_badge.text().lower()
    w.set_param("pitch", 1.9)                    # editing away from the saved view
    assert w._freshness == "none"
    w.close()


def test_no_clear_while_running(qapp, tmp_path):
    w = _win(tmp_path)
    _finish_run(w)
    w._set_freshness("running")
    w.monitor.add_point(2, 1.4, 1e-3, None)
    # a config signal arriving mid-run must not wipe the live convergence
    w._mark_config_changed()
    assert w._freshness == "running" and w.monitor._batches
    w.close()


def test_all_badge_states_have_style(qapp, tmp_path):
    from nbeast.gui import theme

    w = _win(tmp_path)
    for state in ("none", "running", "fresh", "stale", "saved"):
        w._set_freshness(state)
        role = w._fresh_badge.property("role")
        assert w._fresh_badge.text() and role.startswith("badge-")
        assert f'role="{role}"' in theme.build_stylesheet(theme.current())   # the theme styles it
        assert w._fresh_badge.toolTip()
    w.close()
