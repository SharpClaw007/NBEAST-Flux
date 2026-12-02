# NBEAST guided UI redesign — design

Status: draft for approval · 2026-12-01
Mockups: `.superpowers/brainstorm/83525-1796157671/content/guided-dark.html` (chosen
direction) and `directions-v2.html` (the three options; A is the expert layout).

## 1. Intent

The owner finds the current GUI unprofessional-looking and not intuitive. The cause
is not Python or Qt: the app runs on unstyled Qt defaults, the tree is a wall of
text, parameters sit in a raw two-column table, and the eight analysis tools hide
behind a right-click menu and open as modal dialogs.

The redesign makes NBEAST look like commercial scientific software and makes the
next action obvious to a first-time user (a student in a teaching lab), without
taking the full Model Builder away from experienced users.

## 2. Decisions the owner made

- **Guided workflow is the default mode** (mockup B): numbered steps across the top,
  one form per step beside a large live preview, Back / Next.
- **Dark "control room" visuals are the default theme** (mockup C): Cherenkov navy
  and cyan, bottom run bar with Run, progress and live k-eff.
- **Expert mode is available** (mockup A): the tree-based Model Builder layout, in
  the same theme.
- **All eight analysis tools are integrated into the guided flow**; some added
  complexity is acceptable.
- Approved as shown: a seventh **Analyze** step with a card gallery, each tool
  opening as an in-pane Configure → Run → Result mini-flow.

## 3. Goals, non-goals, anti-goals

**Goals**

1. One app-wide theme (dark default, light variant) covering every window, dialog,
   plot and custom-painted widget.
2. A guided shell with seven steps: Template, Materials, Geometry, Run settings,
   Run, Results, Analyze.
3. The eight analyses (sweep, search, moderation, poisoning, mgxs, depletion,
   excursion, activation) run in-pane from the Analyze step, with no modal dialogs.
4. An expert shell that keeps today's tree workflow, restyled and decluttered.
5. Switching mode never loses or changes project state.

**Non-goals**

- No physics, solver or `nbeast.core` behaviour changes. `nbeast.core` stays Qt-free.
- No move to QML or a web front end. PySide6 Widgets + pyqtgraph stay.
- No new analyses or templates.
- CAD import, Data Library, Report center, Compare and Welcome keep their current
  layout and stay dialogs; they are only themed (see 6.4 for the two exceptions).
- Exported reports (HTML/PDF) and exported figures stay light-on-white.

**Anti-goals** (a failure even if it works)

- Guided mode hiding honesty information: uncertainties, "needs data" states,
  approximation notes and warnings must stay where the number is shown.
- Any analysis result that is lost on closing a view. Studies stay persistent.
- A dark theme where any custom-drawn widget is unreadable (the periodic-table
  dark-mode problem again).
- Weakening or deleting tests to get the suite green. Tests may be migrated to new
  accessors; their assertions stay.
- A locked wizard. Steps are a guide, not a gate (see 5.2).

## 4. Constraints found in the code

- `MainWindow` (`src/nbeast/gui/main_window.py`, 2,321 lines) owns nearly all state.
  About 210 tests across 28 files construct it and reach into it directly:
  `win.set_template`, `win.model_tree`, `win.properties`, `win._on_tree_click`,
  `win.tabs`, `win.study_pane`, `win.batches_spin`, `win.units_combo`, `win.messages`.
  `tests/test_run_stop_buttons.py` asserts the Run / Stop buttons' inline colours.
- Analyses are `QDialog` subclasses opened with `exec()` from `MainWindow._open_*`
  (`sweep_dialog.py`, `moderation_dialog.py`, `poisoning_dialog.py`, `mgxs_dialog.py`,
  `depletion_dialog.py`, `decay_dialog.py`); excursion is a viewport tab
  (`excursion_view.py` + `excursion_controller.py`). Each dialog owns its own worker;
  modal `exec()` is the only thing stopping a second computation or a model edit
  mid-study.
