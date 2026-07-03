"""Regression tests for the validated benchmarks.

Headline: Godiva must return k_eff ~= 1.0. These run real OpenMC and need a
cross-section library; they skip (not fail) when one isn't configured, and CI
provides one. See conftest.py for the PATH / FI_PROVIDER setup.

Acceptance bands are NOT written here — they derive from ``benchmarks.REFERENCES``
(the single source of truth shared with docs/validation.md via
scripts/regenerate_validation.py), so the doc and the tests can never diverge.
"""

import os
import pathlib

import pytest

_XS = os.environ.get("OPENMC_CROSS_SECTIONS")
requires_data = pytest.mark.skipif(
    not (_XS and pathlib.Path(_XS).exists()),
    reason="OPENMC_CROSS_SECTIONS not set or missing",
)


def _skip_if_data_missing(ref):
    """Skip when a benchmark needs nuclides/elements beyond the bundled starter."""
    from nbeast.core import data, materials

    if not ref.needs:
        return
    available = materials.available_names(_XS)
    if ref.needs_kind == "element":
        present = {data.element_of(n) for n in available}
    else:
        present = available
    if not set(ref.needs) <= present:
        pytest.skip(f"{ref.key} needs {ref.needs_kind}s beyond the bundle: {ref.needs}")


def _run_keff(factory_name, tmp_path, monkeypatch, **kwargs):
    import openmc

    from nbeast.core import benchmarks

    monkeypatch.chdir(tmp_path)
    batches, inactive, particles, seed = kwargs.pop("quality")
    model = getattr(benchmarks, factory_name)(
        batches=batches, inactive=inactive, particles=particles, seed=seed, **kwargs)
    with openmc.StatePoint(model.run(output=False)) as sp:
        return float(sp.keff.nominal_value), float(sp.keff.std_dev)


@requires_data
@pytest.mark.parametrize("key", ["godiva", "jezebel", "lct001", "pincell"])
def test_benchmark_keff_in_band(key, tmp_path, monkeypatch):
    """Each published/regression anchor lands inside its REFERENCES acceptance band."""
    from nbeast.core import benchmarks

    ref = benchmarks.REFERENCES[key]
    _skip_if_data_missing(ref)
    k, sigma = _run_keff(ref.factory, tmp_path, monkeypatch, quality=ref.ci_quality)
    assert benchmarks.within_band(ref, k, sigma), (
        f"{key} k={k:.5f}±{sigma:.5f} outside band around {ref.published:.5f} "
        f"({ref.source}); Δ = {(k - ref.published) * 1e5:+.0f} pcm")


@requires_data
def test_mosteller_pincell_and_doppler(tmp_path, monkeypatch):
    """Mosteller 3.9 wt%: absolute k∞ in band, and a physical Doppler coefficient from the
    HFP−HZP pair (the defect is kernel-insensitive, so it is the tighter check)."""
    import openmc

    from nbeast.core import benchmarks

    ref = benchmarks.REFERENCES["mosteller_hfp"]
    _skip_if_data_missing(ref)
    monkeypatch.chdir(tmp_path)
    b, i, p, s = ref.ci_quality

    def keff(fuel_temp):
        m = benchmarks.mosteller_pincell(enrichment=3.9, fuel_temp=fuel_temp,
                                         particles=p, batches=b, inactive=i, seed=s)
        with openmc.StatePoint(m.run(output=False)) as sp:
            return float(sp.keff.nominal_value), float(sp.keff.std_dev)

    (k_hfp, s_hfp), (k_hzp, _) = keff(900.0), keff(600.0)
    assert benchmarks.within_band(ref, k_hfp, s_hfp), (
        f"Mosteller 3.9% HFP k {k_hfp:.5f} vs {ref.published:.5f}")
    coef = (k_hfp - k_hzp) / (k_hfp * k_hzp) / 300.0 * 1e5             # pcm/K
    lo, hi = -4.0, -1.2                                                 # ref −2.20 ± 0.09
    assert lo < coef < hi, f"Mosteller Doppler coefficient {coef:.2f} pcm/K"


@requires_data
def test_assembly_equals_pincell(tmp_path, monkeypatch):
    """Internal consistency: a reflective N×N assembly is an infinite lattice of identical
    pins, so its k∞ must equal the single pin cell's within combined statistics. Catches
    lattice/boundary regressions the range window would miss."""
    import openmc

    from nbeast.core import benchmarks

    monkeypatch.chdir(tmp_path)
    with openmc.StatePoint(
        benchmarks.pincell(particles=3000, batches=80, inactive=20, seed=1).run(output=False)
    ) as sp:
        k_pin, s_pin = float(sp.keff.nominal_value), float(sp.keff.std_dev)
    with openmc.StatePoint(
        benchmarks.assembly(n_side=3, particles=1500, batches=80, inactive=20, seed=1).run(output=False)
    ) as sp:
        k_asm, s_asm = float(sp.keff.nominal_value), float(sp.keff.std_dev)

    combined = (s_pin ** 2 + s_asm ** 2) ** 0.5
    assert abs(k_pin - k_asm) < 4 * combined + 5e-4, (
        f"assembly k∞ {k_asm:.5f} vs pin {k_pin:.5f} (Δ {(k_asm-k_pin)*1e5:.0f} pcm)")
