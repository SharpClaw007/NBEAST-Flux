"""Persistent studies — configured, re-runnable analyses saved in the project.

A **Study** is the durable replacement for the one-shot analysis dialogs: it captures
*what* to run (kind + parameters + run quality) as serializable data, so it survives
closing a window and reopening a project, and can be re-run or duplicated. This module
is the Qt-free model + registry; the GUI builds config forms from the registry, runs
studies on a shared queue, and stores their results back here.

Study kinds (v1): ``keff`` (a single eigenvalue/fixed-source run — the default study
every project gets), ``sweep`` and ``search`` (parameter sweep / criticality search),
``moderation``, ``poisoning``, ``mgxs``, ``depletion``. Each kind advertises the
parameter fields the form should show via :data:`STUDY_KINDS`.
"""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class StudyField:
    """One configurable parameter of a study kind (drives the generic config form)."""

    key: str
    label: str
    kind: str            # "float" | "int" | "choice" | "param" (a template parameter)
    default: object = None
    minimum: float = 0.0
    maximum: float = 1.0e12
    choices: tuple = ()
    help: str = ""


@dataclass(frozen=True)
class StudyKind:
    key: str
    label: str
    summary: str
    fields: tuple[StudyField, ...] = ()
    eigenvalue_only: bool = True
    needs_moderator: bool = False
    bare_only: bool = False           # only for bare (leakage-driven) assemblies, not lattices


# The registry the GUI enumerates. Quality (batches/particles/seed) is common to every
# study and handled separately, so it is not repeated in each kind's fields.
STUDY_KINDS: dict[str, StudyKind] = {
    "keff": StudyKind(
        "keff", "k-effective run",
        "A single transport run — k-eff (eigenvalue) or flux/dose (fixed source).",
        eigenvalue_only=False,
    ),
    "sweep": StudyKind(
        "sweep", "Parameter sweep",
        "Vary one model parameter over a range and watch k respond.",
        fields=(
            StudyField("parameter", "Parameter", "param", help="Which model parameter to vary."),
            StudyField("lo", "From", "float", help="Range start (parameter units)."),
            StudyField("hi", "To", "float", help="Range end."),
            StudyField("points", "Points", "int", default=7, minimum=2, maximum=50),
        ),
    ),
    "search": StudyKind(
        "search", "Criticality search",
        "Find the parameter value that drives k to a target (reported x ± σₓ).",
        fields=(
            StudyField("parameter", "Parameter", "param"),
            StudyField("target", "Target k", "float", default=1.0, minimum=0.1, maximum=5.0),
            StudyField("lo", "Bracket from", "float"),
            StudyField("hi", "Bracket to", "float"),
            StudyField("max_evals", "Max evaluations", "int", default=12, minimum=3, maximum=30),
        ),
    ),
    "moderation": StudyKind(
        "moderation", "Moderation / reactivity curve",
        "k, reactivity, and source multiplication vs moderator density.",
        needs_moderator=True,
    ),
    "poisoning": StudyKind(
        "poisoning", "Reactor poisoning (Xe-135 / Sm-149)",
        "Equilibrium fission-product worths, spectrum-consistent.",
        needs_moderator=True,
        fields=(
            StudyField("level", "Xe-135 level", "choice", default="saturation",
                       choices=("saturation", "1e13", "1e14"),
                       help="Saturated operating equilibrium (default) or a sub-saturation flux."),
        ),
    ),
    "mgxs": StudyKind(
        "mgxs", "Multigroup constants",
        "Collapse the run into a complete few-group diffusion set.",
        fields=(
            StudyField("structure", "Group structure", "choice", default="CASMO-2",
                       choices=("CASMO-2", "CASMO-4", "CASMO-8", "CASMO-16")),
        ),
    ),
    "depletion": StudyKind(
        "depletion", "Depletion / burnup",
        "k vs burnup as the fuel depletes (needs a chain download).",
        fields=(
            StudyField("steps", "Burnup steps", "int", default=5, minimum=1, maximum=200),
            StudyField("step_days", "Days per step", "float", default=30.0,
                       minimum=0.1, maximum=3650.0),
        ),
    ),
    "excursion": StudyKind(
        "excursion", "Criticality excursion",
        "Time-resolved power excursion: measures k + kinetics (β_eff, feedback) and "
        "solves the burst / ramp vs time (Fuchs–Nordheim point kinetics).",
        eigenvalue_only=True,
        bare_only=True,               # bare metal only — a lattice has no expansion feedback
        fields=(
            StudyField("system", "Fissile metal", "choice", default="auto",
                       choices=("auto", "HEU", "Pu"),
                       help="Sets thermal/kinetics properties; 'auto' detects it from the fuel."),
            StudyField("mass_kg", "Fuel mass (kg)", "float", default=0.0,
                       minimum=0.0, maximum=1.0e6,
                       help="Fuel mass for yield + temperature; 0 = compute from the geometry."),
        ),
    ),
    "activation": StudyKind(
        "activation", "Activation & decay heat",
        "After shutdown: decay heat (Way–Wigner), activity, γ source, and the dominant "
        "radionuclides vs cooling time (needs the radioactivedecay add-on).",
        eigenvalue_only=True,
        fields=(
            StudyField("mode", "Source", "choice", default="Fission products",
                       choices=("Fission products", "Material activation"),
                       help="Spent-fuel fission products, or neutron-activation of the material."),
            StudyField("power_mw", "Operating power (MW)", "float", default=100.0,
                       minimum=0.0, maximum=1.0e6, help="Reactor power during operation."),
            StudyField("flux", "Flux (n/cm²·s)", "float", default=1.0e14,
                       minimum=0.0, maximum=1.0e18, help="Neutron flux for activation mode."),
            StudyField("irradiation_days", "Irradiation (days)", "float", default=365.0,
                       minimum=0.001, maximum=1.0e5),
        ),
    ),
}


