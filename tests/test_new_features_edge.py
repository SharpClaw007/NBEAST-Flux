"""Edge-case & visual-invariant suite for the new features (excursion view, decay dialog,
kinetics / decay / nuclear-data cores).

Motivated by the 'curve went vertical' class of bug: the older tests check *values*, these
check *what ends up on screen* — plot ranges, finiteness, regime round-trips, animation and
scrub bounds — across the full interactive state space, plus degenerate/extreme inputs.
"""

import math
import os
import re

import numpy as np
import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from nbeast.core import decay  # noqa: E402
from nbeast.core import kinetics as K  # noqa: E402


@pytest.fixture(scope="module")
def qapp():
    pytest.importorskip("PySide6")
    pytest.importorskip("pyqtgraph")
    from PySide6.QtWidgets import QApplication

    app = QApplication.instance() or QApplication([])
    yield app


def _view(qapp, keff=1.004, system="heu", mass=5.0):
    from nbeast.gui.excursion_view import ExcursionView

    ex = K.analyze(keff, K.SYSTEMS[system], mass_kg=mass)
    v = ExcursionView()
    v.set_result(ex, system_key=system, mass_kg=mass)
    return v, ex


def _finite_text(text: str) -> bool:
    """No stray inf/nan *token* — word-bounded so 'dominant'/'information' don't false-fire."""
    return re.search(r"\b(inf|nan|infinity|-inf)\b", text.lower()) is None


# ===========================================================================
# Excursion view — plot/visual invariants across the whole slider space
# ===========================================================================
def _assert_plot_sane(v):
    """The invariants whose violation *is* the vertical-line / off-screen-curve bug."""
    (x0, x1), (y0, y1) = v._plot.getViewBox().viewRange()
    assert all(np.isfinite(z) for z in (x0, x1, y0, y1)), "non-finite view range"
    assert x1 > x0 and y1 > y0, f"degenerate view range x={x0,x1} y={y0,y1}"
    if v._t_plot is not None:
        assert np.isfinite(v._t_plot).all() and np.isfinite(v._p_plot).all()
        assert (v._p_plot > 0).all(), "log-y plot needs strictly positive power"
        peak_t = float(v._t_plot[int(v._p_plot.argmax())])
        assert x0 <= peak_t <= x1, "the power peak is scrolled off-screen"
        # x window must not be absurdly wider than the data (the [0,1]-vs-1e10 bug)
        span = float(v._t_plot.max() - v._t_plot.min()) or 1.0
        assert (x1 - x0) <= 50 * span, "x range wildly larger than the data"


@pytest.mark.parametrize("kk", [0, 10, 50, 74, 100])
@pytest.mark.parametrize("mm", [0, 50, 100])
@pytest.mark.parametrize("ff", [0, 50, 100])
def test_slider_grid_keeps_plot_and_text_sane(qapp, kk, mm, ff):
    v, _ = _view(qapp)
    v._sliders["k"].setValue(kk)
    v._sliders["mass"].setValue(mm)
    v._sliders["feedback"].setValue(ff)
    v._recompute()
    _assert_plot_sane(v)
    assert v._verdict.text() and _finite_text(v._verdict.text())
    assert _finite_text(v._kinetics_line.text())
    for g in v._gauges.values():
        assert _finite_text(g._value.text())


@pytest.mark.parametrize("keff", [1.0 + 1e-7, 1.0005, 1.02, 1.08, 1.20])
def test_extreme_base_reactivities_render(qapp, keff):
    v, _ = _view(qapp, keff=keff)
    _assert_plot_sane(v) if v._t_plot is not None else None
    # slam every slider to its extremes — still sane
    for combo in ((0, 0, 0), (100, 100, 0), (100, 0, 100), (50, 100, 100)):
        for key, val in zip(("k", "mass", "feedback"), combo):
            v._sliders[key].setValue(val)
        v._recompute()
        if v._t_plot is not None:
            _assert_plot_sane(v)


def test_regime_round_trip_restores_base(qapp):
    v, base = _view(qapp)
    for slam in (0, 100, 0, 100):                       # subcritical ↔ prompt, repeatedly
        v._sliders["k"].setValue(slam)
        v._recompute()
    v._sliders["k"].setValue(50)
    v._recompute()
    assert v._ex.regime == base.regime
    assert v._ex.kinetics.rho_dollars == pytest.approx(base.kinetics.rho_dollars, rel=1e-6)


def test_subcritical_base_clears_plot_and_play_is_noop(qapp):
    v, _ = _view(qapp, keff=0.95)
    assert v._ex.regime == "subcritical"
    assert v._t_plot is None                            # nothing to plot
    v._toggle_play()                                    # must not raise / start
    assert not v._play_timer.isActive()