- Study results persist via `StudyStore`, but unevenly: sweep, moderation, depletion
  and decay store their points; mgxs and poisoning store only a summary and scalars.
  No dialog can currently reload a saved result.
- Each study has two forms today: the generic `StudyPane` form built from
  `STUDY_KINDS` fields (saved to `StudyConfig.params`) and the dialog's own controls.
  Only `DecayDialog` reads the saved config. A `search` study simply opens the sweep
  dialog.
- Analysis availability is split: the `STUDY_KINDS` flags, plus
  `MainWindow._analysis_needs_template` for CAD models, plus ad-hoc data / add-on
  checks.
- Enrichment and temperature are template `Parameter`s with `group="Materials"`
  (temperature is global), not per-material properties. `Parameter.group` is only
  Materials or Geometry. `inactive` batches are derived from `batches`, not editable.
- `GeometryView` is a 2D painter (xy and xz). 3D exists only for results.
- There is no Settings dialog; "Settings" is the tree's run-settings group.
- `nbeast.core.studies.STUDY_KINDS` is the registry of study kinds, with
  `eigenvalue_only`, `needs_moderator` and `bare_only` flags. Today unavailable kinds
  are hidden, and incompatible saved studies are pruned with a log line.
- Styling is about 32 inline `setStyleSheet` calls with hard-coded light colours;
  hex colour literals appear in about 20 GUI files, including plot pens and white
  plot backgrounds. `report.py`'s colours belong to the exported report.
  `brand.py` holds the Cherenkov palette but only the logo uses it.
- `docs/gui-redesign.md` records the earlier decision "native macOS polish, not a
  custom theme". This design supersedes that line; update that doc to say so.
- Owner's working rules: targeted tests by default (full suite only on request or an
  unfixable bug); commit and push to `main` after each phase, authored as
  SharpClaw007 with no AI attribution.

## 5. Design

### 5.1 Theme

A new `nbeast/gui/theme.py` is the only place colours, spacing, radii and type sizes
are defined.

- **Tokens**: two palettes, `dark` (default) and `light`, with the same keys
  (background, panel, field, line, text, muted text, accent, on-accent, selection,
  good / warning / danger, plus material colours for fuel / clad / moderator and a
  plot series cycle). The dark values start from mockup C; the accent is
  `brand.CYAN`, the base is `brand.NAVY`.
- **Application**: `theme.apply(app, name)` sets the Fusion style, a `QPalette`, and
  one generated stylesheet. `app.main()` calls it before the window is built.
  Widgets opt into variants with object names or dynamic properties (for example a
  primary button), never with inline colour strings.
- **Plots**: a helper configures every pyqtgraph plot (background, axes, grid, series
  pens) from the tokens. The 3D viewport background follows the theme.
- **Custom-painted widgets** (geometry preview, periodic table cells, excursion
  glow / gauges, CAD preview) read tokens at paint time and repaint on theme change.
- **Switching**: theme choice is under the View menu; it applies live and persists
  in `QSettings`. Default is dark regardless of the OS setting.
- **Icons**: a small bundled SVG set (Lucide, ISC licence, shipped as package data so
  the app stays offline), tinted from the tokens at load. *(Builder's call on the
  exact icons.)*
- **Type**: the system UI font; tabular numerals for all numeric readouts.
- **Enforcement**: a test fails if any file under `nbeast/gui/` other than
  `theme.py`, `brand.py` and `report.py` (export colours, which stay light) contains
  a hex colour literal or a `setStyleSheet` call with a colour.
- **Run / Stop colours**: `tests/test_run_stop_buttons.py` is the one test whose
  assertion changes form. It is rewritten to assert the buttons' semantic roles
  (primary / danger) and that the theme gives those roles the green and red tokens.
- **Exports**: report and figure export render with the light palette regardless of
  the on-screen theme.

