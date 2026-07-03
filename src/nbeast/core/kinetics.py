"""Reactor kinetics — turn a static k-eigenvalue into a *time-dependent* power history.

A criticality run gives k (hence reactivity ρ = (k−1)/k) and the flux *shape*, but not
the amplitude vs time. This module supplies the time dimension with the standard
tools of criticality-accident analysis:

  * **Tier A — point kinetics.** The point reactor kinetics equations (PRKE) with 6
    delayed-neutron groups. For a *delayed*-supercritical system (0 < ρ < β) this gives
    the stable **reactor period** and a power ramp on the delayed timescale (seconds).
    With *no* feedback and ρ > β (prompt supercritical) it correctly runs away — which
    is why Tier B exists.

  * **Tier B — Fuchs–Nordheim burst.** Add an adiabatic energy feedback ρ(t) = ρ₀ − α·E(t)
    (the fuel heats, expands, density drops, reactivity falls back below prompt-critical)
    and the runaway becomes a self-terminating **prompt burst**: a spike with a finite
    peak power, total fission yield, temperature rise, and width. This is the canonical
    model for the Godiva/SPR pulse experiments and criticality accidents.

Everything here is an **idealized point model**: fixed flux shape, adiabatic (no heat
conduction), and it flags — but does not model — hydrodynamic *disassembly* (Bethe–Tait)
once the fuel would vaporize. Order-of-magnitude and educational, not safety-qualified.

Qt-free and OpenMC-free: it takes kinetics parameters (β_eff, Λ) + a feedback coefficient
as inputs. The GUI/CLI obtains β_eff/Λ from OpenMC (IFP) or the tabulated fallbacks below,
and can derive the feedback coefficient from a density-perturbation reactivity run.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field

import numpy as np

# Energy released per fission that ends up as heat in the fuel (prompt + local), in
# joules. ~180 MeV of the ~200 MeV total is promptly deposited near the fission site.
JOULES_PER_FISSION = 180.0e6 * 1.602_176_634e-19   # ≈ 2.884e-11 J


# ---------------------------------------------------------------------------
# Delayed-neutron data — Keepin 6-group (abundance aᵢ of total β, decay λᵢ [1/s]).
# aᵢ sum to 1; the group fraction βᵢ = aᵢ · β_eff.
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class DelayedGroups:
    abundance: tuple[float, ...]     # aᵢ, sums to 1
    decay: tuple[float, ...]         # λᵢ [1/s]

    def group_betas(self, beta_eff: float) -> np.ndarray:
        return beta_eff * np.asarray(self.abundance, dtype=float)


# Thermal-fission delayed data (Keepin). Fast-spectrum values differ slightly but are
# a fine approximation for a teaching tool; β_eff itself carries the spectrum weighting.
DELAYED = {
    "U235": DelayedGroups((0.033, 0.219, 0.196, 0.395, 0.115, 0.042),
                          (0.0124, 0.0305, 0.111, 0.301, 1.14, 3.01)),
    "Pu239": DelayedGroups((0.035, 0.298, 0.211, 0.326, 0.086, 0.044),
                           (0.0128, 0.0301, 0.124, 0.325, 1.12, 2.69)),
    "U238": DelayedGroups((0.013, 0.137, 0.162, 0.388, 0.225, 0.075),
                          (0.0132, 0.0321, 0.139, 0.358, 1.41, 4.02)),
}


# ---------------------------------------------------------------------------
# Tabulated kinetics + thermal properties for the built-in benchmark metals, used as a
# fallback when OpenMC IFP parameters aren't supplied.
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class SystemKinetics:
    beta_eff: float                  # effective delayed-neutron fraction
    generation_time: float           # Λ [s] (prompt neutron generation time)
    delayed: str                     # key into DELAYED
    # thermal properties for the expansion feedback + temperature rise
    density: float                   # g/cm³
    heat_capacity: float             # J/(kg·K)
    lin_expansion: float             # linear thermal expansion coeff [1/K]
    melting_k: float                 # melting point [K]
    # reactivity sensitivity to a *uniform* density change, dρ/(dρ_density/ρ_density).
    # For a bare metal sphere optical size ~ density^(2/3), so this is order unity; it is
    # the key feedback input and is best *measured* by a density-perturbation MC run
    # rather than tabulated (this default is a rough placeholder).
    density_reactivity: float = 1.0


SYSTEMS = {
    # HEU metal — the Godiva burst reactor (HEU-MET-FAST-001).
    "heu": SystemKinetics(beta_eff=0.0066, generation_time=6.0e-9, delayed="U235",
                          density=18.74, heat_capacity=120.0, lin_expansion=13.9e-6,
                          melting_k=1408.0, density_reactivity=1.0),
    # Plutonium metal — Jezebel-like fast metal (PU-MET-FAST-001).
    "pu": SystemKinetics(beta_eff=0.0020, generation_time=3.0e-9, delayed="Pu239",
                         density=15.61, heat_capacity=140.0, lin_expansion=54.0e-6,
                         melting_k=913.0, density_reactivity=1.1),
}


# ---------------------------------------------------------------------------
# Kinetics parameters actually fed to the solver.
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class Kinetics:
    rho: float                       # reactivity ρ = (k−1)/k  (dimensionless)
    beta_eff: float                  # effective delayed-neutron fraction
    generation_time: float           # Λ [s]
    delayed: DelayedGroups

    @property
    def rho_dollars(self) -> float:
        """Reactivity in dollars (ρ/β). $1 = prompt critical."""
        return self.rho / self.beta_eff

    @property
    def prompt_supercritical(self) -> bool:
        return self.rho > self.beta_eff

    @classmethod
    def from_k(cls, keff: float, system: SystemKinetics) -> "Kinetics":
        rho = (keff - 1.0) / keff
        return cls(rho, system.beta_eff, system.generation_time, DELAYED[system.delayed])


def reactivity(keff: float) -> float:
    return (keff - 1.0) / keff


# ---------------------------------------------------------------------------
# Tier A — point kinetics: stable period (inhour) + a transient solve.
# ---------------------------------------------------------------------------
def stable_period(kin: Kinetics) -> float | None:
    """Asymptotic reactor period T [s] (power ~ e^{t/T}) from the inhour equation — the
    algebraically largest root of  ρ = ω·Λ + Σ ωβᵢ/(ω + λᵢ),  ω = 1/T.

    Returns None for ρ ≤ 0 (subcritical/critical: no growing period)."""
    if kin.rho <= 0:
        return None
    betas = kin.delayed.group_betas(kin.beta_eff)
    lams = np.asarray(kin.delayed.decay, dtype=float)

    def inhour(omega: float) -> float:
        return omega * kin.generation_time + np.sum(omega * betas / (omega + lams)) - kin.rho

    # The dominant root lies in (0, ∞); bracket then bisect. Upper bound scales with the
    # prompt rate for prompt-super, else with the fastest delayed group.
    hi = max(10.0 / kin.generation_time, 10.0 * lams.max()) if kin.prompt_supercritical \
        else 10.0 * lams.max()
    lo, f_lo = 1e-6, inhour(1e-6)
    if f_lo > 0:                                   # already super at tiny ω → very long period
        return 1.0 / 1e-6
    for _ in range(200):
        mid = math.sqrt(lo * hi)
        f = inhour(mid)
        if abs(f) < 1e-12:
            break
        if f < 0:
            lo = mid
        else:
            hi = mid
    return 1.0 / math.sqrt(lo * hi)


@dataclass
class PowerHistory:
    """The time-dependent solution."""
    t: np.ndarray                    # [s]
    power: np.ndarray                # [W]
    energy: np.ndarray               # cumulative fission energy [J]
    temperature: np.ndarray          # fuel temperature [K]
    reactivity: np.ndarray           # instantaneous ρ(t) (may fall under feedback)

    @property
    def total_energy(self) -> float:
        return float(self.energy[-1])

    @property
    def total_fissions(self) -> float:
        return self.total_energy / JOULES_PER_FISSION

    @property
    def peak_power(self) -> float:
        return float(self.power.max())

    @property
    def peak_temperature(self) -> float:
        return float(self.temperature.max())

    @property
    def peak_time(self) -> float:
        return float(self.t[int(self.power.argmax())])


# ---------------------------------------------------------------------------
# Feedback: reactivity lost per joule of fission energy, from thermal expansion.
# ---------------------------------------------------------------------------
def expansion_feedback(system: SystemKinetics, mass_kg: float,
                       density_reactivity: float | None = None,
                       shape_factor: float = 1.0) -> float:
    """α = −dρ/dE  [1/J]: reactivity lost per joule deposited, via adiabatic heating →
    thermal expansion → density drop → reactivity drop. Chain rule:

        dρ/dE = (dρ / d(δρ_dens/ρ_dens)) · (d(δρ_dens/ρ_dens)/dT) · (dT/dE)
              =  density_reactivity        · (−3·α_L)              · (1/(m·c_p))

    (uniform isotropic expansion → fractional density change = −3·α_L·ΔT). ``shape_factor``
    (Tier B+, ≥1) scales the *uniform* coefficient up for the space-time effect that energy
    deposits where the reactivity worth is highest."""
    dr = system.density_reactivity if density_reactivity is None else density_reactivity
    dT_dE = 1.0 / (mass_kg * system.heat_capacity)
    ddens_dT = -3.0 * system.lin_expansion
    return -(dr * ddens_dT * dT_dE) * shape_factor    # positive: reactivity falls as E rises


# ---------------------------------------------------------------------------
# Fuchs–Nordheim closed form (prompt burst on a step insertion above prompt-critical).
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class BurstSummary:
    total_fissions: float
    total_energy_j: float
    peak_power_w: float
    peak_time_s: float
    fwhm_s: float
    temperature_rise_k: float
    prompt_period_s: float

    @property
    def tnt_equivalent_kg(self) -> float:
        return self.total_energy_j / 4.184e6     # 1 kg TNT = 4.184 MJ


def fuchs_nordheim(kin: Kinetics, alpha_E: float, mass_kg: float,
                   heat_capacity: float) -> BurstSummary:
    """Closed-form Nordheim–Fuchs prompt burst. ``alpha_E`` = −dρ/dE [1/J] (feedback).

    Working above prompt critical (ρₚ = ρ − β): total fission energy = 2·ρₚ/α, the peak
    is at half that energy, peak power = ρₚ²/(2·α·Λ), pulse P(t)=P_max·sech²((t−t_m)/2τ)
    with τ = Λ/ρₚ so FWHM = 2·τ·arccosh(√2)·2."""
    rho_p = kin.rho - kin.beta_eff
    if rho_p <= 0 or alpha_E <= 0:
        raise ValueError("Fuchs–Nordheim needs a prompt-supercritical step (ρ>β) and α>0")
    total_energy = 2.0 * rho_p / alpha_E
    peak_power = rho_p * rho_p / (2.0 * alpha_E * kin.generation_time)
    tau = kin.generation_time / rho_p
    fwhm = 4.0 * tau * math.acosh(math.sqrt(2.0))   # sech² FWHM = 2·2τ·arccosh(√2)
    dT = total_energy / (mass_kg * heat_capacity)
    return BurstSummary(
        total_fissions=total_energy / JOULES_PER_FISSION,
        total_energy_j=total_energy,
        peak_power_w=peak_power,
        peak_time_s=0.0,
        fwhm_s=fwhm,
        temperature_rise_k=dT,
        prompt_period_s=tau,
    )


# ---------------------------------------------------------------------------
# Full numerical PRKE (+ optional feedback) — the curve behind both tiers.
# ---------------------------------------------------------------------------
def solve(kin: Kinetics, *, t_max: float, alpha_E: float = 0.0, mass_kg: float = 1.0,
          heat_capacity: float = 120.0, t0_temperature: float = 300.0,
          initial_power: float = 1.0, n_points: int = 2000) -> PowerHistory:
    """Integrate the point kinetics equations with 6 delayed groups.

    ``alpha_E > 0`` enables the adiabatic energy feedback ρ(t)=ρ₀−α·E (Tier B burst);
    ``alpha_E = 0`` is bare kinetics (Tier A). Stiff (Λ~ns vs λ~s), so an implicit
    solver is used. ``initial_power`` seeds the transient (e.g. a spontaneous-fission
    source); the burst *magnitude* under feedback is insensitive to it."""
    from scipy.integrate import solve_ivp

    betas = kin.delayed.group_betas(kin.beta_eff)
    lams = np.asarray(kin.delayed.decay, dtype=float)
    Lam = kin.generation_time
    mc = mass_kg * heat_capacity

    # State: [P, C1..C6, E]. Precursors start at their steady value for the initial power.
    C0 = betas * initial_power / (Lam * lams)
    y0 = np.concatenate([[initial_power], C0, [0.0]])

    def rhs(_t, y):
        P = y[0]
        C = y[1:7]
        E = y[7]
        rho = kin.rho - alpha_E * E
        dP = (rho - kin.beta_eff) / Lam * P + np.dot(lams, C)
        dC = betas / Lam * P - lams * C
        return np.concatenate([[dP], dC, [P]])

    t_eval = np.linspace(0.0, t_max, n_points)
    sol = solve_ivp(rhs, (0.0, t_max), y0, method="LSODA", t_eval=t_eval,
                    rtol=1e-8, atol=1e-12, max_step=t_max / 50.0)
    P = np.clip(sol.y[0], 0.0, None)
    E = sol.y[7]
    temperature = t0_temperature + E / mc
    rho_t = kin.rho - alpha_E * E
    return PowerHistory(sol.t, P, E, temperature, rho_t)


# ---------------------------------------------------------------------------
# High-level: classify the regime and run the right model.
# ---------------------------------------------------------------------------
@dataclass
class Excursion:
    regime: str                      # "subcritical" | "delayed" | "prompt"
    kinetics: Kinetics
    summary: dict = field(default_factory=dict)
    history: PowerHistory | None = None
    burst: BurstSummary | None = None
    warnings: list[str] = field(default_factory=list)


def analyze(keff: float, system: SystemKinetics, *, mass_kg: float,
            density_reactivity: float | None = None,
            beta_eff: float | None = None, generation_time: float | None = None,
            shape_factor: float = 1.0) -> Excursion:
    """End-to-end Tier A+B: from k and a material to a time-resolved excursion.

    ``beta_eff`` / ``generation_time`` override the tabulated values (pass the OpenMC IFP
    results here). ``density_reactivity`` overrides the tabulated dρ/d(density) (pass the
    value measured by a density-perturbation run)."""
    sysk = system
    if beta_eff is not None or generation_time is not None:
        sysk = SystemKinetics(
            beta_eff=beta_eff if beta_eff is not None else system.beta_eff,
            generation_time=generation_time if generation_time is not None else system.generation_time,
            delayed=system.delayed, density=system.density,
            heat_capacity=system.heat_capacity, lin_expansion=system.lin_expansion,
            melting_k=system.melting_k,
            density_reactivity=density_reactivity if density_reactivity is not None
            else system.density_reactivity)
    kin = Kinetics.from_k(keff, sysk)
    warnings: list[str] = []

    if kin.rho <= 0:
        return Excursion("subcritical", kin, warnings=["Subcritical (k ≤ 1): no excursion. "
                         "Any prompt chain dies out; a steady level needs an external or "
                         "spontaneous-fission source (fixed-source mode)."],
                         summary={"reactivity_dollars": kin.rho_dollars})

    if not kin.prompt_supercritical:
        # Delayed supercritical: a slow, controllable ramp on the delayed timescale.
        T = stable_period(kin)
        hist = solve(kin, t_max=min(50.0, 20.0 * (T or 1.0)), alpha_E=0.0, mass_kg=mass_kg,
                     heat_capacity=sysk.heat_capacity, initial_power=1.0)
        return Excursion("delayed", kin, history=hist, warnings=warnings, summary={
            "reactivity_dollars": kin.rho_dollars,
            "stable_period_s": T,
            "doubling_time_s": (T * math.log(2.0)) if T else None,
            "note": "Delayed-supercritical (0 < ρ < β): power rises on the slow delayed-"
                    "neutron timescale — controllable, no prompt burst.",
        })

    # Prompt supercritical → burst. Derive feedback (with the Tier B+ space-time factor).
    alpha_E = expansion_feedback(sysk, mass_kg, density_reactivity, shape_factor=shape_factor)
    if alpha_E <= 0:
        # A measured dρ/d(density) ≤ 0 (statistical noise, or a genuinely feedback-free
        # config) has no self-limiting burst — fall back to the tabulated coefficient so
        # we still report a yield, and flag that it may be disassembly-limited instead.
        warnings.append(
            "No measurable expansion feedback (dρ/d(density) ≤ 0) — using the tabulated "
            "coefficient; a real burst here may be terminated by disassembly, not "
            "expansion, so treat the yield as indicative.")
        alpha_E = expansion_feedback(sysk, mass_kg, 1.0)
    burst = fuchs_nordheim(kin, alpha_E, mass_kg, sysk.heat_capacity)
    # Numerical curve over a few burst widths, centered so the spike is resolved.
    t_max = 40.0 * burst.prompt_period_s
    hist = solve(kin, t_max=t_max, alpha_E=alpha_E, mass_kg=mass_kg,
                 heat_capacity=sysk.heat_capacity, t0_temperature=300.0,
                 initial_power=1.0, n_points=4000)

    peak_temp = 300.0 + burst.temperature_rise_k
    if peak_temp >= sysk.melting_k:
        warnings.append(
            f"Fuel would reach {peak_temp:.0f} K — above the {sysk.melting_k:.0f} K melting "
            "point. A real burst this size terminates by melting/vaporization and "
            "hydrodynamic disassembly (Bethe–Tait), which this adiabatic model doesn't "
            "resolve — treat the yield as a lower bound / order of magnitude.")
    if kin.rho_dollars > 1.5:
        warnings.append(
            f"{kin.rho_dollars:.1f}$ above delayed critical is a violent prompt excursion; "
            "the point-kinetics assumption of a fixed flux shape is stretched.")

    return Excursion("prompt", kin, history=hist, burst=burst, warnings=warnings, summary={
        "reactivity_dollars": kin.rho_dollars,
        "prompt_period_s": burst.prompt_period_s,
        "peak_power_w": burst.peak_power_w,
        "total_fissions": burst.total_fissions,
        "total_energy_j": burst.total_energy_j,
        "tnt_equivalent_kg": burst.tnt_equivalent_kg,
        "fwhm_s": burst.fwhm_s,
        "temperature_rise_k": burst.temperature_rise_k,
        "peak_temperature_k": peak_temp,
        "feedback_alpha_per_j": alpha_E,
        "shape_factor": shape_factor,
    })


# ---------------------------------------------------------------------------
# CLI — `python -m nbeast.core.kinetics --k 1.06 --system pu --mass 33`
# ---------------------------------------------------------------------------
def _eng(x: float, unit: str = "") -> str:
    """Human units with an SI prefix."""
    if x == 0 or not math.isfinite(x):
        return f"{x:g} {unit}".strip()
    prefixes = [(1e12, "T"), (1e9, "G"), (1e6, "M"), (1e3, "k"), (1.0, ""),
                (1e-3, "m"), (1e-6, "µ"), (1e-9, "n"), (1e-12, "p")]
    for scale, p in prefixes:
        if abs(x) >= scale:
            return f"{x / scale:.3g} {p}{unit}".strip()
    return f"{x:.3g} {unit}".strip()


def _sparkline(hist: "PowerHistory", width: int = 64) -> str:
    """A one-line log-power sparkline of the transient."""
    blocks = "▁▂▃▄▅▆▇█"
    p = np.asarray(hist.power, dtype=float)
    idx = np.linspace(0, len(p) - 1, width).astype(int)
    samp = p[idx]
    lo = max(samp[samp > 0].min(), samp.max() * 1e-6) if (samp > 0).any() else 1.0
    logv = np.log10(np.clip(samp, lo, None))
    norm = (logv - logv.min()) / max(logv.max() - logv.min(), 1e-9)
    return "".join(blocks[int(v * (len(blocks) - 1))] for v in norm)


def main(argv: list[str] | None = None) -> int:
    import argparse

    ap = argparse.ArgumentParser(
        description="Reactor kinetics / criticality-excursion analysis from k-effective.")
    ap.add_argument("--k", type=float, required=True, help="k-effective of the configuration")
    ap.add_argument("--system", choices=sorted(SYSTEMS), default="heu",
                    help="fissile metal (sets β_eff, Λ, thermal properties)")
    ap.add_argument("--mass", type=float, help="fuel mass [kg] (default: from a bare sphere)")
    ap.add_argument("--beta-eff", type=float, help="override β_eff (e.g. from OpenMC IFP)")
    ap.add_argument("--generation-time", type=float, help="override Λ [s] (OpenMC IFP)")
    ap.add_argument("--density-reactivity", type=float,
                    help="override dρ/d(density) feedback (e.g. from a perturbation run)")
    args = ap.parse_args(argv)

    system = SYSTEMS[args.system]
    mass = args.mass
    if mass is None and args.k > 1:                 # rough bare-sphere mass for the yield/ΔT
        # crude: assume the given k corresponds to a sphere ~critical-radius-scaled
        mass = 40.0 if args.system == "heu" else 17.0
    ex = analyze(args.k, system, mass_kg=mass or 40.0,
                 beta_eff=args.beta_eff, generation_time=args.generation_time,
                 density_reactivity=args.density_reactivity)

    print(f"\n  Criticality excursion — {args.system.upper()} metal, k = {args.k:.5f}")
    print(f"  reactivity ρ = {ex.kinetics.rho * 1e5:+.0f} pcm  =  {ex.kinetics.rho_dollars:+.3f}$"
          f"   ($1 = prompt critical)")
    print(f"  regime: {ex.regime.upper()}\n")

    s = ex.summary
    if ex.regime == "subcritical":
        pass
    elif ex.regime == "delayed":
        print(f"  stable reactor period : {s['stable_period_s']:.2f} s")
        print(f"  power doubling time   : {s['doubling_time_s']:.2f} s")
        print("  → controllable ramp on the delayed-neutron timescale; no prompt burst.")
    else:  # prompt
        print(f"  prompt period τ       : {_eng(s['prompt_period_s'], 's')}")
        print(f"  burst FWHM            : {_eng(s['fwhm_s'], 's')}")
        print(f"  peak power            : {_eng(s['peak_power_w'], 'W')}")
        print(f"  total fissions        : {s['total_fissions']:.2e}")
        print(f"  energy released       : {_eng(s['total_energy_j'], 'J')}"
              f"  ({s['tnt_equivalent_kg']:.3g} kg TNT-eq)")
        print(f"  fuel temperature rise : {s['temperature_rise_k']:.0f} K"
              f"  → {s['peak_temperature_k']:.0f} K peak")
    if ex.history is not None:
        span = ex.history.t[-1]
        print(f"\n  power(t)  [{_eng(span, 's')} span, log scale]:")
        print("  " + _sparkline(ex.history))
    for w in ex.warnings:
        print(f"\n  ⚠ {w}")
    print()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())


# ---------------------------------------------------------------------------
# Model-context helpers (moved out of the GUI so they're pure + testable).
# ---------------------------------------------------------------------------
def detect_fissile_system(material_selections: dict) -> str:
    """'pu' if any selected material reads as Pu/MOX, else 'heu' — sets the metal's
    thermal/kinetics properties for an excursion."""
    for value in (material_selections or {}).values():
        if any(x in str(value).lower() for x in ("pu", "plut", "mox")):
            return "pu"
    return "heu"


def excursion_inputs(*, system_choice: str = "auto", mass_override: float = 0.0,
                     radius: float | None = None, moderated: bool = False,
                     material_selections: dict | None = None) -> tuple[str, float, float]:
    """Resolve (system_key, mass_kg, generation_time) for an excursion from the model
    context. ``mass_override`` ≤ 0 computes the mass from a bare-sphere ``radius`` (falling
    back to 40 kg); Λ is the tabulated fast/thermal value by moderation."""
    from . import kinetics_measure as km

    system_key = {"HEU": "heu", "Pu": "pu"}.get(system_choice) \
        or detect_fissile_system(material_selections or {})
    system = SYSTEMS[system_key]

    mass = float(mass_override or 0.0)
    if mass <= 0:
        if radius:
            import math

            mass = 4.0 / 3.0 * math.pi * radius ** 3 * system.density / 1000.0
        else:
            mass = 40.0
    gen = km.tabulated_generation_time("thermal" if moderated else "fast")
    return system_key, mass, gen
