<div align="center">

<img src="renders/nbeast_banner.png" alt="NBEAST — neutron-flux Monte Carlo on OpenMC" width="720" />

### Neutron-flux Monte Carlo simulation, made approachable.

An offline, open-source desktop GUI for neutron-transport Monte Carlo, built on
[OpenMC](https://openmc.org). Build a reactor model with a few clicks, watch criticality
converge live, and explore flux, fission, spectra, and neutron tracks — simple enough for
students, deep enough for experts. *(NBEAST is not an acronym.)*

[![CI](https://github.com/SharpClaw007/NBEAST-Flux/actions/workflows/ci.yml/badge.svg)](https://github.com/SharpClaw007/NBEAST-Flux/actions/workflows/ci.yml)
[![Python](https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![OpenMC](https://img.shields.io/badge/OpenMC-0.15-1f6feb)](https://openmc.org/)
[![PySide6](https://img.shields.io/badge/PySide6-Qt-41CD52?logo=qt&logoColor=white)](https://doc.qt.io/qtforpython/)
[![PyVista](https://img.shields.io/badge/3D-PyVista%20%2F%20VTK-e8772e)](https://pyvista.org/)
[![Apple Silicon](https://img.shields.io/badge/Apple%20Silicon-native%20arm64%20%C2%B7%20no%20Rosetta-000000?logo=apple&logoColor=white)](#native-on-apple-silicon)
[![Platforms](https://img.shields.io/badge/macOS%20%7C%20Linux-native-555555)](#getting-started)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

<br />

<img src="docs/screenshots/shell.png" alt="NBEAST in guided mode: numbered steps across the top, the Geometry step's form on the left, the live geometry preview on the right, and the run bar along the bottom" width="100%" />

</div>

---

## Overview

Neutron-transport Monte Carlo is powerful but usually means hand-writing input decks and
running a CLI. NBEAST puts a real desktop GUI on top of OpenMC, built like commercial
scientific software. It opens in a **guided** flow: numbered steps across the top take you
from Template → Materials → Geometry → Run settings → Run → Results → Analyze, with one
short form per step beside a large **live preview** that redraws as you edit, and a run bar
(Run, progress, live k-effective, a results-freshness badge) along the bottom of every view.
Results — spatial flux and fission maps, the energy spectrum, and energy-colored neutron
tracks — open on the Results step, and the Report Center produces a report plus the exact,
reproducible OpenMC input deck. **Expert mode** (one click in the top bar, or View ▸ Mode)
is the full COMSOL-style **Model Builder** — Model → Studies → Results tree, settings pane,
tabbed viewports — on the same project; switching never changes the model.

Analyses aren't one-shot dialogs: they're **persistent Studies** saved with the project, so a
parameter sweep or criticality search survives close/reopen with its results. The **Analyze**
step is a gallery of the eight analyses — each says whether it applies to your model and why
— and a study opens right there, with its settings beside its plot or table. Edits are
**undoable**, a status badge always tells you whether the on-screen results match the current
configuration, and every error message is selectable and copyable.

It ships fully offline: the installer bundles Python, OpenMC, the GUI, and a curated
cross-section library, so there's nothing to set up and no internet needed to run a simulation.

**How it compares.** The official [openmc-plotter](https://github.com/openmc-dev/plotter) is a
viewer (visualization of an existing model, no model building or run control);
[ERSN-OpenMC](https://doi.org/10.1016/j.jrras.2015.12.002) and its successor
[ERSN-OpenMC-Py](https://doi.org/10.1016/j.cpc.2024.109121) are input-deck preparation GUIs;
Jupyter + the OpenMC Python API (e.g. the
[neutronics-workshop](https://github.com/fusion-energy/neutronics_workshop)) is the scriptable
incumbent for teaching but assumes a working environment and offers no live monitoring or
persistent studies. Polished workbenches exist for the license-gated codes (SCALE/Fulcrum,
MCNP/VisEd, NEAMS Workbench). NBEAST's position: **workbench-grade, end-to-end, and
offline-packaged, on a fully open-source engine.**

It also runs **natively on Apple Silicon** — transport is dispatched to a native arm64 OpenMC
(≈2× faster than the emulated build), and an optional **CAD geometry** add-on imports real
**STEP** and **STL** models and runs neutron transport on them, powered by a from-scratch
native arm64 DAGMC/MOAB toolchain that fills a gap upstream packaging doesn't currently cover. See
[Native on Apple Silicon](#native-on-apple-silicon).

## Features

**Workspace & workflow**

- **Guided and Expert modes** — the default guided shell walks through seven numbered steps
  (each shows done / needs-attention state; Results and Analyze unlock when they make sense),
  and Expert mode is the COMSOL-style Model Builder tree (Model → Studies → Results) with a
  settings pane and tabbed viewports. Both share the run bar (Run / Stop, progress, live
  k-eff, freshness badge) and a collapsible **Messages** log (⌘L). Native macOS menus and shortcuts
  (⌘R run, ⌘. stop, ⌘Z/⇧⌘Z undo/redo, ⌘S save, ⌘1–4 viewports).
- **Live geometry preview** — the model is drawn (material-colored slices with a legend, plus
  honest reflective/∞ boundary notes) **before any run**, and redraws as you edit parameters or
  swap materials — no run needed to see what you built.
- **Result freshness at a glance** — a status badge next to Run always shows whether the
  displayed results match the current model: *Not simulated · Simulating… · Results current ·
  Config changed — re-run · Viewing saved run*. Changing the template or geometry clears the stale
  visuals + console automatically, so results on screen are always honestly tied to their config.
- **Persistent Studies** — analyses (k-effective, sweep, criticality search, moderation curve,
  poisoning, multigroup, depletion) are saved **Study objects** in the project, not one-shot
  dialogs: add/rename/duplicate/delete them in the tree, and their configs + last results survive
  close/reopen.
- **Undo / redo everywhere** — every parameter and material edit is undoable (spin-drags coalesce
  to a single step); undo restores "Results current" if you land back on the run's config.
- **Welcome screen** — launch into recent projects, a template gallery with live geometry
  thumbnails, and one-click examples (opt-out toggle).
- **Report Center** — pick sections (model, studies, diagnostics, provenance, validation) and
  generate a self-contained HTML report plus the reproducible OpenMC deck + PDF.
- **Copyable everything** — error messages, run logs, and status text are all selectable and
  copyable (⌘C / right-click), so a stack trace is never trapped on screen.

**Modeling & physics**

- **Templated geometry** — pin cell, N×N fuel assembly, and bare sphere (Godiva), each
  defined by a handful of editable parameters with live values in the model tree.
- **Live criticality** — k-effective streams in per batch on a convergence plot as the
  simulation runs; **Stop** cancels cleanly.
- **Flux & fission maps** — 2-D slices of **scalar flux** and **fission rate**, rendered in
  an interactive 3-D viewport; switch fields in the Results panel.
- **Energy spectrum** — flux per unit lethargy vs energy, showing the thermal, slowing-down,
  and fast regions at a glance.
- **Neutron tracks** — sampled particle paths in 3-D, **colored by energy** so you can watch
  neutrons born fast and slow down.
- **CAD geometry** *(Apple-Silicon add-on)* — import a **STEP** or **STL** model, assign a
  material to each solid (curated presets *or* any downloaded library material), and run
  criticality on it — k-eff, spectrum, and a spatial flux map, all native arm64. STEP is meshed
  to a watertight DAGMC volume; STL is already faceted, so it runs as-is with exact geometry.
  [More ↓](#cad-geometry--optional-apple-silicon-add-on)
- **Publication-style flux renders** — a 3-D **volume render** of the scalar-flux field with a
  log color scale, graded opacity (transparent low flux → glowing core), and a translucent
  geometry overlay — the "science-paper" look, for templates and CAD alike.
- **Editable parameters** — enrichment, pitch, radii, pins-per-side; what the tree shows is
  exactly what runs.
- **Swappable materials** — each material slot (fuel, cladding, moderator) is a **searchable
  dropdown** over a reactor-materials catalog (UO₂, MOX, U metal, steels, graphite, sodium, B₄C,
  light/heavy water…). Materials runnable with the offline data are usable immediately; the rest are
  flagged *needs data* and point you to the downloader.
- **Report & deck export** — a PDF/PNG report (k-eff, parameters, plots) plus CSV and the
  reproducible **OpenMC input deck** that produced it.
- **Projects & run history** — save your work to a project; every run is **archived and persists
  across sessions**, ready to reload into the viewports, compare, or remove.
- **Run-to-run comparison** — diff two runs side by side: **Δk with its combined uncertainty**
  (so you can tell a real reactivity effect from Monte Carlo noise), a parameter diff, and the two
  spectra overlaid.
- **Parameter sweeps & criticality search** — vary one parameter over a range and watch k respond,
  or **search for the value that makes the model critical** (enrichment-to-critical,
  radius-to-critical) — the calculator-to-instrument bridge.
- **Raw data export** — mesh-tally arrays **with uncertainties** to NumPy (`.npz`), CSV, or HDF5,
  for downstream analysis.
- **Fixed-source / shielding mode** — a water shield slab with a neutron beam; watch **flux and
  dose rate** attenuate through the shield (no k-eff — the door to shielding/dose/detector work).
- **Richer tallies** — reaction-rate maps (absorption, ν-fission), a **heating** (energy-deposition)
  map, and a **flux-to-dose-rate** map (ICRP coefficients), all in the Results panel.
- **Temperature / Doppler control** — set the temperature and watch reactivity respond; sweep it for
  the **temperature reactivity coefficient** (cross sections interpolated to the bundled data grid).
- **Multigroup cross sections** — collapse a run into a **complete few-group diffusion set**
  (CASMO-2/4/8/16: total, transport, absorption, fission, ν-fission, χ, the diffusion
  coefficient, and the P0 ν-scatter matrix), exportable to CSV/HDF5. Validated: a two-group
  infinite-medium solve of the exported constants reproduces the Monte Carlo k∞ to ~1%.
- **Depletion / burnup** *(optional add-on)* — track **k-effective vs burnup** as fuel depletes;
  needs a downloadable depletion chain + library (guided setup), so it stays out of the core bundle.
- **Run quality presets** — pick **Quick / Standard / High** to set batches and particles for you,
  or edit them (plus the RNG seed) directly in the Settings group. **Validated examples** (Godiva ≈
  1.0, pin cell, assembly) are one click away from the Examples menu or the welcome screen.
- **Fully offline** — bundled cross-section data; no Python, conda, or network required.

## Validation

NBEAST's models are checked against published and textbook values — most importantly,
it reproduces the **Godiva** criticality benchmark (ICSBEP HEU-MET-FAST-001) **exactly
within uncertainty** (k = 1.00000 ± 0.00044 vs the published 1.0000 ± 0.0010). The fuel
**Doppler coefficient** (−3.59 pcm/K), pin-cell and assembly k∞, neutron spectra, water
shielding, and few-group constants all come out physically correct. See
[`docs/validation.md`](docs/validation.md) for the full table, method, and scope.

## Screenshots

<table>
  <tr>
    <td width="50%">
      <img src="docs/screenshots/welcome.png" alt="Welcome screen with recent projects, a template gallery, and examples" /><br />
      <sub><b>Welcome screen</b> — recent projects, a template gallery with live thumbnails, examples.</sub>
    </td>
    <td width="50%">
      <img src="docs/screenshots/studies.png" alt="A persistent parameter-sweep study selected in the Model Builder tree with its config pane" /><br />
      <sub><b>Persistent Studies</b> — a saved sweep study with its config pane, ready to run or reload.</sub>
    </td>
  </tr>
  <tr>
    <td width="50%">
      <img src="docs/screenshots/guided-analyze.png" alt="The guided Analyze step: a gallery of eight analysis cards with their status, under a saved sweep study shown as a chip" /><br />
      <sub><b>Analyze step</b> — every analysis as a card: ready, saved, needs data, or not for this model (with why).</sub>
    </td>
    <td width="50%">
      <img src="docs/screenshots/guided-analyze-sweep.png" alt="A parameter sweep open in the Analyze step: its settings on the left and k-effective versus lattice pitch on the right" /><br />
      <sub><b>A study, in-pane</b> — Configure · Run · Result, the sweep's settings beside its k-effective curve.</sub>
    </td>
  </tr>
  <tr>
    <td width="50%">
      <img src="docs/screenshots/convergence.png" alt="Live k-effective convergence and Shannon entropy plots" /><br />
      <sub><b>Live convergence</b> — k-effective per batch plus fission-source entropy, settling in.</sub>
    </td>
    <td width="50%">
      <img src="docs/screenshots/guided-results.png" alt="The guided Results step: a list of fields to map beside the neutron flux energy spectrum per unit lethargy" /><br />
      <sub><b>Results step</b> — pick a field to map; here the flux per lethargy vs energy: thermal, slowing-down, fast regions.</sub>
    </td>
  </tr>
  <tr>
    <td width="50%">
      <img src="docs/screenshots/cad-stl.png" alt="CAD import dialog assigning materials to STL solids with a watertightness warning" /><br />
      <sub><b>CAD / STL import</b> — per-solid materials (presets or library), with a watertightness check + one-click repair.</sub>
    </td>
    <td width="50%">
      <img src="docs/screenshots/data-library.png" alt="Data Library window with a searchable material catalog and periodic table" /><br />
      <sub><b>Data Library</b> — searchable materials + a full periodic table, with per-item downloads.</sub>
    </td>
  </tr>
</table>

> Screenshots use the built-in benchmark models (Godiva, a PWR pin cell, a 7×7 assembly)
> with ENDF/B-VIII.0 cross-section data. See [`renders/`](renders/) for publication-style
> 3-D flux volume renders.

## Native on Apple Silicon

NBEAST runs **natively on Apple Silicon (arm64), with no Rosetta** — closing a real gap in
current upstream packaging (upstreaming the recipes is on the roadmap; see PLAN.md).
Continuous-energy neutron transport on M-series Macs is
already nice; the harder win is **CAD geometry**, which in OpenMC requires **DAGMC**, which
requires **MOAB** — and *none* of that chain has a usable macOS-arm64 build upstream (the
conda-forge work has been stalled for a long time). So NBEAST builds the whole thing from source,
bottom-up:

| Component | What we built | Why it was needed |
|-----------|---------------|--------------|
| **OpenMC** | native arm64 compile from the feedstock recipe | conda-forge ships no `osx-arm64` OpenMC — the alternative is running under Rosetta |
| **MOAB + pymoab** | a self-contained arm64 wheel (scikit-build-core from git) | the release-tarball build is broken; no conda-forge arm64 `pymoab` exists |
| **DAGMC** | `dagmc 3.2.4` built for `osx-arm64` (conda-build) | no arm64 variant upstream; needed compiler-pin and Eigen 3.x fixes |
| **DAGMC-enabled OpenMC** | OpenMC's `dagmc` variant rebuilt on the above | the full CAD path, end to end, as Mach-O arm64 |

The result is the complete chain — **MOAB → DAGMC → DAGMC-OpenMC** — running as native arm64, so
CAD geometry → criticality works at full speed on Apple Silicon. Runs use **all** of the chip's
performance + efficiency cores via OpenMP by default. The recipes live under
[`packaging/moab-arm64/`](packaging/moab-arm64/), [`packaging/dagmc-arm64/`](packaging/dagmc-arm64/),
and [`packaging/openmc-arm64/`](packaging/openmc-arm64/).

**Native transport, even from the emulated app.** The app bundle is x86_64 (some GUI
dependencies still lack arm64 wheels), which means running its OpenMC under Rosetta — about **2×
slower** than native (benchmarked: a Godiva run at 2.0 s vs 1.0 s, identical k). So when NBEAST
detects it is emulated, it **transparently dispatches each simulation to the native arm64 OpenMC**
(the one built above) — ~2× faster runs, no configuration. It's fail-closed: the transport worker
is launched by file path with a hardened, arch-clean environment (no x86 `DYLD`/`PYTHONPATH`
leakage), guarded by a capability probe, and falls back to the in-app build if anything is off
(`NBEAST_DISABLE_NATIVE=1` forces it off). The model in / statepoint out crosses the boundary
byte-identically, and reports record which build actually ran.

## CAD geometry — optional Apple-Silicon add-on

Beyond the built-in templates, NBEAST can import a real CAD model and run neutron transport on it
directly:

- **STEP _and_ STL import** — load a `.step`/`.stp` assembly or a `.stl` mesh; NBEAST finds the
  solids (STEP solids, or an STL's connected components) and lets you assign a material to each.
- **Any material, not just presets** — assign each solid a curated preset (HEU, UO₂, water,
  zircaloy) **or any material you've downloaded** in the Data Library (steels, absorbers, graphite,
  …), expanded to explicit nuclides + S(α,β) against your active cross sections.
- **STEP meshing / direct STL** — [`cad_to_dagmc`](https://github.com/fusion-energy/cad_to_dagmc)
  (CadQuery + gmsh) tessellates STEP solids into a watertight **DAGMC `.h5m`**; STL is *already*
  faceted, so its exact triangles go straight to DAGMC with no remeshing.
- **Watertightness check + repair** — a leaky mesh leaks neutrons in DAGMC (wrong answer), so NBEAST
  flags non-watertight STL and offers **one-click repair** (weld vertices, fill holes, fix normals),
  then re-checks and reports the honest result.
- **3-D preview** — render the imported solids colored by material before you commit to a run.
- **Results** — k-effective, the flux **energy spectrum**, a **spatial flux map**, and a
  publication-style **3-D flux volume render** with the geometry overlaid.

<div align="center">
<img src="renders/cad_flux_volume.png" alt="Publication-style 3-D flux volume render of an imported CAD HEU sphere — log-scaled scalar flux glowing from the core" width="62%" /><br />
<sub><b>CAD flux volume render</b> — an imported HEU sphere (k ≈ 0.99), scalar flux on a log color
scale with a graded opacity transfer function.</sub>
</div>

Because the CAD toolchain needs two NumPy-incompatible conda environments, it ships as an
**optional add-on** (Apple Silicon only) rather than in the base installer. Install it from inside
the app — **File ▸ Set up CAD geometry support…** (off-thread, with a live log) — or on the command
line via [`packaging/cad-support/setup_cad_support.sh`](packaging/cad-support/). When the add-on is
present, the CAD import action appears automatically in the File menu.

## Tech stack

| Layer        | Technology                                                                 |
|--------------|----------------------------------------------------------------------------|
| Engine       | [OpenMC](https://openmc.org) — continuous-energy neutron Monte Carlo       |
| Language     | [Python](https://www.python.org/)                                          |
| GUI          | [PySide6](https://doc.qt.io/qtforpython/) (Qt)                             |
| 3-D viewport | [PyVista](https://pyvista.org/) / [VTK](https://vtk.org/)                  |
| Plots        | [pyqtgraph](https://www.pyqtgraph.org/) (live) + [matplotlib](https://matplotlib.org/) (report) |
| Packaging    | [conda](https://conda.org/) + [constructor](https://github.com/conda/constructor) (offline installer) |
| CAD geometry | [DAGMC](https://svalinn.github.io/DAGMC/) / [MOAB](https://sigma.mcs.anl.gov/moab-library/) + [cad_to_dagmc](https://github.com/fusion-energy/cad_to_dagmc) (CadQuery + gmsh) — built native arm64 |
| Nuclear data | [ENDF/B-VIII.0](https://www.nndc.bnl.gov/endf/) (+ ENDF/B-7.1 S(α,β))       |

## Project structure

```
NBEAST-Flux/
├── src/nbeast/
│   ├── core/            # Qt-free engine: materials, templates, runner, results, tallies, export, tracks, cad, data
│   └── gui/             # PySide6 app: main window, 3-D viewport, monitor, spectrum, report, cad import/setup, data manager
├── tests/               # benchmark (Godiva/pin/assembly) + headless GUI regression tests
├── packaging/           # constructor installer + native arm64 builds (openmc / moab / dagmc) + CAD add-on channel
├── renders/             # publication-style flux renders (showcase images)
├── spikes/              # Phase-0 prototypes and the curated-data fetch script
├── docs/                # screenshots and notes
├── environment.yml      # pinned dev environment
└── PLAN.md              # roadmap and decisions
```

## Getting started

### Install (end users)

Download the installer for your platform, run it, and launch — everything is bundled.

| Platform           | Installer                          |
|--------------------|------------------------------------|
| macOS (Apple Silicon) | `NBEAST-<version>-MacOSX-arm64.sh`  |
| Linux (x86-64)     | `NBEAST-<version>-Linux-x86_64.sh`  |

```sh
bash NBEAST-<version>-MacOSX-arm64.sh -b -p ~/nbeast
~/nbeast/bin/nbeast
```

> **CAD geometry** is an optional, Apple-Silicon-only add-on (it needs the native DAGMC
> toolchain). Install it from inside the app — **File ▸ Set up CAD geometry support…** — once
> NBEAST is running. The base installer stays lean; the add-on is fetched on demand.

### From source (development)

| Requirement | Version | Notes                                                |
|-------------|---------|------------------------------------------------------|
| conda       | any     | Miniforge recommended                                |
| OpenMC      | 0.15.3  | from conda-forge; Apple Silicon uses `osx-64`/Rosetta or the native build in `packaging/openmc-arm64/` |

```sh
# Apple Silicon: prefix with CONDA_SUBDIR=osx-64
conda env create -f environment.yml
conda activate nbeast
pip install -e .

python spikes/fetch_data.py data
export OPENMC_CROSS_SECTIONS="$PWD/data/cross_sections.xml"

pytest          # regression tests
./launch.sh     # run the app from source (terminal stays open for logs)
```

**Prefer to double-click?** Build a thin macOS app bundle that launches NBEAST from
your conda env with no Terminal window:

```sh
./packaging/make_macos_app.sh      # creates ./NBEAST.app (icon from the flux render)
```

Then drag `NBEAST.app` to `/Applications` or the Dock, or launch it from Spotlight
(⌘-Space → "NBEAST"). It's a launcher, not a standalone bundle — re-run the script if
you move the repo or recreate the env. (First open may need right-click → Open, since
it's unsigned.)

Building standalone installers and cutting releases: see [`packaging/RELEASE.md`](packaging/RELEASE.md).

## Limitations

- **No Windows build** — macOS and Linux only (the core is portable Python; a Windows
  installer has simply not been built or tested).
- **CAD geometry is macOS-arm64-only** — the DAGMC/MOAB add-on chain is currently built
  natively for Apple Silicon only; template-based physics works everywhere.
- Some published-benchmark regression tests (Jezebel, LEU-COMP-THERM-001, Mosteller) need
  nuclides beyond the bundled starter library, so they skip unless the extra data is present.

## Contributing

Contributions are welcome — bug reports, validated benchmark cases, docs, and code.
See [CONTRIBUTING.md](CONTRIBUTING.md) for the development setup, the test workflow,
and the benchmark contract that keeps results trustworthy.

## Citing NBEAST

If you use NBEAST in academic work, please cite it. Citation metadata is in
[`CITATION.cff`](CITATION.cff) (GitHub renders a “Cite this repository” button from
it). A [JOSS](https://joss.theoj.org/) paper and an archival
[Zenodo](https://zenodo.org/) DOI are in preparation; once published, cite those.

Until then, please also cite the engine NBEAST is built on — OpenMC
[@Romano2015 / Romano et al., *Ann. Nucl. Energy* **82** (2015) 90–97].

## Acknowledgements

- [**OpenMC**](https://openmc.org) — the Monte Carlo transport engine NBEAST is built on.
- [**ENDF/B**](https://www.nndc.bnl.gov/endf/) nuclear data (NNDC, Brookhaven National Laboratory).
  The bundled library's attribution and terms ship as `NOTICE` beside the data (source:
  [`packaging/DATA_NOTICE`](packaging/DATA_NOTICE)).
- [**conda-forge**](https://conda-forge.org/) — the packages and toolchain behind the offline installer.

## License

**MIT.** Copyright © 2026. Free to use, modify, and distribute — see [LICENSE](LICENSE) for the full text.
