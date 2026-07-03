"""Automatic kinetics extraction: model variants + the β_eff / feedback estimators.
Uses a mock ``run_k`` so no OpenMC transport is needed (model construction is real)."""

import pytest

pytest.importorskip("openmc")

from nbeast.core import benchmarks
from nbeast.core.kinetics_measure import (
    MeasuredKinetics,
    _prompt_model,
    _scaled_density_model,
    measure,
    tabulated_generation_time,
)


class _R:
    """Minimal RunResult-like object for mocking measure()'s run()."""
    def __init__(self, keff, statepoint=None):
        self.keff = keff
        self.statepoint = statepoint


def _base():
    m = benchmarks.godiva(radius=8.7)
    m.settings.batches = 30
    return m


def test_prompt_model_suppresses_delayed_neutrons():
    base = _base()
    mp = _prompt_model(base)
    assert mp.settings.create_delayed_neutrons is False
    assert base.settings.create_delayed_neutrons in (None, True)   # original untouched


def test_scaled_density_model_scales_all_materials():
    base = _base()
    d0 = [m.density for m in base.materials]
    lo = _scaled_density_model(base, 0.99)
    assert [m.density for m in lo.materials] == pytest.approx([d * 0.99 for d in d0])
    assert [m.density for m in base.materials] == pytest.approx(d0)   # original untouched


def test_measure_estimators():
    base = _base()

    def run(model):
        if model.settings.create_delayed_neutrons is False:
            return _R(1.040)                                # prompt (delayed off)
        if model.materials[0].density < base.materials[0].density * 0.999:
            return _R(1.045)                                # reduced density → lower k
        return _R(1.050)                                    # base

    mk = measure(base, run, generation_time=6e-9, density_step=0.01)
    assert isinstance(mk, MeasuredKinetics)
    assert mk.keff == 1.050 and mk.keff_prompt == 1.040
    assert mk.beta_eff == pytest.approx((1.050 - 1.040) / 1.050)
    # density fell 1% and reactivity fell → positive feedback coefficient
    rho, rho_lo = (1.050 - 1) / 1.050, (1.045 - 1) / 1.045
    assert mk.density_reactivity == pytest.approx((rho - rho_lo) / 0.01)
    assert mk.density_reactivity > 0
    assert mk.passes == 3 and mk.generation_time == 6e-9 and not mk.generation_time_measured


def test_tabulated_generation_time_by_spectrum():
    assert tabulated_generation_time("fast") < tabulated_generation_time("thermal")
    assert tabulated_generation_time("unknown") == tabulated_generation_time("fast")


def test_measured_params_feed_analyze():
    from nbeast.core import kinetics as K

    base = _base()

    def run(m):
        if m.settings.create_delayed_neutrons is False:
            return _R(1.04)
        if m.materials[0].density < base.materials[0].density * 0.999:
            return _R(1.045)                                # density down → k down (feedback)
        return _R(1.05)

    mk = measure(base, run, generation_time=6e-9)
    ex = K.analyze(mk.keff, K.SYSTEMS["heu"], mass_kg=60.0, beta_eff=mk.beta_eff,
                   generation_time=mk.generation_time, density_reactivity=mk.density_reactivity)
    assert ex.kinetics.beta_eff == pytest.approx(mk.beta_eff)
    assert ex.regime in ("delayed", "prompt")