### 5.2 Guided shell

The window's central widget becomes a stack of two shells over one shared document:
`GuidedShell` (default) and `ExpertShell`. A Guided / Expert switch sits at the right
of the top bar and under View; the choice persists in `QSettings`.

**Top bar**: logo, project name, template name, mode switch, units.

**Step bar**: Template · Materials · Geometry · Run settings · Run · Results · Analyze.
Each step shows a state: done (tick), current, needs attention (warning), or not yet
available. State is derived from the document every time it changes; nothing new is
stored in the project file.

| Step | Left form | Right preview | Done when |
|---|---|---|---|
| Template | Template cards, examples, Import CAD… | Geometry preview of the highlighted template | A template is chosen |
| Materials | Material pickers per role, then the template's `group="Materials"` parameters (enrichment, temperature) | Geometry preview coloured by material | Every material has data available |
| Geometry | The template's `group="Geometry"` parameters as labelled fields with units | xy + xz slices (the existing `GeometryView`) | The model builds without error |
| Run settings | Quality preset, with batches / particles / seed / power under "Advanced"; inactive shown read-only as derived | What the preset means | Always |
| Run | Run / Stop, plain-language status, warnings | Live convergence monitor | A result exists and is not stale |
| Results | Result fields as a list (2D and 3D variants as a toggle, not separate rows), saved runs, compare | Flux map / spectrum for the chosen field | n/a |
| Analyze | See 5.3 | See 5.3 | n/a |

Rules:

- **Steps are clickable in any order.** Only Results is unavailable until a result
  exists. Analyze is available once the model builds (a sweep does its own runs).
- **Back / Next** at the bottom of the form name the neighbouring step.
- **Every edit goes through the existing `Document`**, so undo / redo, live preview
  and the stale-result badge keep working unchanged.
- **Unavailable material data** shows on the Materials step with a button that opens
  the Data Library at the right category (existing behaviour, new placement).
- **CAD models**: the Template step's Import CAD… opens the existing CAD dialog; the
  Geometry step then shows the CAD summary and material assignment instead of
  parameter fields.
- **Not in scope, although the mockups hint at them**: a pre-run 3D geometry view,
  sub-grouping of geometry parameters ("Lattice" / "Fuel pin"), and derived checks
  such as gap or clad thickness. The "k∞ ≈ … expected" chip shows the template's
  existing hint text where one exists and is absent otherwise; nothing is computed.
- **Fixed-source templates** (shield slab): the Run step and run bar show flux / dose
  wording instead of k-eff, as the app does today.

**Run bar** (bottom, every step, both modes): Run, Stop, progress, batch counter,
k-eff ± σ (or the fixed-source equivalent), and a Messages button that expands the
existing messages strip upward. `⌘R` still runs.

### 5.3 Analyze step

**Gallery.** A grid of eight cards, generated from `STUDY_KINDS` (everything except
`keff`). Each card shows an icon, the label, a one-line plain-language question it
answers, and a status line. Above the grid, "Your studies" lists saved study
instances as chips with their headline result; clicking one reopens it.

Card states:

| State | Shown as | Action |
|---|---|---|
| Ready | "Ready" | Set up → creates a study and opens it |
| Has saved studies | "N saved" | New → / click a chip to reopen |
| Needs data (depletion chain) | amber "Needs chain data" | Download… opens the existing setup |
| Needs add-on (activation) | amber "Needs add-on" | How to install |
| Not applicable to this model (`needs_moderator`, `bare_only`, `eigenvalue_only`) | dimmed, with the reason | "Why?" explains in one sentence |

Availability moves into one function that returns, per kind, a state and a reason.
It combines the `STUDY_KINDS` flags, the CAD exclusion now in
`MainWindow._analysis_needs_template`, and the data / add-on checks. Where it lives
is the builder's call, provided `nbeast.core` stays Qt-free. For a model where no
analysis applies (the shield slab), the gallery shows all cards dimmed under one
sentence explaining that these analyses need an eigenvalue model.

