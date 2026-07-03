"""Reactor kinetics — point-kinetics period (Tier A) + Fuchs–Nordheim burst (Tier B).

Pure physics (no OpenMC/Qt): scaling laws, regime classification, closed-form vs the
numerical ODE, and energy/positivity invariants."""

import math

import pytest

from nbeast.core import kinetics as K


# ---- reactivity + classification -------------------------------------------
def test_reactivity_and_dollars():
    assert K.reactivity(1.0) == 0.0
    kin = K.Kinetics.from_k(1.01, K.SYSTEMS["heu"])
    assert kin.rho == pytest.approx((1.01 - 1) / 1.01)
    assert kin.rho_dollars == pytest.approx(kin.rho / 0.0066, rel=1e-6)
    # prompt-critical threshold is exactly ρ = β
    assert not K.Kinetics(0.0066 * 0.999, 0.0066, 6e-9, K.DELAYED["U235"]).prompt_supercritical
    assert K.Kinetics(0.0066 * 1.001, 0.0066, 6e-9, K.DELAYED["U235"]).prompt_supercritical


def test_delayed_data_normalized():
    for name, d in K.DELAYED.items():
        assert len(d.abundance) == 6 and len(d.decay) == 6
        assert sum(d.abundance) == pytest.approx(1.0, abs=1e-9), name
        assert all(l2 > l1 for l1, l2 in zip(d.decay, d.decay[1:]))   # increasing λ


# ---- Tier A: stable period (inhour) ----------------------------------------
def test_period_none_when_not_supercritical():
    assert K.stable_period(K.Kinetics.from_k(0.99, K.SYSTEMS["heu"])) is None
    assert K.stable_period(K.Kinetics.from_k(1.0, K.SYSTEMS["heu"])) is None


def test_period_shrinks_with_reactivity():
    periods = [K.stable_period(K.Kinetics.from_k(k, K.SYSTEMS["heu"]))
               for k in (1.001, 1.003, 1.005)]
    assert all(p is not None and p > 0 for p in periods)
    assert periods[0] > periods[1] > periods[2]          # more reactive → shorter period


def test_delayed_supercritical_period_is_seconds():
    # ~$0.5 (delayed super) → period of order seconds, not ms or minutes
    p = K.stable_period(K.Kinetics.from_k(1.003, K.SYSTEMS["heu"]))
    assert 1.0 < p < 60.0


def test_inhour_root_satisfies_equation():
    kin = K.Kinetics.from_k(1.004, K.SYSTEMS["heu"])
    T = K.stable_period(kin)
    omega = 1.0 / T
    betas = kin.delayed.group_betas(kin.beta_eff)
    lams = kin.delayed.decay
    lhs = omega * kin.generation_time + sum(omega * b / (omega + l) for b, l in zip(betas, lams))
    assert lhs == pytest.approx(kin.rho, rel=1e-4)       # ω is a genuine inhour root


# ---- Tier B: Fuchs–Nordheim scaling laws -----------------------------------
def _kin_prompt(dollars):
    beta = 0.0066
    rho = dollars * beta
    return K.Kinetics(rho, beta, 6e-9, K.DELAYED["U235"])


def test_fuchs_scaling_laws():
    kin = _kin_prompt(1.5)          # $1.5 → ρ_p = 0.5β
    a, m, cp = 1e-9, 50.0, 120.0
    b = K.fuchs_nordheim(kin, a, m, cp)
    rho_p = kin.rho - kin.beta_eff
    assert b.total_energy_j == pytest.approx(2 * rho_p / a, rel=1e-9)
    assert b.peak_power_w == pytest.approx(rho_p**2 / (2 * a * kin.generation_time), rel=1e-9)
    assert b.prompt_period_s == pytest.approx(kin.generation_time / rho_p, rel=1e-9)
    # doubling feedback halves the yield; doubling ρ_p quadruples peak power
    b2 = K.fuchs_nordheim(kin, 2 * a, m, cp)
    assert b2.total_energy_j == pytest.approx(b.total_energy_j / 2, rel=1e-9)
    kin_hot = _kin_prompt(2.0)      # ρ_p = 1.0β = 2× the $1.5 case's 0.5β
    b3 = K.fuchs_nordheim(kin_hot, a, m, cp)
    assert b3.peak_power_w == pytest.approx(b.peak_power_w * 4, rel=1e-9)


def test_fuchs_rejects_non_prompt():
    with pytest.raises(ValueError):
        K.fuchs_nordheim(_kin_prompt(0.5), 1e-9, 50.0, 120.0)   # below prompt critical
    with pytest.raises(ValueError):
        K.fuchs_nordheim(_kin_prompt(1.5), 0.0, 50.0, 120.0)    # no feedback


def test_feedback_coefficient_positive_and_scales():
    a = K.expansion_feedback(K.SYSTEMS["heu"], mass_kg=50.0)
    assert a > 0
    # heavier mass → smaller feedback per joule (more thermal inertia)
    assert K.expansion_feedback(K.SYSTEMS["heu"], mass_kg=100.0) == pytest.approx(a / 2, rel=1e-9)


