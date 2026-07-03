"""Criticality-excursion Study + animated result view (headless)."""

import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
pytest.importorskip("PySide6")
pytest.importorskip("pyqtgraph")

from nbeast.core import kinetics as K  # noqa: E402


@pytest.fixture(scope="module")
def qapp():
    from PySide6.QtWidgets import QApplication

    app = QApplication.instance() or QApplication([])
    yield app


def _win(tmp_path):
    from nbeast.gui.main_window import MainWindow

    return MainWindow(run_root=tmp_path, project_dir=tmp_path / "p")


# ---- study registration + availability -------------------------------------
def test_excursion_kind_registered_and_gated():
    from nbeast.core import studies

    assert "excursion" in studies.STUDY_KINDS
    assert studies.STUDY_KINDS["excursion"].eigenvalue_only
    assert "excursion" in studies.available_kinds(eigenvalue=True, moderated=False)   # bare metal
    assert "excursion" not in studies.available_kinds(eigenvalue=False, moderated=False)  # fixed src


def test_excursion_tab_present(qapp, tmp_path):
    win = _win(tmp_path)
    assert any(win.tabs.tabText(i) == "Excursion" for i in range(win.tabs.count()))
    win.close()


# ---- input resolution -------------------------------------------------------
def test_excursion_inputs_detect_system_and_mass(qapp, tmp_path):
    win = _win(tmp_path)
    win.set_template("Godiva")                       # bare HEU sphere, radius param
    win._add_study("excursion")
    cfg = next(c for c in win.studies.configs() if c.kind == "excursion")
    sk, mass, gen = win._excursion_inputs(cfg)
    assert sk == "heu" and mass > 10 and gen == pytest.approx(6e-9)   # radius→mass, fast Λ
    # explicit override + Pu choice
    cfg.params = {"system": "Pu", "mass_kg": 12.0}
    sk, mass, gen = win._excursion_inputs(cfg)
    assert sk == "pu" and mass == 12.0
    win.close()


def test_run_excursion_study_starts_controller(qapp, tmp_path, monkeypatch):
    win = _win(tmp_path)
    win.set_template("Godiva")
    win._add_study("excursion")
    cfg = next(c for c in win.studies.configs() if c.kind == "excursion")
    captured = {}
    monkeypatch.setattr(win.excursion_controller, "start",
                        lambda model, **kw: captured.update(kw))
    win._active_study = cfg.study_id
    win._run_excursion_study(cfg)
    assert captured["system_key"] == "heu" and captured["mass_kg"] > 0
    assert win._freshness == "running"
    win.close()


# ---- the animated view ------------------------------------------------------
def _view(qapp):
    from nbeast.gui.excursion_view import ExcursionView

    return ExcursionView()


def test_view_prompt_burst_populates(qapp):
    v = _view(qapp)
    ex = K.analyze(1.07, K.SYSTEMS["heu"], mass_kg=52)
    v.set_result(ex, system_key="heu", mass_kg=52)
    assert "prompt" in v._verdict.text().lower() or "$" in v._verdict.text()
    assert v._t_plot is not None and len(v._t_plot) > 10
    assert v._gauges["a"]._value.text() != "—"        # gauges filled
    assert "melting" in v._warnings.text().lower() or v._warnings.text() == ""
    v.close()


def test_view_delayed_and_subcritical(qapp):
    v = _view(qapp)
    v.set_result(K.analyze(1.003, K.SYSTEMS["heu"], mass_kg=54), system_key="heu", mass_kg=54)
    assert "delayed" in v._verdict.text().lower()
    v.set_result(K.analyze(0.9, K.SYSTEMS["pu"], mass_kg=10), system_key="pu", mass_kg=10)
    assert "subcritical" in v._verdict.text().lower()
    assert v._t_plot is None                          # no curve when subcritical
    v.close()


def test_view_sliders_recompute(qapp):
    v = _view(qapp)
    v.set_result(K.analyze(1.002, K.SYSTEMS["heu"], mass_kg=52), system_key="heu", mass_kg=52)
    before = v._ex.regime
    v._sliders["k"].setValue(100)                     # crank k up
    v._recompute()
    assert v._ex.rho_dollars if False else v._ex.kinetics.rho_dollars > \
        K.analyze(1.002, K.SYSTEMS["heu"], mass_kg=52).kinetics.rho_dollars
    v.close()


def test_view_play_animation_and_glow(qapp):
    v = _view(qapp)
    v.set_result(K.analyze(1.07, K.SYSTEMS["heu"], mass_kg=52), system_key="heu", mass_kg=52)
    v._toggle_play()
    for _ in range(70):
        v._advance_play()
    assert 0.0 <= v._core._intensity <= 1.0 and v._core._intensity > 0
    assert v._readout.text()                           # live readout populated
    v.close()


def test_view_handles_no_data_gracefully(qapp):
    v = _view(qapp)
    v._toggle_play()                                   # nothing loaded — must not crash
    v.set_result(K.analyze(0.95, K.SYSTEMS["pu"], mass_kg=10), system_key="pu", mass_kg=10)
    v._toggle_play()                                   # subcritical, no curve
    v.close()


