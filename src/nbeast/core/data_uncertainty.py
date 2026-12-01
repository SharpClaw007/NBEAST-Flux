"""Nuclear-data uncertainty on the spent-fuel decay curves, via SANDY.

Cross sections, fission yields and decay data all carry evaluated uncertainties (ENDF
covariances). This module propagates the **fission-yield** uncertainties — SANDY's
bundled ENDF/B-VIII.0 nuclear-fission-yield covariances, which need no NJOY and work
offline — into **uncertainty bands on the decay-heat and activity curves**: how much of
the afterheat/activity prediction is nuclear-data uncertainty rather than a point value.

Method: sample each fission product's cumulative yield ~ 𝒩(FY, DFY), build an inventory,
decay it (radioactivedecay), repeat; the spread across samples is the ±1σ data band.

Scope note: full cross-section-on-k uncertainty needs NJOY to process the ENDF covariances
into perturbed group data — a heavy Fortran toolchain outside this offline app — so the
tractable, offline nuclear-data-UQ observable here is the decay/activity curve.
"""

from __future__ import annotations

import functools

# Fissile nuclide → SANDY ZAM id for its fission-yield evaluation.
FISSILE_ZAM = {"U235": 922350, "Pu239": 942390, "U238": 922380}

# The ENDF fast-fission yield table (0.5 MeV): the one for an unmoderated assembly.
FAST_YIELD_EV = 5.0e5


def yield_energy_for(*, moderated: bool) -> float | None:
    """The ``energy_ev`` to ask :func:`fission_yields` for, given the system's spectrum:
    ``None`` (the lowest, thermal table) when moderated, the fast table for bare metal."""
    return None if moderated else FAST_YIELD_EV


def is_available() -> bool:
    import importlib.util

    return (importlib.util.find_spec("sandy") is not None
            and importlib.util.find_spec("radioactivedecay") is not None)


def _zap_to_name(zap: int) -> str | None:
    """SANDY ZAP (Z·10000 + A·10 + isomer) → radioactivedecay name ('Cs-137')."""
    import openmc.data

    z, a, m = zap // 10000, (zap % 10000) // 10, zap % 10
    try:
        gnds = openmc.data.gnds_name(z, a, m)          # e.g. 'Cs137' or 'Ba137_m1'
    except Exception:  # noqa: BLE001
        return None
    base = gnds.split("_")[0]
    sym = "".join(ch for ch in base if ch.isalpha())
    mass = "".join(ch for ch in base if ch.isdigit())
    if not sym or not mass:
        return None
    name = f"{sym}-{mass}"
    return name + "m" if "_m" in gnds else name


@functools.lru_cache(maxsize=1)
def _nfpy_table():
    """The whole ENDF/B-VIII.0 fission-yield library as one table, from the archive SANDY
    ships in its wheel. ``zam="all"`` is the only ``get_endf6_file`` path that is local:
    a per-nuclide request goes to the IAEA server first (which may refuse it) and its
    "local" fallback files are not in the pip package."""
    import sandy

    return sandy.Fy.from_endf6(sandy.get_endf6_file("endfb_80", "nfpy", "all")).data


def _pick_energy(available, energy_ev: float | None) -> float:
    """The tabulated incident-neutron energy to use: the lowest one (thermal where the
    evaluation has it) by default, else the table nearest ``energy_ev`` in log-energy."""
    import math

    energies = sorted(float(e) for e in available)
    if energy_ev is None:
        return energies[0]
    target = math.log(max(float(energy_ev), 1.0e-5))
    return min(energies, key=lambda e: abs(math.log(e) - target))


def _cumulative(fissile: str):
    """Cumulative-yield rows (MT=459) for one fissile nuclide, every tabulated energy."""
    zam = FISSILE_ZAM.get(fissile, FISSILE_ZAM["U235"])
    data = _nfpy_table()
    return data[(data.ZAM == zam) & (data.MT == 459)]