Unavailable kinds are shown with a reason instead of hidden. Pruning of incompatible
saved studies keeps its current behaviour and log message.

**Mini-flow.** Opening a card replaces the gallery with that study: a breadcrumb
("Analyze › Pitch sweep"), three sub-steps (Configure · Run · Result), the study's
form on the left and its plot or table on the right, with Plot / Table and Export on
the preview. "← All analyses" returns to the gallery. The study's own Run button
drives that study; the run bar shows its progress.

**How the dialogs move in-pane.** Each analysis dialog's content is extracted into a
panel widget (`SweepPanel`, `ModerationPanel`, `PoisoningPanel`, `MgxsPanel`,
`DepletionPanel`, `DecayPanel`) exposing a form part and a preview part. The Analyze
step hosts the panel. The existing `QDialog` classes remain as thin wrappers around
the same panel so `MainWindow._open_*` and their tests keep working during the
migration; whether to delete the wrappers at the end is the builder's call.
A `search` study opens the sweep panel with its target-k controls pre-filled from
the study's saved params (today it opens the plain sweep dialog). Excursion hosts the
existing `ExcursionView` as its preview.

**One Configure form per study.** The panel's own controls are the Configure form.
They load from and save to `StudyConfig.params`, so a study reopens as it was
configured; controls that exist only in a dialog today gain a params key. The generic
`StudyPane` form is kept only for kinds whose panel has no controls of its own.

