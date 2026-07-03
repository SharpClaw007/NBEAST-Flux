"""Activation & decay after shutdown — what's left radioactive, and for how long.

Two complementary, offline-capable outputs vs cooling time:

  * **Decay heat** from the self-contained **Way–Wigner** correlation (the textbook
    fission-product afterheat: ~6–7 % of operating power at shutdown, falling as
    t^−0.2) — why a reactor still needs cooling after it's turned off.
  * **Activity, dominant radionuclides, and γ source** via `radioactivedecay` (ICRP-107
    Bateman chains) decaying an inventory — a **representative fission-product** mix
    scaled by the run's fissions, or **neutron-activation** products of the material.

Optional add-on: `radioactivedecay` isn't in the base install, so :func:`is_available`
gates the feature (the Way–Wigner decay heat needs nothing and always works).
"""

from __future__ import annotations

import math


def is_available() -> bool:
    """True when the optional ``radioactivedecay`` package is importable."""
    import importlib.util

    return importlib.util.find_spec("radioactivedecay") is not None


# ---------------------------------------------------------------------------
# Decay heat — Way–Wigner fission-product afterheat (finite irradiation).
# ---------------------------------------------------------------------------
def way_wigner_decay_heat(operating_power_w: float, irradiation_s: float,
                          cooling_s) -> list[float]:
    """Fission-product decay heat [W] at each cooling time, for a reactor that ran at
    ``operating_power_w`` for ``irradiation_s`` then shut down:

        P(t) / P₀ ≈ 0.0622 · [ t^−0.2 − (t + T_irr)^−0.2 ]   (t, T in seconds)

    the classic Way–Wigner estimate (≈6.5 % at shutdown; valid ~1 s–100 d)."""
    out = []
    for t in cooling_s:
        t = max(float(t), 1.0)
        frac = 0.0622 * (t ** -0.2 - (t + irradiation_s) ** -0.2)
        out.append(max(frac, 0.0) * operating_power_w)
    return out


# ---------------------------------------------------------------------------
# Representative U-235 thermal-fission product inventory (cumulative yields) —
# the dominant activity / γ / afterheat contributors. Not a full FP set; labelled
# 'representative' in the UI.
# ---------------------------------------------------------------------------
FISSION_PRODUCTS = {   # nuclide : cumulative fission yield (atoms per fission)
    "Kr-85": 0.00286, "Sr-89": 0.0485, "Sr-90": 0.0575, "Y-91": 0.0590,
    "Zr-95": 0.0650, "Nb-95": 0.0650, "Ru-103": 0.0303, "Ru-106": 0.00401,
    "I-131": 0.0289, "Xe-133": 0.0669, "Cs-134": 0.0, "Cs-137": 0.0617,
    "Ba-140": 0.0621, "La-140": 0.0621, "Ce-141": 0.0585, "Ce-144": 0.0546,
}

# Average γ energy emitted per decay [MeV], for the γ-source estimate.
GAMMA_MEV = {
    "Kr-85": 0.0022, "Sr-89": 0.0001, "Sr-90": 0.0, "Y-91": 0.0013,
    "Zr-95": 0.736, "Nb-95": 0.766, "Ru-103": 0.475, "Ru-106": 0.0,
    "Rh-106": 0.21, "I-131": 0.381, "Xe-133": 0.081, "Cs-134": 1.55,
    "Cs-137": 0.0, "Ba-137m": 0.662, "Ba-140": 0.163, "La-140": 2.35,
    "Ce-141": 0.077, "Ce-144": 0.020, "Pr-144": 0.033,
}

# Common neutron-activation reactions: target → (product, thermal (n,γ) σ [barns]).
ACTIVATION = {
    "Co-59": ("Co-60", 37.2), "Fe-58": ("Fe-59", 1.28), "Mn-55": ("Mn-56", 13.3),
    "Na-23": ("Na-24", 0.53), "Cr-50": ("Cr-51", 15.9), "Ni-64": ("Ni-65", 1.52),
    "Cu-63": ("Cu-64", 4.5), "W-186": ("W-187", 38.1), "Au-197": ("Au-198", 98.7),
    "Ta-181": ("Ta-182", 20.6), "Zn-64": ("Zn-65", 0.76), "Sc-45": ("Sc-46", 27.2),
}