def table_energy_ev(fissile: str = "U235", energy_ev: float | None = None) -> float:
    """The incident-neutron energy (eV) of the yield table ``energy_ev`` resolves to."""
    return _pick_energy(_cumulative(fissile).E.unique(), energy_ev)


@functools.lru_cache(maxsize=8)
def fission_yields(fissile: str = "U235", min_yield: float = 1.0e-4,
                   energy_ev: float | None = None) -> dict:
    """{nuclide: (yield, yield_uncertainty)} cumulative fission yields + 1σ, for products
    ``radioactivedecay`` recognizes with yield ≥ ``min_yield``. From SANDY's bundled
    ENDF/B-VIII.0 fission-yield covariances (offline).

    ENDF tabulates the yields at a few incident-neutron energies (thermal, 0.5 MeV,
    14 MeV, …). ``energy_ev=None`` takes the lowest table — thermal, or 0.5 MeV for
    U-238, which has no thermal evaluation; pass an energy to get the nearest table
    (e.g. ``energy_ev=5e5`` for a fast system)."""
    import radioactivedecay as rd

    cum = _cumulative(fissile)
    cum = cum[cum.E == table_energy_ev(fissile, energy_ev)]
    known = set(rd.DEFAULTDATA.nuclides)
    out: dict[str, tuple[float, float]] = {}
    for zap, fy, dfy in zip(cum.ZAP, cum.FY, cum.DFY):
        if fy < min_yield:
            continue
        name = _zap_to_name(int(zap))
        if name and name in known:
            out[name] = (float(fy), float(dfy))
    return out


def _decay_curve(inventory_atoms: dict, cooling_s) -> tuple[list, list]:
    """(activity_bq[t], gamma_mev_per_s[t]) for one inventory."""
    from nbeast.core.decay import GAMMA_MEV

    import radioactivedecay as rd

    inv = rd.Inventory({k: v for k, v in inventory_atoms.items() if v > 0}, "num")
    activity, gamma = [], []
    for t in cooling_s:
        acts = inv.decay(float(max(t, 0.0)), "s").activities("Bq")
        activity.append(sum(float(v) for v in acts.values()))
        gamma.append(sum(float(v) * GAMMA_MEV.get(str(k), 0.0) for k, v in acts.items()))
    return activity, gamma


def uncertainty_bands(n_fissions: float, cooling_s, *, fissile: str = "U235",
                      n_samples: int = 30, seed: int = 1,
                      energy_ev: float | None = None) -> dict:
    """Sample fission yields within their evaluated 1σ and decay each, returning the
    mean and 1σ spread of the activity + γ-source curves (the nuclear-data band).
    ``energy_ev`` picks the yield table (see :func:`fission_yields`; default thermal)."""
    import numpy as np

    yields = fission_yields(fissile, energy_ev=energy_ev)
    names = list(yields)
    fy = np.array([yields[n][0] for n in names])
    dfy = np.array([max(yields[n][1], 0.0) for n in names])
    rng = np.random.default_rng(seed)

    acts, gammas = [], []
    for _ in range(n_samples):
        sampled = np.clip(fy + rng.normal(size=len(fy)) * dfy, 0.0, None)
        inv = {n: float(s) * n_fissions for n, s in zip(names, sampled) if s > 0}
        a, g = _decay_curve(inv, cooling_s)
        acts.append(a)
        gammas.append(g)
    acts = np.asarray(acts)
    gammas = np.asarray(gammas)
    return {
        "n_species": len(names), "n_samples": n_samples,
        "yield_energy_ev": table_energy_ev(fissile, energy_ev),
        "activity_mean": acts.mean(0).tolist(), "activity_std": acts.std(0).tolist(),
        "gamma_mean": gammas.mean(0).tolist(), "gamma_std": gammas.std(0).tolist(),
        "activity_rel_unc": float(np.median(acts.std(0) / np.clip(acts.mean(0), 1e-30, None))),
    }