@dataclass
class StudyConfig:
    """A study's serializable definition: kind + name + parameters + run quality."""

    kind: str
    name: str
    params: dict = field(default_factory=dict)
    quality: dict = field(default_factory=dict)     # batches / particles / seed
    study_id: str = ""

    def to_dict(self) -> dict:
        return {"kind": self.kind, "name": self.name, "params": dict(self.params),
                "quality": dict(self.quality), "study_id": self.study_id}

    @classmethod
    def from_dict(cls, data: dict) -> "StudyConfig":
        return cls(kind=data.get("kind", "keff"), name=data.get("name", ""),
                   params=dict(data.get("params", {})), quality=dict(data.get("quality", {})),
                   study_id=data.get("study_id", ""))

    @property
    def spec(self) -> StudyKind | None:
        return STUDY_KINDS.get(self.kind)

    def to_script(self, *, template: str, params: dict, materials: dict,
                  cross_sections: str | None = None) -> str:
        """Emit a standalone Python script that reproduces this study using only
        ``nbeast.core`` — the GUI-and-script promise. ``template``/``params``/``materials``
        are the model-building context the study runs against (the GUI passes its current
        selection)."""
        return render_study_script(self, template=template, params=params,
                                   materials=materials, cross_sections=cross_sections)


@dataclass
class StudyResult:
    """The outcome of running a study — scalar results + artifact references, saved
    in the project so plots reload without a re-run."""

    ok: bool = False
    summary: str = ""
    scalars: dict = field(default_factory=dict)     # e.g. {"keff": 1.413, "keff_std": 8.6e-4}
    points: list = field(default_factory=list)      # sweep/curve points
    artifacts: dict = field(default_factory=dict)   # name -> path relative to project
    created_utc: str = ""
    warnings: list = field(default_factory=list)
    # What a full result view needs beyond points + scalars (e.g. the multigroup table,
    # the poisoning case k-values). Optional: results saved before it load with {}.
    data: dict = field(default_factory=dict)

    def to_dict(self) -> dict:
        return {"ok": self.ok, "summary": self.summary, "scalars": dict(self.scalars),
                "points": list(self.points), "artifacts": dict(self.artifacts),
                "created_utc": self.created_utc, "warnings": list(self.warnings),
                "data": dict(self.data)}

    @classmethod
    def from_dict(cls, data: dict) -> "StudyResult":
        return cls(ok=data.get("ok", False), summary=data.get("summary", ""),
                   scalars=dict(data.get("scalars", {})), points=list(data.get("points", [])),
                   artifacts=dict(data.get("artifacts", {})),
                   created_utc=data.get("created_utc", ""), warnings=list(data.get("warnings", [])),
                   data=dict(data.get("data") or {}))