**Reopening restores the full result.** Clicking a saved study shows its Result
sub-step with the plot or table rebuilt from the stored result, not just a summary
line. Each panel gains a "load result" path. Mgxs and poisoning, which store only a
summary today, additionally store what their result view needs (additive, optional
keys in the study's result payload; older projects show the summary and a "Run again
to see the full result" note).

**One computation at a time.** A single arbiter owns "something is running". While a
baseline run or any study runs: every Run control is disabled, model editing is
disabled in both shells, and Stop in the run bar stops whatever is running. The run
bar's Run always means the baseline run; a study is started from its own panel.
`⌘R` runs the open study when a study is open, otherwise the baseline run.

Honesty notes each dialog shows today (caveats, approximations, validation banners)
move with the panel and stay visible in the Result sub-step.

### 5.4 Expert shell

The expert shell is today's three-pane layout, themed, with these changes from
mockup A:

- The tree lists objects (Materials, Geometry, Run settings; studies; results) with
  icons and a short status on the right. Parameter values are no longer repeated as
  tree rows.
- Results that do not exist yet are replaced by one empty-state line instead of 16
  greyed rows.
- The settings pane uses the same grouped parameter form as the guided Geometry and
  Materials steps (one shared `ParameterForm` widget) instead of the
  Property / Value table.
- Selecting a study in the tree shows the same panel the Analyze step uses, in the
  settings pane and viewport. The right-click "Add study" menu stays.
- The run bar replaces the toolbar's Run / Stop buttons; messages collapse into it.

### 5.5 Shared state and widgets

- One `Document`, one `StudyStore`, one `RunController`, one set of heavy views
  (`GeometryView`, `ConvergenceMonitor`, `FluxViewport`, `SpectrumView`,
  `ExcursionView`). The active shell hosts the views; switching mode moves them.
- Switching mode keeps the current selection where it maps (Geometry step ↔ Geometry
  node, an open study ↔ that study's node).
- `MainWindow` keeps the public surface tests and scripts use (`set_template`,
  `set_param`, `start_run`, `load_example`, `studies`, `doc`, `project`,
  `last_result`, `units_combo`, the quality spin boxes). Shell-specific widgets move
  behind the shells.

### 5.6 Tests

- Existing GUI tests keep their assertions. Tests that poke `win.properties` or tree
  value rows are migrated to `win.set_param` / `ParameterForm` accessors in the phase
  that removes those widgets (Phase 4), not before.
- New tests: theme applies in both palettes without error and the colour-literal lint
  passes; step states derive correctly for each template (including CAD and
  fixed-source); mode switch preserves document, selection and results; gallery card
  state for each `STUDY_KINDS` flag; each analysis panel runs and persists its result
  from the Analyze step.
- Screenshots in `docs/screenshots/` and `renders/gui_shell.png` are regenerated at
  the end.

## 6. Approaches considered

### 6.1 How to restyle

| Approach | Trade-off | Outcome |
|---|---|---|
| Theme the Qt Widgets app | Keeps 12k lines of GUI and the tests; ceiling is "very good desktop app" | **Chosen** |
| Rewrite the shell in QML | Smoother visuals; most views rewritten, plots re-hosted | Rejected: cost |
| Web front end over the Python core | Highest ceiling; full rewrite and heavier packaging | Rejected: cost |

### 6.2 Layout

Three mocked-up directions: A refined Model Builder, B guided workflow, C dark
control room. The owner chose **B's flow with C's visuals, and A as expert mode**.

### 6.3 Where the analyses live in the guided flow

| Approach | Trade-off | Outcome |
|---|---|---|
| A seventh Analyze step with a gallery and in-pane mini-flows | One more step; every tool visible with its availability | **Chosen** |
| Ask "what do you want to compute?" at the Run step | Fewer steps; buries the plain k-eff run and mixes two decisions | Rejected |
| A separate Analyses workspace outside the step bar | Keeps six steps; easy to miss, feels like a second app | Rejected |

### 6.4 Assistant's calls (not owner decisions; overrule freely)

- Analyze unlocks when the model builds, not after a baseline run.
- Steps are freely clickable; no locking beyond Results needing a result.
- Dark is the default even when the OS is in light mode; light is one setting away.
- Reports and exported figures stay light.
- Unavailable analyses are shown dimmed with a reason, not hidden.
- Both shells share one `ParameterForm`; the Property / Value table is retired.
- The dialog classes survive as thin wrappers during migration.
- Lucide SVG icons, bundled.
- Reopening a study restores its full result, which means storing more for mgxs and
  poisoning.
- One computation at a time, with model editing locked while it runs.
- The mockups' pre-run 3D view, parameter sub-groups and gap / clad checks are left
  out.
- Two themed-only dialogs get small extra work because they custom-paint: the Data
  Library periodic table and the CAD preview must follow the theme.

## 7. Phasing

Each phase leaves the app working, ends with targeted GUI tests green, and is
committed and pushed to `main`.

1. **Theme.** `theme.py`, tokens, stylesheet, plot helper, custom-painted widgets,
   icons, removal of all inline styles, colour lint test, theme switch. The current
   layout, now dark. Shippable on its own.
2. **Guided shell, steps 1–6.** Shell stack and mode switch, step bar with derived
   states, `ParameterForm`, the six step pages, run bar. Expert shell is the old
   layout unchanged apart from the theme and run bar.
3. **Analyze step.** Gallery, card states, panel extraction for the six dialogs,
   excursion and search hookup, "Your studies".
4. **Expert shell refresh.** Decluttered tree, shared `ParameterForm` and study
   panels in expert mode, test migration off `win.properties`.
5. **Finish.** Welcome screen and remaining dialogs checked in both palettes,
   screenshots regenerated, `docs/gui-redesign.md` and README updated.

## 8. Left to the builder

- Exact token values, spacing scale and stylesheet structure, within the mockups'
  look.
- Internal class layout of the shells and step pages, and how much of `MainWindow`
  to split out along the way.
- The one-line "question" text for each analysis card and each "Why?" explanation,
  written from `STUDY_KINDS` summaries.
- Run-time estimate wording on the Run settings step (omit it if no honest estimate
  is available).
- Whether to remove the dialog wrappers after Phase 4.