BARN = 1.0e-24   # cm²


def fission_product_inventory(n_fissions: float) -> dict[str, float]:
    """Atoms of each representative fission product after ``n_fissions`` fissions."""
    return {nuc: y * n_fissions for nuc, y in FISSION_PRODUCTS.items() if y > 0}


def activation_inventory(target_atoms: dict[str, float], flux: float,
                         irradiation_s: float) -> dict[str, float]:
    """Atoms of activation product after irradiation, for each activatable target in the
    material: N_p = N_t · (σφ/λ) · (1 − e^{−λ·t_irr}) (saturation activation)."""
    import radioactivedecay as rd

    out: dict[str, float] = {}
    for target, atoms in target_atoms.items():
        if target not in ACTIVATION or atoms <= 0:
            continue
        product, sigma_b = ACTIVATION[target]
        try:
            lam = math.log(2.0) / rd.Nuclide(product).half_life("s")
        except Exception:  # noqa: BLE001
            continue
        rate = atoms * sigma_b * BARN * flux            # (n,γ) production rate [1/s]
        saturated = rate / lam if lam > 0 else 0.0
        out[product] = out.get(product, 0.0) + saturated * (1.0 - math.exp(-lam * irradiation_s))
    return out


# ---------------------------------------------------------------------------
# Decay of an inventory via radioactivedecay: activity, γ source, top nuclides.
# ---------------------------------------------------------------------------
def decay_series(inventory_atoms: dict[str, float], cooling_s) -> dict:
    """Decay ``inventory_atoms`` (atoms) over the given cooling times [s]. Returns
    activity_bq[t], gamma_mev_per_s[t], and the top contributing nuclides at each time."""
    import radioactivedecay as rd

    inv = rd.Inventory({k: v for k, v in inventory_atoms.items() if v > 0}, "num")
    activity, gamma, top = [], [], []
    for t in cooling_s:
        d = inv.decay(float(max(t, 0.0)), "s")
        acts = {str(k): float(v) for k, v in d.activities("Bq").items()}
        total = sum(acts.values())
        g = sum(a * GAMMA_MEV.get(nuc, 0.0) for nuc, a in acts.items())
        activity.append(total)
        gamma.append(g)
        top.append(sorted(acts.items(), key=lambda kv: kv[1], reverse=True)[:5])
    return {"activity_bq": activity, "gamma_mev_per_s": gamma, "top_nuclides": top}


def cooling_grid(t_max_s: float = 3.15e8, n: int = 60) -> list[float]:
    """A log-spaced cooling-time grid from 1 s to ``t_max_s`` (default ~10 years)."""
    lo, hi = 0.0, math.log10(t_max_s)
    return [0.0] + [10.0 ** (lo + (hi - lo) * i / (n - 1)) for i in range(n)]


def analyze(*, mode: str, n_fissions: float = 0.0, operating_power_w: float = 0.0,
            irradiation_s: float = 8.64e4, target_atoms: dict | None = None,
            flux: float = 0.0, t_max_s: float = 3.15e8) -> dict:
    """End-to-end: build the inventory, decay it, and add the Way–Wigner decay heat.

    ``mode`` = 'fission' (spent-fuel FP mix from ``n_fissions`` + ``operating_power_w``)
    or 'activation' (``target_atoms`` in ``flux``). Returns arrays vs cooling time."""
    cooling = cooling_grid(t_max_s)
    if mode == "fission":
        inventory = fission_product_inventory(n_fissions)
        heat = way_wigner_decay_heat(operating_power_w, irradiation_s, cooling)
        heat_label = "Way–Wigner fission-product afterheat"
    else:
        inventory = activation_inventory(target_atoms or {}, flux, irradiation_s)
        heat = [0.0] * len(cooling)                     # activation heat is nuclide-specific
        heat_label = "activation products"
    series = decay_series(inventory, cooling)
    return {"cooling_s": cooling, "decay_heat_w": heat, "heat_label": heat_label,
            "n_species": len(inventory), **series}