def default_name(kind: str, existing: list[str]) -> str:
    """A unique default study name ('Parameter sweep', 'Parameter sweep 2', …)."""
    base = STUDY_KINDS[kind].label if kind in STUDY_KINDS else kind
    if base not in existing:
        return base
    n = 2
    while f"{base} {n}" in existing:
        n += 1
    return f"{base} {n}"


def available_kinds(*, eigenvalue: bool, moderated: bool) -> list[str]:
    """Study kinds applicable to the current template."""
    out = []
    for key, spec in STUDY_KINDS.items():
        if spec.eigenvalue_only and not eigenvalue:
            continue
        if spec.needs_moderator and not moderated:
            continue
        if spec.bare_only and moderated:          # excursion: no expansion feedback in a lattice
            continue
        out.append(key)
    return out


# ===========================================================================
# Study → standalone script (Tier 3 scriptability). Emits runnable Python that
# uses only nbeast.core, so any GUI study reproduces headlessly / in a pipeline.
# ===========================================================================
def _int_params(template: str) -> set[str]:
    from . import specs

    spec = specs.SPECS.get(template)
    return {p.key for p in spec.parameters if p.kind == "int"} if spec else set()


def _quality(config: "StudyConfig") -> tuple[int, int, int]:
    q = config.quality or {}
    return int(q.get("batches", 100)), int(q.get("particles", 5000)), int(q.get("seed", 1))


_HEADER = '''#!/usr/bin/env python
"""Reproduce NBEAST study {name!r} ({kind}) with only nbeast.core.

Auto-generated by NBEAST. Run headlessly:
    OPENMC_CROSS_SECTIONS=/path/to/cross_sections.xml python {fname}
(or set the path below). See docs/api.md for the supported nbeast.core surface.
"""
import os
{xs_line}
from pathlib import Path

from nbeast.core import specs
from nbeast.core.runner import Runner

TEMPLATE = {template!r}
PARAMS = {params!r}
MATERIALS = {materials!r}
BATCHES, PARTICLES, SEED = {batches}, {particles}, {seed}
INACTIVE = min(20, max(5, BATCHES // 5))

spec = specs.SPECS[TEMPLATE]
runner = Runner(cross_sections=os.environ.get("OPENMC_CROSS_SECTIONS"))
RUNS = Path("nbeast_runs"); RUNS.mkdir(exist_ok=True)


def build(**overrides):
    """Build the model, optionally overriding a swept parameter."""
    p = dict(PARAMS); p.update(overrides)
    return spec.build(batches=BATCHES, particles=PARTICLES, inactive=INACTIVE,
                      seed=SEED, **MATERIALS, **p)
'''

_BODY_KEFF = '''

res = runner.run(build(), RUNS / "keff")
print(f"k-effective = {res.keff:.5f} +/- {res.keff_std or 0.0:.5f}")
'''

_BODY_SWEEP = '''
from nbeast.core.sweep import sweep_values

PARAM, LO, HI, POINTS = {param!r}, {lo!r}, {hi!r}, {points}
points = []
for i, x in enumerate(sweep_values(LO, HI, POINTS)):
    xv = {coerce}
    res = runner.run(build(**{{PARAM: xv}}), RUNS / f"sweep{{i:03d}}")
    if res.keff is None:
        print(f"  {{PARAM}} = {{xv:g}}  ->  (skipped)"); continue
    points.append((xv, float(res.keff), float(res.keff_std or 0.0)))
    print(f"  {{PARAM}} = {{xv:g}}  ->  k = {{res.keff:.5f}} +/- {{res.keff_std or 0.0:.5f}}")
print("points =", points)
'''

