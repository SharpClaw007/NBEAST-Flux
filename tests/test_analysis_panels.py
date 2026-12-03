"""Analysis panels: settings round-trip, result reload, and the run arbiter."""

import json
import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
pytest.importorskip("PySide6")

from nbeast.core.studies import StudyConfig, StudyResult  # noqa: E402
from nbeast.gui.main_window import MainWindow  # noqa: E402
from nbeast.gui.sweep_dialog import SweepDialog, SweepPanel  # noqa: E402


@pytest.fixture(scope="module")
def qapp():
    from PySide6.QtWidgets import QApplication

    app = QApplication.instance() or QApplication([])
    yield app


@pytest.fixture
def win(qapp, tmp_path):
    w = MainWindow(run_root=tmp_path, project_dir=tmp_path / "p")
    w.set_template("Pin cell")
    yield w
    w.close()


def cfg(kind, **params):
    return StudyConfig(kind=kind, name=kind, params=params, study_id="study-009")


# ---- sweep / search -----------------------------------------------------------------
def test_sweep_params_round_trip(win):
    p = SweepPanel(win, "sweep")
    saved = dict(parameter="pitch", lo=1.2, hi=1.6, points=5, target=1.0, max_evals=12,
                 batches=30, particles=400)
    p.load_config(cfg("sweep", **saved))
    assert p.params() == saved


def test_empty_params_use_defaults(win):
    p = SweepPanel(win, "sweep")
    p.load_config(cfg("sweep"))
    out = p.params()
    assert out["parameter"] == win.spec.parameters[0].key and out["hi"] > out["lo"]
    assert (out["points"], out["batches"], out["particles"]) == (7, 60, 1500)


def test_unknown_parameter_falls_back(win):
    p = SweepPanel(win, "sweep")
    p.load_config(cfg("sweep", parameter="radius", lo=5, hi=9))
    assert p.params()["parameter"] == win.spec.parameters[0].key


def test_search_kind_fixes_the_mode_and_prefills(win):
    p = SweepPanel(win, "search")
    p.load_config(cfg("search", parameter="pitch", target=0.98, max_evals=9))
    assert p.mode_combo.isHidden() and p.mode_combo.currentIndex() == 1
    assert p.target_spin.value() == 0.98 and p.maxeval_spin.value() == 9


def test_load_result_rebuilds_the_view(win):
    p = SweepPanel(win, "sweep")
    p.load_config(cfg("sweep", parameter="pitch"))
    ok = p.load_result(StudyResult(
        ok=True, summary="3 points swept over Pitch",
        points=[[1.2, 1.31, 0.001], [1.3, 1.36, 0.001], [1.4, 1.39, 0.001]],
        data={"parameter": "pitch", "mode": "sweep"}))
    assert ok and p.table.rowCount() == 3 and p.phase() == "result"
    assert list(p._curve.getData()[0]) == [1.2, 1.3, 1.4] and p.export_btn.isEnabled()


def _started(win, monkeypatch, kind="sweep"):
    p = SweepPanel(win, kind)
    p.load_config(cfg(kind, parameter="pitch"))
    monkeypatch.setattr(p.controller, "start", lambda *a, **k: None)
    out = []
    p.studyResult.connect(out.append)
    p.start()
    return p, out


def test_run_holds_the_arbiter_and_locks_the_form(win, monkeypatch):
    p, _ = _started(win, monkeypatch)
    assert win.arbiter.owner == p.owner_id and win.edit_locked
    assert not p.controls.isEnabled() and p.stop_btn.isEnabled() and p.phase() == "run"


def test_stop_keeps_partial_points(win, monkeypatch):
    p, out = _started(win, monkeypatch)
    p._on_point(1.2, 1.31, 0.001)
    p._on_finished({"mode": "sweep", "points": [(1.2, 1.31, 0.001)], "stopped": True})
    assert len(out) == 1 and out[0].ok and len(out[0].points) == 1
    assert json.dumps(out[0].to_dict())                     # project-serializable
    assert not win.arbiter.busy and p.controls.isEnabled() and p.phase() == "result"


def test_failed_run_releases_the_arbiter(win, monkeypatch):
    p, out = _started(win, monkeypatch)
    p._on_failed("no cross sections")
    assert not win.arbiter.busy and out == [] and "no cross sections" in p.status.text()


def test_second_run_is_refused_while_busy(win, monkeypatch):
    p, _ = _started(win, monkeypatch)
    q = SweepPanel(win, "sweep")
    assert not q.run_btn.isEnabled()
    q.start()
    assert win.arbiter.owner == p.owner_id and "Another computation" in q.status.text()


def test_dialog_wrapper_forwards_to_the_panel(win):
    d = SweepDialog(win, parent=win)
    assert d.param_combo is d.panel.param_combo
    d._points = [(1.0, 1.0, 0.0)]
    assert d.panel._points == [(1.0, 1.0, 0.0)]
    d.close()