def test_reload_excursion_from_saved_result(qapp, tmp_path):
    from datetime import datetime, timezone

    from nbeast.core.studies import StudyResult

    win = _win(tmp_path)
    win.set_template("Godiva")
    win._add_study("excursion")
    sid = next(c.study_id for c in win.studies.configs() if c.kind == "excursion")
    win.studies.set_result(sid, StudyResult(
        ok=True, summary="prompt burst", scalars={
            "regime": "prompt", "keff": 1.07, "beta_eff": 0.0066, "generation_time": 6e-9,
            "density_reactivity": 1.0, "mass_kg": 52.0, "system_key": "heu"},
        created_utc=datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")))
    win._reload_excursion(sid)
    assert win.tabs.currentWidget() is win.excursion_view
    assert win.excursion_view._t_plot is not None
    win.close()


# ---- excursion is bare-metal-only (no expansion feedback in a lattice) ------
def test_excursion_gated_off_moderated_templates():
    from nbeast.core import studies

    assert "excursion" in studies.available_kinds(eigenvalue=True, moderated=False)   # Godiva
    assert "excursion" not in studies.available_kinds(eigenvalue=True, moderated=True)  # pin cell


def test_excursion_addable_matches_template(qapp, tmp_path):
    win = _win(tmp_path)
    win.set_template("Godiva")           # bare sphere → offered
    assert "excursion" in [k for k, _ in win.model_tree._addable_kinds]
    win.set_template("Pin cell")         # moderated lattice → not offered
    assert "excursion" not in [k for k, _ in win.model_tree._addable_kinds]
    win.close()


def test_run_excursion_refuses_moderated(qapp, tmp_path, monkeypatch):
    win = _win(tmp_path)
    win.set_template("Pin cell")
    started = []
    monkeypatch.setattr(win.excursion_controller, "start", lambda *a, **k: started.append(1))
    # even if a stale excursion config existed on a moderated template, running is refused
    from nbeast.core.studies import StudyConfig
    win._run_excursion_study(StudyConfig(kind="excursion", name="x", study_id="s1"))
    assert not started
    assert "bare fissile" in win.statusBar().currentMessage().lower() or \
        any("bare fissile" in win.messages.list.item(i).text().lower()
            for i in range(win.messages.list.count()))
    win.close()


def test_stale_excursion_pruned_on_reopen(qapp, tmp_path):
    """A criticality-excursion study saved on a moderated lattice is dropped on reopen —
    so a reopened project doesn't carry a stale, invalid study (and its cautions) forward."""
    from nbeast.gui.main_window import MainWindow

    win = MainWindow(run_root=tmp_path, project_dir=tmp_path / "proj")
    win.set_template("Pin cell")
    win.studies.add("excursion", {})            # stale/invalid combo (bypasses the add gate)
    win.studies.add("sweep", {"parameter": "pitch"})   # a valid study — must survive
    win._persist_state()
    win.close()

    reopened = MainWindow(run_root=tmp_path, project_dir=tmp_path / "proj")
    kinds = [c.kind for c in reopened.studies.configs()]
    assert "excursion" not in kinds             # pruned on load
    assert "sweep" in kinds and "keff" in kinds  # valid studies kept
    reopened.close()


def test_excursion_kept_on_reopen_for_bare_template(qapp, tmp_path):
    from nbeast.gui.main_window import MainWindow

    win = MainWindow(run_root=tmp_path, project_dir=tmp_path / "g")
    win.set_template("Godiva")                  # bare sphere → excursion is valid
    win.studies.add("excursion", {})
    win._persist_state()
    win.close()
    reopened = MainWindow(run_root=tmp_path, project_dir=tmp_path / "g")
    assert "excursion" in [c.kind for c in reopened.studies.configs()]   # kept
    reopened.close()


# ---- what-if sliders: neutral == base, and the plot re-ranges per regime ----
def test_slider_anchored_maps_endpoints_and_center():
    from nbeast.gui.excursion_view import _slider_anchored

    assert _slider_anchored(50, 2.0, 5.0, 20.0) == pytest.approx(5.0)    # 50 → base exactly
    assert _slider_anchored(0, 2.0, 5.0, 20.0) == pytest.approx(2.0)     # 0 → lo
    assert _slider_anchored(100, 2.0, 5.0, 20.0) == pytest.approx(20.0)  # 100 → hi


def test_slider_neutral_reproduces_base(qapp):
    from nbeast.core import kinetics as K
    from nbeast.gui.excursion_view import ExcursionView

    base = K.analyze(1.004, K.SYSTEMS["heu"], mass_kg=5.0)   # delayed-super
    v = ExcursionView()
    v.set_result(base, system_key="heu", mass_kg=5.0)
    v._sliders["k"].setValue(100); v._recompute()           # → prompt burst
    assert v._ex.regime == "prompt"
    v._sliders["k"].setValue(50); v._recompute()            # back to neutral
    assert v._ex.regime == base.regime                       # restores the measured run
    assert v._ex.kinetics.rho_dollars == pytest.approx(base.kinetics.rho_dollars, rel=1e-6)


def test_plot_xrange_tracks_data_across_regimes(qapp):
    from nbeast.core import kinetics as K
    from nbeast.gui.excursion_view import ExcursionView

    base = K.analyze(1.004, K.SYSTEMS["heu"], mass_kg=5.0)
    v = ExcursionView()
    v.set_result(base, system_key="heu", mass_kg=5.0)
    v._sliders["k"].setValue(100); v._recompute()           # ns-scale prompt burst
    x0, x1 = v._plot.getViewBox().viewRange()[0]
    assert x1 > 1.0 and x1 <= v._t_plot.max() * 1.2          # not the stuck [0,1] default
    peak_t = float(v._t_plot[int(v._p_plot.argmax())])
    assert x0 <= peak_t <= x1                                # the burst peak is in view