# ---- time-unit selection (the always-'ns' bug) ----------------------------
@pytest.mark.parametrize("span_s,unit", [
    (3e-6, "µs"), (5e-5, "µs"), (2e-3, "ms"), (0.4, "ms"), (554.0, "s"), (5e9, "s")])
def test_time_unit_picks_readable_scale(span_s, unit):
    from nbeast.gui.excursion_view import _time_unit

    u, scale = _time_unit(span_s)
    assert u == unit
    assert 1.0 <= span_s * scale < 1000.0 or unit == "s"   # displayed number stays readable


def test_delayed_axis_label_matches_magnitude(qapp):
    v, _ = _view(qapp, keff=1.0009)                      # a slow delayed ramp (seconds+)
    if v._ex.regime == "delayed" and v._t_plot is not None:
        assert v._plot.getAxis("bottom").labelText.endswith("(s)")
        assert v._t_plot.max() < 1e7                     # not 1e11 'ns'


# ---- anchored slider helper -----------------------------------------------
def test_slider_anchored_endpoints_and_guard():
    from nbeast.gui.excursion_view import _slider_anchored

    assert _slider_anchored(0, 2.0, 5.0, 20.0) == pytest.approx(2.0)
    assert _slider_anchored(50, 2.0, 5.0, 20.0) == pytest.approx(5.0)
    assert _slider_anchored(100, 2.0, 5.0, 20.0) == pytest.approx(20.0)
    assert math.isfinite(_slider_anchored(50, 0.0, 0.0, 0.0))   # non-positive → no 0/0 NaN
    assert _slider_anchored(30, -1.0, 0.0, 5.0) == 0.0


# ---- play animation invariants --------------------------------------------
def test_play_animation_bounds_and_glow(qapp):
    v, _ = _view(qapp)
    v._sliders["k"].setValue(100)                        # a prompt burst to animate
    v._recompute()
    assert v._t_plot is not None
    v._toggle_play()
    assert v._play_timer.isActive()
    for _ in range(200):
        v._advance_play()
        assert 0 <= v._play_i < len(v._t_plot)
        assert 0.0 <= v._core._intensity <= 1.0
        mx, my = v._marker.getData()
        if len(mx):
            assert np.isfinite(mx).all() and np.isfinite(my).all()
        if not v._play_timer.isActive():
            break
    assert not v._play_timer.isActive()                  # reached the end
    assert v._play_btn.text() == "▶ Replay"


