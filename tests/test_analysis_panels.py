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


# ---- moderation / depletion ------------------------------------------------------------
def test_moderation_params_and_reload(win):
    from nbeast.gui.moderation_dialog import ModerationPanel

    p = ModerationPanel(win, "moderation")
    saved = dict(knob="pitch", lo=1.1, hi=1.9, points=6, batches=40, particles=800)
    p.load_config(cfg("moderation", **saved))
    assert p.params() == saved
    assert p.load_result(StudyResult(ok=True, summary="Complete — 2 points",
                                     points=[[10.0, 0.8, 0.0], [30.0, 1.2, 0.0]],
                                     data={"knob": "density"}))
    assert list(p.k_curve.getData()[1]) == [0.8, 1.2] and p.export_btn.isEnabled()


def test_moderation_unknown_knob_falls_back(win):
    from nbeast.gui.moderation_dialog import ModerationPanel

    p = ModerationPanel(win, "moderation")
    p.load_config(cfg("moderation", knob="nope"))
    assert p.params()["knob"] == "density"


def test_depletion_params_and_reload(win):
    from nbeast.gui.depletion_dialog import DepletionPanel

    p = DepletionPanel(win, "depletion")
    saved = dict(steps=3, step_days=10.0, normalization="source-rate", value=1e16,
                 integrator=p.integrator_combo.itemText(0), batches=20, particles=300)
    p.load_config(cfg("depletion", **saved))
    assert p.params() == saved
    assert p.load_result(StudyResult(ok=True, summary="k vs burnup",
                                     points=[[0.0, 1.3], [30.0, 1.27]]))
    assert p.table.rowCount() == 2 and list(p._curve.getData()[1]) == [1.3, 1.27]


def test_depletion_keeps_its_honesty_banner(win):
    from PySide6.QtWidgets import QLabel

    from nbeast.gui.depletion_dialog import DepletionPanel

    p = DepletionPanel(win, "depletion")
    assert "not benchmarked" in " ".join(lbl.text() for lbl in p.form.findChildren(QLabel))


def test_depletion_finish_stores_std(win):
    from types import SimpleNamespace

    from nbeast.gui.depletion_dialog import DepletionPanel

    p = DepletionPanel(win, "depletion")
    out = []
    p.studyResult.connect(out.append)
    p._on_finished(SimpleNamespace(error=None, days=[0.0, 30.0], keff=[1.3, 1.27],
                                   keff_std=[1e-3, 1e-3]))
    assert out[0].points == [(0.0, 1.3, 1e-3), (30.0, 1.27, 1e-3)] and out[0].warnings


# ---- poisoning / multigroup ------------------------------------------------------------
TABLE = {"n_groups": 2, "group_edges_eV": [0.0, 0.625, 2e7],
         "group_bounds_eV": [[0.625, 2e7], [0.0, 0.625]], "mgxs_types": ["total", "absorption"],
         "domains": {"fuel": {"total": {"mean": [0.3, 0.5], "std": [0.0, 0.0]},
                              "absorption": {"mean": [0.01, 0.1], "std": [0.0, 0.0]}}}}


def test_poisoning_params_round_trip(win):
    from nbeast.gui.poisoning_dialog import PoisoningPanel

    p = PoisoningPanel(win, "poisoning")
    p.load_config(cfg("poisoning", level="1e14", batches=30, particles=500))
    assert p.params() == dict(level="1e14", batches=30, particles=500)
    assert p.level_combo.currentData() == 1e14


def test_poisoning_reload_shows_the_worth_table(win):
    from nbeast.gui.poisoning_dialog import PoisoningPanel

    p = PoisoningPanel(win, "poisoning")
    assert p.load_result(StudyResult(
        ok=True, summary="Xe-135 -2700 pcm",
        data={"k": [1.30, 1.285, 1.24],
              "sigma": {"sigma_f_u235": 40.0, "sigma_a_xe": 1e6, "sigma_a_sm": 6e4}}))
    text = p.result.text()
    assert "Xe-135 worth" in text and "Spectrum-averaged" in text and "Typical reference" in text


def test_poisoning_finish_stores_case_k(win):
    from nbeast.gui.poisoning_dialog import PoisoningPanel

    p = PoisoningPanel(win, "poisoning")
    out = []
    p.studyResult.connect(out.append)
    p._k = {0: 1.30, 1: 1.285, 2: 1.24}
    p._on_finished({"sigma": {}})
    assert out[0].data["k"] == [1.30, 1.285, 1.24] and "xe_worth" in out[0].scalars


