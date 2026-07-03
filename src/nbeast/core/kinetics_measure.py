"""Measure the kinetics parameters an excursion needs, from real transport passes.

The pure-physics :mod:`nbeast.core.kinetics` takes β_eff, Λ and a feedback coefficient
as inputs; this module *measures* the two most configuration-specific ones with OpenMC,
so a "criticality excursion" study is honest rather than tabulated:

  * **β_eff — prompt-k method.** Run once normally (k) and once with delayed neutrons
    suppressed (k_prompt); β_eff ≈ (k − k_prompt) / k. A standard, robust estimator that
    needs only a settings flag.
  * **feedback — density perturbation.** Re-run at a slightly reduced density and measure
    dρ/d(density): the reactivity a uniform expansion costs, which drives the burst
    quench. (density down → reactivity down → a positive coefficient.)
  * **Λ (generation time)** only sets the burst *timescale*, not the yield (Fuchs–Nordheim
    energy = 2ρₚ/α is Λ-independent), so it is taken from a spectrum-appropriate tabulated
    value for now (IFP measurement is a future refinement) and clearly labelled as such.

``run_k(model) -> keff`` is injected so this stays independent of how a run is launched
(the GUI passes its threaded controller; tests pass a direct Runner).
"""

from __future__ import annotations

import copy
from dataclasses import dataclass


@dataclass
class MeasuredKinetics:
    keff: float
    keff_prompt: float
    beta_eff: float
    density_reactivity: float        # dρ / d(fractional density change), ~+1 for a bare sphere
    generation_time: float           # Λ [s] (tabulated-by-spectrum until IFP is wired)
    generation_time_measured: bool   # False => tabulated fallback
    passes: int                      # transport passes used


def _scaled_density_model(model, factor: float):
    """A copy of ``model`` with every material's density scaled by ``factor``."""
    m = copy.deepcopy(model)
    for mat in m.materials:
        mat.set_density(mat.density_units, mat.density * factor)
    return m


def _prompt_model(model):
    m = copy.deepcopy(model)
    m.settings.create_delayed_neutrons = False
    return m


def measure(base_model, run_k, *, generation_time: float,
            density_step: float = 0.01) -> MeasuredKinetics:
    """Run the passes and return measured kinetics parameters.

    Passes: (1) k, (2) k_prompt for β_eff, (3) k at −``density_step`` for the feedback.
    ``generation_time`` is the spectrum-tabulated Λ fallback (see module docstring)."""
    k = float(run_k(base_model))
    k_prompt = float(run_k(_prompt_model(base_model)))
    beta_eff = (k - k_prompt) / k

    k_lo = float(run_k(_scaled_density_model(base_model, 1.0 - density_step)))
    # density fell by `density_step`; reactivity fell too → positive dρ/d(density fraction)
    rho, rho_lo = (k - 1.0) / k, (k_lo - 1.0) / k_lo
    density_reactivity = (rho - rho_lo) / density_step

    return MeasuredKinetics(
        keff=k, keff_prompt=k_prompt, beta_eff=beta_eff,
        density_reactivity=density_reactivity, generation_time=generation_time,
        generation_time_measured=False, passes=3)


# Spectrum-tabulated Λ fallbacks [s]: fast metal ~ns, thermal reactor ~tens of µs.
GENERATION_TIME = {"fast": 6.0e-9, "thermal": 3.0e-5, "intermediate": 1.0e-7}


def tabulated_generation_time(spectrum: str = "fast") -> float:
    return GENERATION_TIME.get(spectrum, GENERATION_TIME["fast"])
