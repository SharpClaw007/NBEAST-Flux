# The `nbeast.core` API

NBEAST is two layers: a **Qt-free engine** (`nbeast.core`) that maps a small domain model
to OpenMC, runs it in an isolated subprocess, reads results, and exports decks; and a thin
PySide6 GUI over it. The GUI is *one* front end — everything it does is available as a
scriptable API, so any study reproduces headlessly or in a pipeline. This page documents
the supported surface.

The public surface is exactly `nbeast.core.__all__`; anything not exported there (or named
with a leading underscore) is internal and may change without notice.

## Quickstart

```python
import os
os.environ["OPENMC_CROSS_SECTIONS"] = "/path/to/cross_sections.xml"   # a bundled/curated library

from nbeast.core import benchmarks, specs
from nbeast.core.runner import Runner

# 1. Build a model — from a validated benchmark…
model = benchmarks.godiva(batches=100, particles=5000, inactive=20, seed=1)

# …or from a template + parameters (what the GUI edits):
model = specs.SPECS["Godiva"].build(
    batches=100, particles=5000, inactive=20, seed=1,
    material="heu_metal_godiva", radius=8.7407,
)

# 2. Attach the standard tally set (flux spectrum + mesh maps + dose + entropy) so the
#    richer readers below have data. The benchmark factories already include a base set.
from nbeast.core import tallies
tallies.add_flux_spectrum(model)
tallies.add_flux_slice_mesh(model)

# 3. Run it in an isolated subprocess (streams per-batch; returns a RunResult).
result = Runner(cross_sections=os.environ["OPENMC_CROSS_SECTIONS"]).run(model, "run_dir")
print(f"k = {result.keff:.5f} ± {result.keff_std:.5f}")
```

`RunResult` fields: `keff`, `keff_std` (both `None` for a fixed-source run), `statepoint`
(path to the OpenMC `.h5`), `cancelled`, `error`.

### Reading richer results

```python
from nbeast.core.results import Results

r = Results(result.statepoint)
print(r.keff)                       # ufloat-style (nominal, std)
spec = r.flux_spectrum()            # Spectrum: energy edges, per-lethargy flux, ±1σ
r.mesh_scores()                     # tally scores present ("flux", "fission", …)
field = r.field_values("flux")      # a mesh field for plotting
```

`Spectrum` and `Diagnostics` (convergence heuristics / warnings) are the other result
value types; every result carries statistical uncertainty.

### Exporting a reproducible deck

```python
from nbeast.core.export import export_deck
from nbeast.core import provenance

meta = provenance.capture(template="Godiva", parameters={"radius": 8.7407}, model=model)
xml, run_py = export_deck(model, "deck_dir", metadata=meta)   # model.xml + run.py + provenance.json
```

## Module map

| Module | Purpose |
|---|---|
| `specs` (`SPECS`, `TemplateSpec`, `Parameter`) | Editable templates → `spec.build(**params, **materials)` |
| `benchmarks` (`REFERENCES`, factories) | Validated reference models + the acceptance-band table |
| `materials` | Material presets, nuclide availability against a library |
| `tallies` | Standard tally sets (flux spectrum, mesh, dose, entropy, power) |
| `runner` (`Runner`, `RunResult`, `BatchUpdate`) | Subprocess execution with per-batch streaming |
| `results` (`Results`, `Spectrum`, `Diagnostics`) | Read a statepoint → values + uncertainty + convergence |
| `sweep` (`sweep_values`, `CriticalitySearch`) | Parameter sweeps and criticality search |
| `poisons` | Equilibrium Xe-135 / Sm-149 worths |
| `mgxs_gen` | Few-group diffusion constants |
| `depletion` | Burnup / depletion configuration |
| `export` | `export_deck` — model.xml + run.py + provenance |
| `provenance` (`RunMetadata`) | Code/data versions, parameters, seed for a run |
| `project` (`Project`, `RunRecord`) | Persistent projects: runs, studies, parameters |
| `compare` (`keff_delta`, `KeffDelta`) | Δk between two runs |
| `data`, `cad`, `tracks` | Data download, CAD→DAGMC, track extraction |

## Reproducing a GUI study as a script

Every persistent study can emit a standalone script (only `nbeast.core`):

```python
from nbeast.core.studies import StudyConfig

cfg = StudyConfig(kind="sweep", name="radius sweep",
                  params={"parameter": "radius", "lo": 8.0, "hi": 9.5, "points": 7},
                  quality={"batches": 100, "particles": 5000, "seed": 1})
script = cfg.to_script(template="Godiva", params={"radius": 8.7407},
                       materials={"material": "heu_metal_godiva"},
                       cross_sections=os.environ["OPENMC_CROSS_SECTIONS"])
open("radius_sweep.py", "w").write(script)          # then: python radius_sweep.py
```

In the GUI this is **right-click a study ▸ Export as script…**. `keff`, `sweep`, `search`,
`moderation`, and `poisoning` emit fully-faithful scripts; the other kinds emit a runnable
base run plus a pointer to the core module that completes the analysis.

## Reproducibility & seeds

Runs are seeded and deterministic — the same config + seed reproduces the same realization
byte-for-byte, which is what makes the validation numbers regenerable. The corollary: two
runs that share a config **and** a seed are *not* independent samples, so their Δk is
round-off, not statistics. Draw a new seed (GUI: 🎲 next to Settings ▸ Seed) for an
independent realization before averaging or comparing. `provenance.capture()` records the
seed with every run.

## Stability

The supported surface is `nbeast.core.__all__`. Within a minor series these names and their
documented behavior are stable; internal helpers (leading underscore, or not in `__all__`)
may change. The validation benchmarks in `benchmarks.REFERENCES` double as regression tests,
so behavioral changes to the physics surface are caught by CI.