_BODY_SEARCH = '''
from nbeast.core.sweep import CriticalitySearch

PARAM = {param!r}
search = CriticalitySearch({lo!r}, {hi!r}, target={target!r}, max_evals={max_evals})
i = 0
while (x := search.propose()) is not None:
    xv = {coerce}
    res = runner.run(build(**{{PARAM: xv}}), RUNS / f"search{{i:03d}}")
    if res.keff is None:
        print(f"  eval {{i}}: {{xv:g}} -> unevaluable, stopping"); break
    search.submit(xv, float(res.keff), float(res.keff_std or 0.0))
    print(f"  eval {{i}}: {{PARAM}} = {{xv:g}}  ->  k = {{res.keff:.5f}}")
    i += 1
sol = search.solution
print(f"solution: {{PARAM}} = {{sol.get('x')}} +/- {{sol.get('std_x')}} (k -> {{sol.get('target')}})")
'''

_BODY_MODERATION = '''
from nbeast.core.sweep import sweep_values

# Moderation curve: k vs moderator density (fraction of nominal), 0.1 -> 1.0.
points = []
for i, frac in enumerate(sweep_values(0.1, 1.0, 10)):
    res = runner.run(build(moderator_density=frac), RUNS / f"mod{{i:03d}}")
    if res.keff is None:
        continue
    points.append((frac, float(res.keff), float(res.keff_std or 0.0)))
    print(f"  moderator density = {{frac:.2f}}  ->  k = {{res.keff:.5f}}")
print("points =", points)
'''

_BODY_POISONS = '''
from nbeast.core import poisons

# Equilibrium Xe-135 / Sm-149 worths. FLUX=None uses the saturation (max-worth) limit;
# set a number (n/cm2/s) for a sub-saturation level. For spectrum-consistent worths, pass
# one-group cross sections from poisons.spectrum_averaged_xs() on a clean run (see docs).
FLUX = {flux}
xe_ratio, sm_ratio = poisons.equilibrium_ratios(flux=FLUX)
print(f"equilibrium N_Xe/N_U235 = {{xe_ratio:.3e}}   N_Sm/N_U235 = {{sm_ratio:.3e}}")
res = runner.run(build(), RUNS / "poison_base")
print(f"clean k-effective = {{res.keff:.5f}}")
'''

_BODY_GENERIC = '''

# NOTE: the full {kind!r} analysis is driven by nbeast.core (see docs/api.md); this script
# reproduces the base model + eigenvalue run it builds from. Extend it with the matching
# core module to complete the {kind!r} study.
res = runner.run(build(), RUNS / {kind!r})
print(f"base k-effective = {{res.keff:.5f}} +/- {{res.keff_std or 0.0:.5f}}")
'''


def render_study_script(config: "StudyConfig", *, template: str, params: dict,
                        materials: dict, cross_sections: str | None = None) -> str:
    batches, particles, seed = _quality(config)
    xs_line = (f'os.environ.setdefault("OPENMC_CROSS_SECTIONS", {cross_sections!r})'
               if cross_sections else
               '# os.environ.setdefault("OPENMC_CROSS_SECTIONS", "/path/to/cross_sections.xml")')
    header = _HEADER.format(
        name=config.name or config.kind, kind=config.kind, fname=f"{config.kind}_study.py",
        xs_line=xs_line, template=template, params=params, materials=materials,
        batches=batches, particles=particles, seed=seed)

    p = config.params or {}
    param = p.get("parameter", "")
    coerce = f"int(round(x))" if param in _int_params(template) else "x"
    if config.kind == "keff":
        body = _BODY_KEFF
    elif config.kind == "sweep":
        body = _BODY_SWEEP.format(param=param, lo=p.get("lo", 0.0), hi=p.get("hi", 1.0),
                                  points=int(p.get("points", 7)), coerce=coerce)
    elif config.kind == "search":
        body = _BODY_SEARCH.format(param=param, lo=p.get("lo", 0.0), hi=p.get("hi", 1.0),
                                   target=p.get("target", 1.0),
                                   max_evals=int(p.get("max_evals", 12)), coerce=coerce)
    elif config.kind == "moderation":
        body = _BODY_MODERATION
    elif config.kind == "poisoning":
        level = p.get("level", "saturation")
        flux = "None" if level == "saturation" else f"{float(level):g}"
        body = _BODY_POISONS.format(flux=flux)
    else:
        body = _BODY_GENERIC.format(kind=config.kind)
    return header + body