def test_mgxs_params_and_reload(win, tmp_path):
    from pathlib import Path

    from nbeast.core import mgxs_gen
    from nbeast.gui.mgxs_dialog import MgxsPanel

    p = MgxsPanel(win, "mgxs")
    saved = dict(structure="CASMO-4", domain="cell", batches=50, particles=700)
    p.load_config(cfg("mgxs", **saved))
    assert p.params() == saved
    assert p.load_result(StudyResult(ok=True, summary="2-group constants",
                                     data={"table": TABLE}))
    assert p.table.rowCount() == 2 and p.export_csv_btn.isEnabled()
    out = mgxs_gen.export_constants(p._table, str(tmp_path / "x.csv"), fmt="csv")
    assert Path(out).exists()


def test_mgxs_table_is_stored_as_plain_json(win):
    import numpy as np

    from nbeast.gui.analysis_panel import jsonable

    assert json.dumps(jsonable({"a": np.float64(1.5), "b": np.arange(2), "c": (1, 2)})) == \
        '{"a": 1.5, "b": [0, 1], "c": [1, 2]}'


def test_old_results_fall_back_to_summary(win):
    from nbeast.gui.mgxs_dialog import MgxsPanel
    from nbeast.gui.poisoning_dialog import PoisoningPanel

    old = StudyResult(ok=True, summary="2-group constants for 3 domains",
                      scalars={"n_groups": 2})
    assert MgxsPanel(win, "mgxs").load_result(old) is False
    assert PoisoningPanel(win, "poisoning").load_result(StudyResult(ok=True, summary="Xe")) \
        is False


# ---- activation / excursion ------------------------------------------------------------
@pytest.fixture
def godiva(qapp, tmp_path):
    w = MainWindow(run_root=tmp_path, project_dir=tmp_path / "g")
    w.set_template("Godiva")
    yield w
    w.close()


def test_decay_params_round_trip_and_live_result(godiva):
    from nbeast.gui.decay_dialog import DecayPanel

    p = DecayPanel(godiva, "activation")
    if not p.available:
        pytest.skip("radioactivedecay not installed")
    out = []
    p.studyResult.connect(out.append)
    saved = dict(mode="Fission products", power_mw=200.0, flux=1e14, irradiation_days=100.0,
                 nd_band=False)
    p.load_config(cfg("activation", **saved))
    assert p.params() == saved and p.phase() == "result" and p.run_btn.isHidden()
    assert out and out[-1].points and not godiva.arbiter.busy


def test_decay_dialog_seeds_from_the_active_study(godiva):
    from nbeast.gui.decay_dialog import DecayDialog

    godiva._add_study("activation")
    sid = next(c.study_id for c in godiva.studies.configs() if c.kind == "activation")
    c = godiva.studies.get(sid)
    c.params = {"power_mw": 250.0}
    godiva.studies.update(c)
    godiva._active_study = sid
    d = DecayDialog(godiva)
    if d.panel.available:
        assert d.power.value() == 250.0
    d.close()


def test_study_fields_form_round_trip(qapp):
    from nbeast.core.studies import STUDY_KINDS
    from nbeast.gui.studies import StudyFieldsForm

    f = StudyFieldsForm()
    f.set_fields(STUDY_KINDS["excursion"].fields, {"system": "Pu", "mass_kg": 12.0}, [])
    assert f.values() == {"system": "Pu", "mass_kg": 12.0}


def test_excursion_panel_runs_through_the_window(godiva, monkeypatch):
    from nbeast.gui.excursion_panel import ExcursionPanel

    godiva._add_study("excursion")
    sid = next(c.study_id for c in godiva.studies.configs() if c.kind == "excursion")
    monkeypatch.setattr(godiva.excursion_controller, "start", lambda *a, **k: None)
    p = ExcursionPanel(godiva, "excursion")
    p.owner_id = sid
    p.load_config(godiva.studies.get(sid))
    p.start()
    assert godiva.arbiter.owner == sid and p.running and p.phase() == "run"
    assert p.preview is None
    godiva._on_excursion_failed("boom")
    assert not p.running and not godiva.arbiter.busy


def test_excursion_reload_needs_a_saved_run(godiva):
    from nbeast.gui.excursion_panel import ExcursionPanel

    p = ExcursionPanel(godiva, "excursion")
    p.owner_id = "study-404"
    assert p.load_result(StudyResult(ok=True, summary="x")) is False