# ---- closed-form vs numerical ----------------------------------------------
def test_closed_form_matches_numerical_burst():
    kin = _kin_prompt(1.5)
    a, m, cp = K.expansion_feedback(K.SYSTEMS["heu"], 50.0), 50.0, 120.0
    closed = K.fuchs_nordheim(kin, a, m, cp)
    hist = K.solve(kin, t_max=40 * closed.prompt_period_s, alpha_E=a, mass_kg=m,
                   heat_capacity=cp, n_points=4000)
    assert hist.total_energy == pytest.approx(closed.total_energy_j, rel=0.02)   # 2%
    assert hist.peak_power == pytest.approx(closed.peak_power_w, rel=0.1)


def test_burst_self_terminates():
    """A prompt burst rises then falls, and feedback drives ρ back below prompt-critical."""
    kin = _kin_prompt(1.3)
    a = K.expansion_feedback(K.SYSTEMS["heu"], 50.0)
    hist = K.solve(kin, t_max=40 * kin.generation_time / (kin.rho - kin.beta_eff),
                   alpha_E=a, mass_kg=50.0, heat_capacity=120.0, n_points=4000)
    assert (hist.power >= 0).all()
    peak_i = int(hist.power.argmax())
    assert 0 < peak_i < len(hist.power) - 1                # peak is interior (rise + fall)
    assert hist.power[-1] < hist.peak_power * 0.5          # quenched after the peak
    assert hist.reactivity[-1] < kin.beta_eff             # fell below prompt-critical
    # energy is the integral of power (monotonic, matches trapezoid)
    assert hist.energy[-1] > hist.energy[0] and (hist.energy[1:] >= hist.energy[:-1]).all()


# ---- end-to-end analyze() regime classification ----------------------------
def test_analyze_regimes():
    assert K.analyze(0.95, K.SYSTEMS["pu"], mass_kg=17).regime == "subcritical"
    assert K.analyze(1.003, K.SYSTEMS["heu"], mass_kg=54).regime == "delayed"   # $0.45
    assert K.analyze(1.05, K.SYSTEMS["pu"], mass_kg=20).regime == "prompt"


def test_analyze_prompt_yield_is_finite_and_warns():
    ex = K.analyze(1.06, K.SYSTEMS["pu"], mass_kg=33)
    s = ex.summary
    assert ex.regime == "prompt" and ex.burst is not None
    assert 1e14 < s["total_fissions"] < 1e19               # a real burst, bounded
    assert s["total_energy_j"] > 0 and s["tnt_equivalent_kg"] > 0
    assert s["peak_temperature_k"] > 300
    assert any("prompt excursion" in w or "melting" in w for w in ex.warnings)


def test_analyze_ifp_overrides_apply():
    # passing OpenMC IFP-style β_eff/Λ changes the dollars + timescale
    base = K.analyze(1.02, K.SYSTEMS["pu"], mass_kg=20)
    over = K.analyze(1.02, K.SYSTEMS["pu"], mass_kg=20, beta_eff=0.0040, generation_time=1e-8)
    assert over.kinetics.beta_eff == 0.0040 and over.kinetics.generation_time == 1e-8
    assert over.kinetics.rho_dollars != base.kinetics.rho_dollars


def test_energy_per_fission_sane():
    assert 2e-11 < K.JOULES_PER_FISSION < 4e-11           # ~180 MeV


# ---- Tier B+ space-time feedback factor ------------------------------------
def test_shape_factor_amplifies_feedback():
    a1 = K.expansion_feedback(K.SYSTEMS["heu"], 50.0, 1.0, shape_factor=1.0)
    a15 = K.expansion_feedback(K.SYSTEMS["heu"], 50.0, 1.0, shape_factor=1.5)
    assert a15 == pytest.approx(1.5 * a1)


def test_shape_factor_reduces_yield():
    base = K.analyze(1.06, K.SYSTEMS["pu"], mass_kg=20, density_reactivity=1.0)
    corr = K.analyze(1.06, K.SYSTEMS["pu"], mass_kg=20, density_reactivity=1.0, shape_factor=1.4)
    # stronger (space-time) feedback quenches the burst sooner → smaller yield
    assert corr.summary["total_fissions"] < base.summary["total_fissions"]
    assert corr.summary["shape_factor"] == 1.4 and base.summary["shape_factor"] == 1.0


def test_shape_factor_moment_math():
    """I = ⟨p³⟩/⟨p²⟩: 1 for a flat profile, >1 for a peaked one."""
    import numpy as np

    from nbeast.core import kinetics_measure as KM

    # flat profile → I = 1 (build via the public formula on a uniform mesh)
    # (unit-check the moment identity directly)
    for peaked in (False, True):
        r = np.linspace(0, 10, 17)
        vol = 4 / 3 * np.pi * (r[1:] ** 3 - r[:-1] ** 3)
        centers = 0.5 * (r[1:] + r[:-1])
        dens = np.ones_like(vol) if not peaked else np.exp(-(centers / 4) ** 2)
        mean = (vol * dens).sum() / vol.sum()
        p = dens / mean
        I = (vol * p ** 3).sum() / (vol * p ** 2).sum()
        assert I == pytest.approx(1.0, abs=1e-9) if not peaked else I > 1.05
    assert KM._SHAPE_BINS == 16