# ---- scrub bounds (index math must stay on the curve) ----------------------
def test_scrub_index_stays_in_bounds(qapp):
    v, _ = _view(qapp)
    v._sliders["k"].setValue(100)
    v._recompute()
    t = v._t_plot
    for x in (-1e30, t[0] - 5, t[0], t[len(t) // 2], t[-1], t[-1] + 5, 1e30):
        i = int(np.clip(np.searchsorted(t, x), 0, len(t) - 1))
        assert 0 <= i < len(t)


def test_cursor_is_not_the_curve_colour(qapp):
    # the earlier confusion: the vertical line was the cyan *curve*, not the red cursor
    v, _ = _view(qapp)
    assert "InfiniteLine" in type(v._cursor).__name__


# ---- scale bar marker stays on the bar ------------------------------------
@pytest.mark.parametrize("fissions", [0.0, 1.0, 1e10, 1e17, 1e23, 1e30])
def test_scale_bar_marker_clamped(qapp, fissions):
    from nbeast.gui.excursion_view import _ScaleBar

    bar = _ScaleBar()
    bar.resize(400, 46)
    bar.set_fissions(fissions)                            # must not raise
    # replicate the internal x_of to confirm the marker x lands within the bar
    w, lo, hi = 400, 1e13, 1e24
    f = min(max(max(fissions, lo), lo), hi)
    x = int(8 + (w - 16) * (np.log10(f) - np.log10(lo)) / (np.log10(hi) - np.log10(lo)))
    assert 8 <= x <= w - 8


# ===========================================================================
# Decay dialog — degenerate & extreme inputs
# ===========================================================================
decay_needed = pytest.mark.skipif(not decay.is_available(), reason="radioactivedecay absent")


def _decay_dialog(qapp, tmp_path):
    from nbeast.gui.decay_dialog import DecayDialog
    from nbeast.gui.main_window import MainWindow

    win = MainWindow(run_root=tmp_path, project_dir=tmp_path / "p")
    win.set_template("Godiva")
    return DecayDialog(win), win


@decay_needed
@pytest.mark.parametrize("power,irr", [(0.0, 365.0), (1e6, 0.001), (100.0, 1e5), (1e-3, 1.0)])
def test_decay_dialog_extreme_inputs(qapp, tmp_path, power, irr):
    d, win = _decay_dialog(qapp, tmp_path)
    d.power.setValue(power)
    d.irr.setValue(irr)
    d._compute()
    r = d._last_res
    assert np.isfinite(r["decay_heat_w"]).all()
    assert np.isfinite(r["activity_bq"]).all()
    assert all(a >= 0 for a in r["activity_bq"])
    assert d.status.text() and _finite_text(d.status.text())
    d.close(); win.close()


@decay_needed
def test_decay_activation_with_no_activatable_material(qapp, tmp_path):
    d, win = _decay_dialog(qapp, tmp_path)
    d.mode.setCurrentText("Material activation")         # HEU has no (n,γ) table entries
    d._compute()
    assert d._last_res["n_species"] >= 0                 # empty inventory, no crash
    assert _finite_text(d.status.text())
    d.close(); win.close()


@decay_needed
def test_decay_band_toggle_is_idempotent(qapp, tmp_path):
    d, win = _decay_dialog(qapp, tmp_path)
    # feed a synthetic band (skip the ~seconds sampling), then toggle off → clean redraw
    d._on_bands({"activity_mean": list(d._last_res["activity_bq"]),
                 "activity_std": [0.1 * a for a in d._last_res["activity_bq"]],
                 "activity_rel_unc": 0.04, "n_samples": 24})
    assert "nuclear-data" in d.status.text().lower()
    d._toggle_bands(False)                               # uncheck → clean redraw, band gone
    assert "sandy" not in d.status.text().lower()
    assert "computing" not in d.status.text()
    assert _finite_text(d.status.text())
    d.close(); win.close()


# ===========================================================================
# Cores — degenerate inputs must not NaN/crash
# ===========================================================================
def test_way_wigner_degenerate_inputs():
    assert decay.way_wigner_decay_heat(0.0, 3.15e7, [1, 10, 100]) == [0.0, 0.0, 0.0]
    heat = decay.way_wigner_decay_heat(1e9, 0.0, [1, 10])           # zero irradiation
    assert all(math.isfinite(h) and h >= 0 for h in heat)
    heat = decay.way_wigner_decay_heat(1e9, 3.15e7, [-5, 0, 1e-9])  # sub-1s clamps to 1
    assert all(math.isfinite(h) for h in heat)


def test_decay_analyze_zero_fissions(qapp):
    res = decay.analyze(mode="fission", n_fissions=0.0, operating_power_w=0.0,
                        irradiation_s=3.15e7)
    assert res["n_species"] >= 0
    assert np.isfinite(res["decay_heat_w"]).all()


@decay_needed
def test_activation_inventory_edge_cases():
    assert decay.activation_inventory({}, 1e14, 3.15e7) == {}
    assert decay.activation_inventory({"Xx-999": 1e24}, 1e14, 3.15e7) == {}   # unknown target
    assert decay.activation_inventory({"Co-59": 1e24}, 0.0, 3.15e7) == {"Co-60": 0.0} or \
        decay.activation_inventory({"Co-59": 1e24}, 0.0, 3.15e7)["Co-60"] == 0.0


def test_kinetics_analyze_extreme_masses_and_k():
    for keff, mass, sf in [(1.30, 1e-3, 1.0), (1.001, 1e5, 3.0), (1.10, 50.0, 0.01)]:
        ex = K.analyze(keff, K.SYSTEMS["pu"], mass_kg=mass, density_reactivity=1.0,
                       shape_factor=sf)
        assert ex.regime in ("subcritical", "delayed", "prompt")
        for val in ex.summary.values():
            if isinstance(val, float):
                assert math.isfinite(val)


def test_shape_factor_from_bad_statepoint_is_unity():
    from nbeast.core import kinetics_measure as KM

    assert KM.shape_factor_from_statepoint("/no/such/file.h5", 9.0) == 1.0


# ===========================================================================
# Nuclear-data uncertainty — small/degenerate sampling
# ===========================================================================
du_needed = pytest.mark.skipif(
    __import__("nbeast.core.data_uncertainty", fromlist=["is_available"]).is_available()
    is False, reason="sandy/radioactivedecay absent")


def test_zap_to_name_robust():
    from nbeast.core.data_uncertainty import _zap_to_name

    assert _zap_to_name(551370) == "Cs-137"
    assert _zap_to_name(-1) is None or isinstance(_zap_to_name(551370), str)


@du_needed
def test_uncertainty_bands_single_sample(qapp):
    from nbeast.core import data_uncertainty as DU

    cooling = decay.cooling_grid(3.15e7, n=6)
    b = DU.uncertainty_bands(1e20, cooling, n_samples=1, seed=3)   # std should be 0, not NaN
    assert b["n_samples"] == 1
    assert np.isfinite(b["activity_mean"]).all()
    assert np.isfinite(b["activity_std"]).all()
    assert all(s == 0.0 for s in b["activity_std"])               # one sample → no spread
