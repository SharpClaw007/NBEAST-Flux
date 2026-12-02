# UI Redesign Phase 2 — Guided Shell Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Make a guided, step-by-step shell the default way to use NBEAST (Template → Materials → Geometry → Run settings → Run → Results), with an always-visible run bar and a Guided / Expert switch that never loses state.

**Architecture:** `MainWindow` keeps owning all state, the document, the controllers and the five heavy views. Its central widget becomes a frame: a two-page shell stack (guided | expert) over the messages strip and a run bar. The expert shell is today's three-pane splitter, untouched. The guided shell is new: a step bar, a stack of step pages on the left, a preview on the right. The five views stay inside the one existing `win.tabs` `QTabWidget`; that widget is moved between the shells and its tab bar is hidden in guided mode, so every existing `self.tabs.setCurrentWidget(...)` call and every test that reaches `win.tabs` keeps working in both modes. Step states are derived by a pure function from a snapshot of the window.

**Tech Stack:** Python 3.12, PySide6 6.11 (Qt Widgets, Fusion + generated QSS from `nbeast/gui/theme.py`), pyqtgraph, pytest (offscreen).

**Spec:** `docs/superpowers/specs/2026-12-01-guided-ui-redesign-design.md` — this plan implements §5.2 (steps 1–6 and the run bar), the parts of §5.5 about shared state, and §7 item 2. §5.3 (Analyze) is Phase 3; §5.4 (expert refresh) is Phase 4.

## Global Constraints

- `nbeast.core` is not touched and stays Qt-free.
- No hex colour literal and no colour in `setStyleSheet` outside `theme.py` (`tests/test_theme_lint.py` enforces it). New QSS rules go in `theme.py`'s sheet template; widgets opt in with `theme.set_role` / `theme.set_prop`.
- Every model edit goes through `Document` (`doc.edit_param`, `doc.edit_material`, `MainWindow.set_template`), so undo / redo, live preview and the stale badge keep working.
- `MainWindow` keeps its public surface and the attributes tests reach: `set_template`, `set_param`, `start_run`, `stop_run`, `load_example`, `studies`, `doc`, `project`, `last_result`, `units_combo`, `quality_combo`, `batches_spin`, `particles_spin`, `seed_spin`, `model_tree`, `properties`, `tabs`, `study_pane`, `messages`, `run_action`, `stop_action`, `run_button`, `stop_button`, `_fresh_badge`, `_settings_stack`, `_on_tree_click`, `statusBar()`.
- Existing tests keep their assertions. No existing test is edited in this phase; if one fails, the code is wrong.
- Guided mode must not hide honesty information: missing-data states, the stale badge, the fixed-source note and warnings stay visible where the user is.
- Steps are a guide, not a gate: every step is clickable except Results without a result and Analyze when the model does not build.
- Not in scope (spec §5.2): pre-run 3D view, parameter sub-groups, gap / clad checks, a run-time estimate, the one-computation arbiter and edit lock (Phase 3), any change to the expert tree or the Property / Value table (Phase 4).
- Test command, from the repo root:
  `export PATH=$HOME/miniforge3/envs/nbeast/bin:$PATH QT_QPA_PLATFORM=offscreen OPENMC_CROSS_SECTIONS=$PWD/data/cross_sections.xml; python -m pytest <files> -q`
  Targeted files only; the full suite is run on the owner's request.
- Commits: author and committer `SharpClaw007 <juanquiviri@gmail.com>`, no `Co-Authored-By` or other AI trailer. Work on `main`.

## Decisions this plan makes (owner may overrule)

1. **Analyze step in Phase 2 is an interim page.** The step bar shows all seven steps. Analyze lists the project's saved studies and offers "Open in Expert mode", which switches mode and selects that study. The gallery replaces it in Phase 3.
2. **Clicking a template card selects it.** The spec's "preview of the highlighted template" becomes "preview of the chosen template"; there is no separate hover preview.
3. **The messages strip starts collapsed.** The run bar's Messages button shows an unread count, turns amber on a warning, and the strip opens by itself on an error.
4. **The status bar stays** under the run bar (nine tests read it). It duplicates some run-bar text until Phase 4.
5. **In guided mode the toolbar's template dropdown is replaced by a plain label**; the Template step is where it is changed. Expert mode keeps the dropdown.
6. **Launch override:** `NBEAST_UI_MODE=guided|expert` forces the mode for one launch without saving it. It exists so the existing GUI tests can be run under both modes.

## Review Focus

1. **Switching mode while a run is in progress.** The views move between shells mid-run; the run must continue and the convergence plot and run bar keep updating. (Task 7 test `test_mode_switch_during_run_keeps_updating`.)
2. **Undo / redo with a guided form open.** The field must show the restored value and must not push a new undo command while being updated. (Task 3 test `test_set_value_does_not_emit`, Task 5 test `test_undo_updates_field_without_new_command`.)
3. **A template with no geometry parameters, and the CAD template.** The Geometry step must say what is fixed or show the CAD summary, never an empty panel. (Task 5 test `test_every_template_renders_every_page`.)
4. **A selected material whose data is not installed.** The Materials step must flag it and the Run step must say why Run will refuse, not only the status bar. (Task 1 test `test_missing_material_flags_materials_step`, Task 6 test `test_run_page_explains_blocked_run`.)
5. **Results disappearing under the user.** An undo or edit that makes results stale while the Results step is open must move the user to Run with the reason shown, not leave an empty Results page. (Task 7 test `test_results_step_leaves_when_results_clear`.)

## File Structure

| File | Responsibility |
|---|---|
| `src/nbeast/gui/steps.py` (new) | Step keys, labels, `Snapshot`, `StepState`, `derive_states`. No Qt widgets. |
| `src/nbeast/gui/run_bar.py` (new) | `RunBar`: Run / Stop, progress, batch counter, k-eff readout, freshness badge, Messages button. |
| `src/nbeast/gui/parameter_form.py` (new) | `ParameterForm`: labelled, unit-aware editors for a list of `specs.Parameter`. Shared with expert mode in Phase 4. |
| `src/nbeast/gui/step_bar.py` (new) | `StepBar`: the seven step buttons with state. |
| `src/nbeast/gui/step_pages.py` (new) | `StepPage` base, `TemplatePage`, `MaterialsPage`, `GeometryPage`, `CadSummary`. |
| `src/nbeast/gui/step_pages_run.py` (new) | `SettingsPage` (+ its preview), `RunPage`, `ResultsPage`, `AnalyzeInterimPage`. |
| `src/nbeast/gui/guided_shell.py` (new) | `GuidedShell`: step bar + page stack + preview stack + Back / Next + view↔step sync. |
| `src/nbeast/gui/main_window.py` | Frame layout, `stateChanged`, `step_snapshot`, `set_mode`, toolbar top bar, run-bar wiring. |
| `src/nbeast/gui/messages.py` | `logged` signal, `set_embedded`. |
| `src/nbeast/gui/theme.py` | QSS for roles `step`, `card` (button), `segment`; `set_prop`. |
| `scripts/gui_screenshots.py` | `--mode`, one shot per guided step. |

---

### Task 1: Step states

**Files:**
- Create: `src/nbeast/gui/steps.py`
- Modify: `src/nbeast/gui/main_window.py`
- Test: `tests/test_steps.py`

**Interfaces:**
- Produces, in `steps.py`:
  - `STEPS: tuple[tuple[str, str], ...]` = `(("template","Template"), ("materials","Materials"), ("geometry","Geometry"), ("settings","Run settings"), ("run","Run"), ("results","Results"), ("analyze","Analyze"))`
  - `@dataclass(frozen=True) class Snapshot`: `is_cad: bool`, `cad_imported: bool`, `missing_materials: tuple[str, ...]` (labels), `build_error: str | None`, `freshness: str` (a `MainWindow._FRESHNESS` key), `has_result: bool`
  - `@dataclass(frozen=True) class StepState`: `key: str`, `label: str`, `status: str` (`"done" | "attention" | "todo" | "unavailable"`), `reason: str` (tooltip sentence; empty when there is nothing to say)
  - `derive_states(s: Snapshot) -> dict[str, StepState]` (keys in `STEPS` order)
  - `neighbours(key: str) -> tuple[str | None, str | None]` (previous, next)
- Produces, on `MainWindow`:
  - `stateChanged = Signal()` — emitted at the end of `_refresh_tree`, `_set_freshness`, `_clear_results`, `_load_results`, `_on_cad_completed` and `set_active_library`
  - `step_snapshot(self) -> steps.Snapshot`
  - `_build_error(self) -> str | None` — `None` when `_build_model()` succeeds; the exception text otherwise; for CAD, `None` when `_cad["step"]` is set, else `"Import a CAD file to define the geometry."`. Cached on `_current_signature()` so repeated calls do not rebuild.

Derivation rules (the whole algorithm):

| Step | done | attention | todo | unavailable |
|---|---|---|---|---|
| template | always | — | — | — |
| materials | no missing materials (CAD: `cad_imported`) | missing: reason `"Needs cross-section data: A, B"`; CAD not imported: `"Import a CAD file to assign materials."` | — | — |
| geometry | `build_error is None` | otherwise, reason = `build_error` | — | — |
| settings | always | — | — | — |
| run | `freshness == "fresh"` | `freshness == "stale"`, reason `"The model changed since the last run."` | otherwise | — |
| results | — | — | `has_result` | otherwise, reason `"Run the simulation to see results."` |
| analyze | — | — | `build_error is None` | otherwise, reason `"Fix the model on the Geometry step first."` |

- [ ] **Step 1: Write the failing tests** in `tests/test_steps.py`

```python
from nbeast.gui import steps

OK = steps.Snapshot(is_cad=False, cad_imported=False, missing_materials=(),
                    build_error=None, freshness="none", has_result=False)

def status(snap):
    return {k: v.status for k, v in steps.derive_states(snap).items()}

def test_fresh_model_before_any_run():
    assert status(OK) == {"template": "done", "materials": "done", "geometry": "done",
                          "settings": "done", "run": "todo", "results": "unavailable",
                          "analyze": "todo"}

def test_missing_material_flags_materials_step():
    st = steps.derive_states(replace(OK, missing_materials=("UO2", "Water")))
    assert st["materials"].status == "attention"
    assert "UO2, Water" in st["materials"].reason

def test_build_error_flags_geometry_and_locks_analyze():
    st = steps.derive_states(replace(OK, build_error="pitch too small"))
    assert st["geometry"].status == "attention" and st["geometry"].reason == "pitch too small"
    assert st["analyze"].status == "unavailable"

@pytest.mark.parametrize("fresh,run", [("fresh", "done"), ("stale", "attention"),
                                       ("running", "todo"), ("saved", "todo"), ("none", "todo")])
def test_run_step_follows_freshness(fresh, run):
    assert status(replace(OK, freshness=fresh))["run"] == run

def test_results_available_only_with_a_result():
    assert status(replace(OK, has_result=True))["results"] == "todo"

def test_cad_without_import_needs_attention():
    st = status(replace(OK, is_cad=True, build_error="Import a CAD file to define the geometry."))
    assert st["materials"] == "attention" and st["geometry"] == "attention"

def test_neighbours():
    assert steps.neighbours("template") == (None, "materials")
    assert steps.neighbours("analyze") == ("results", None)
```

And against the real window (same file; `qapp` fixture as in `tests/test_theme.py`):

```python
@pytest.mark.parametrize("template", list(specs.SPECS))
def test_snapshot_for_every_template(qapp, tmp_path, template):
    win = MainWindow(run_root=tmp_path, project_dir=tmp_path / "p")
    win.set_template(template)
    snap = win.step_snapshot()
    assert snap.build_error is None and not snap.has_result and not snap.is_cad
    win.close()

def test_state_changed_fires_on_edit_and_freshness(qapp, tmp_path):
    win = MainWindow(run_root=tmp_path, project_dir=tmp_path / "p")
    win.set_template("Pin cell")
    seen = []
    win.stateChanged.connect(lambda: seen.append(1))
    p = win.spec.params_in("Geometry")[0]
    win.set_param(p.key, p.default + p.step)
    assert seen
    seen.clear(); win._set_freshness("stale")
    assert seen and win.step_snapshot().freshness == "stale"
    win.close()

def test_snapshot_reports_missing_material_data(qapp, tmp_path, monkeypatch):
    win = MainWindow(run_root=tmp_path, project_dir=tmp_path / "p")
    win.set_template("Pin cell")
    monkeypatch.setattr(materials, "available_names", lambda *_a, **_k: set())
    assert win.step_snapshot().missing_materials
    win.close()
```

- [ ] **Step 2: Run** `python -m pytest tests/test_steps.py -q` — Expected: FAIL, `No module named 'nbeast.gui.steps'`.
- [ ] **Step 3: Implement `steps.py`** per the table.
- [ ] **Step 4: Implement `MainWindow.stateChanged`, `step_snapshot`, `_build_error`.** `has_result` is `bool(self._statepoint)`; `missing_materials` is the labels from `_unavailable_materials()` (role label when the material itself is unknown); for CAD, `cad_imported = bool(self._cad["step"])` and `missing_materials = ()`.
- [ ] **Step 5: Run** `python -m pytest tests/test_steps.py tests/test_result_freshness.py tests/test_gui_smoke.py -q` — Expected: all pass.
- [ ] **Step 6: Commit** — `git commit -m "guided: step states derived from the window"`

---

### Task 2: Run bar and window frame

**Files:**
- Create: `src/nbeast/gui/run_bar.py`
- Modify: `src/nbeast/gui/main_window.py` (`_build_toolbar`, `_build_shell`, `_build_menu`, `_set_freshness`, `_on_started`, `_on_batch`, `_on_finished`, `_on_failed`, `set_template`), `src/nbeast/gui/messages.py`
- Test: `tests/test_run_bar.py`

**Interfaces:**
- Consumes: `MainWindow._make_action_button(action, role, text)`, `run_action`, `stop_action`, `MessagesStrip`.
- Produces, `MessagesStrip`: `logged = Signal(str)` (the level, emitted by `log`); `set_embedded(embedded: bool)` hides `toggle`, `progress` and `progress_label` (the run bar owns those now) and leaves `copy_button` and `list`.
- Produces, `RunBar(QWidget)`:
  - `__init__(self, run_button, stop_button, badge: QLabel, messages: MessagesStrip, parent=None)`
  - attributes `progress: QProgressBar`, `batch_label: QLabel`, `readout_caption: QLabel`, `readout_value: QLabel` (uses `theme.numeric_font()`), `messages_button: QPushButton` (checkable)
  - `set_fixed_source(fixed: bool)` — caption `"k-eff"` or `"Fixed source"`; resets the value to `"—"` (eigenvalue) or `"flux / dose maps"` (fixed source)
  - `start(total: int)`, `set_batch(batch: int, total: int)` (label `"batch 12 / 100"`), `set_keff(k: float | None, std: float | None)` (`"1.41023 ± 0.00087"`; `None` leaves the fixed-source text), `finish()` (hides progress, keeps the last readout)
  - Messages button: checked ⇔ `messages` visible. While hidden, each `logged` increments an unread count shown as `"Messages (3)"`; a `"warning"` sets the button's role to `warning`, an `"error"` shows the strip. Showing the strip clears the count and the role.
- Produces, `MainWindow`: `self.run_bar`; `self._frame` (central widget, `QVBoxLayout`: `self._shell_stack` (`QStackedWidget`, stretch 1), `self.messages`, `self.run_bar`); `self._expert_viewport_slot` (a `QWidget` with a zero-margin `QVBoxLayout` holding `self.tabs`, replacing the old right-hand vertical splitter).

Changes to `MainWindow`:
- Toolbar: Run / Stop buttons and the freshness badge are no longer added to the toolbar; they are built the same way and handed to `RunBar`. `win.run_button`, `win.stop_button`, `win._fresh_badge` keep their names.
- `_build_shell`: `self._splitter` (tree | settings pane | `_expert_viewport_slot`) becomes page 0 of `_shell_stack`; `self.messages` moves to the frame with `set_embedded(True)` and starts hidden.
- View ▸ Messages (`Ctrl+L`) toggles `run_bar.messages_button`.
- `_on_started` → `run_bar.start(n)`; `_on_batch` → `run_bar.set_batch(...)`, `run_bar.set_keff(update.keff, update.keff_std)`; `_on_finished` → `run_bar.finish()` and `set_keff(result.keff, result.keff_std)`; `_on_failed` → `run_bar.finish()`. The existing `messages.start_progress / set_progress / clear_progress` calls stay.
- `set_template` and `_select_cad_template` call `run_bar.set_fixed_source(self._is_fixed_source)`.

- [ ] **Step 1: Write the failing tests** in `tests/test_run_bar.py`

```python
def test_run_and_stop_live_in_the_run_bar(win):          # win: MainWindow fixture, Pin cell
    assert win.run_bar.isAncestorOf(win.run_button) and win.run_bar.isAncestorOf(win.stop_button)
    assert win.run_bar.isAncestorOf(win._fresh_badge)
    assert win.run_button.property("role") == "run" and win.stop_button.property("role") == "stop"

def test_progress_and_keff_follow_a_run(win):
    from types import SimpleNamespace
    win._on_started(100)
    win._on_batch(SimpleNamespace(batch=12, keff=1.41023, keff_std=0.00087, entropy=None))
    assert win.run_bar.batch_label.text() == "batch 12 / 100"
    assert win.run_bar.progress.value() == 12
    assert win.run_bar.readout_value.text() == "1.41023 ± 0.00087"

def test_fixed_source_wording(win):
    win.set_template("Shield slab")
    assert win.run_bar.readout_caption.text() == "Fixed source"
    assert "k" not in win.run_bar.readout_value.text().lower()
    win.set_template("Pin cell")
    assert win.run_bar.readout_caption.text() == "k-eff"

def test_messages_button_counts_then_opens_on_error(win):
    win.show()
    assert not win.messages.isVisible()
    win.messages.log("note"); win.messages.log("careful", "warning")
    assert win.run_bar.messages_button.text() == "Messages (2)"
    assert win.run_bar.messages_button.property("role") == "warning"
    win.messages.log("boom", "error")
    assert win.messages.isVisible() and win.run_bar.messages_button.isChecked()
    assert win.run_bar.messages_button.text() == "Messages"

def test_cmd_r_still_runs(win):
    assert win.run_action.shortcut().toString() == "Ctrl+R"
    assert win.run_action in win.actions()

def test_tabs_and_messages_keep_working(win):
    assert win.tabs.count() == 5 and win.tabs.currentWidget() is win.geometry_view
    win.messages.log("x"); assert win.messages.list.count() == 1
```

- [ ] **Step 2: Run** `python -m pytest tests/test_run_bar.py -q` — Expected: FAIL, `AttributeError: 'MainWindow' object has no attribute 'run_bar'`.
- [ ] **Step 3: Implement** `MessagesStrip.logged` / `set_embedded`, `RunBar`, and the `MainWindow` changes above. Add a `QPushButton[role="warning"]` rule to the sheet in `theme.py` (text `$warning`, border `$warning`).
- [ ] **Step 4: Run** `python -m pytest tests/test_run_bar.py tests/test_run_stop_buttons.py tests/test_result_freshness.py tests/test_copyable_errors.py tests/test_gui_smoke.py tests/test_theme.py tests/test_theme_lint.py -q` — Expected: all pass.
- [ ] **Step 5: Commit** — `git commit -m "guided: run bar under every view; messages collapse into it"`

---

### Task 3: ParameterForm

**Files:**
- Create: `src/nbeast/gui/parameter_form.py`
- Test: `tests/test_parameter_form.py`

**Interfaces:**
- Produces `ParameterForm(QWidget)`:
  - `edited = Signal(str, float)` — (key, value in stored units, i.e. cm for lengths). Emitted only for user edits.
  - `set_fields(params: list[specs.Parameter], values: dict, unit_system: str) -> None` — rebuilds the rows only when the tuple `(keys, unit_system)` differs from the last call; otherwise calls `set_value` for each key.
  - `set_value(key: str, value: float) -> None` — updates the editor with its signals blocked.
  - `editor(key: str) -> QSpinBox | QDoubleSpinBox`, `keys() -> list[str]`, `label_text(key: str) -> str`
- Row layout: `QFormLayout`; label = `param.label`; the unit is shown as the spin box suffix (`" cm"`, `" in"`, `" K"`, `" %"`), not in the label. `kind == "int"` → `QSpinBox`. Lengths (`units.is_length(param.unit)`) in the US system are displayed and edited in inches: range, step and value divided by `units.CM_PER_INCH`, decimals `param.decimals + 1`; `edited` carries the value multiplied back to cm. This is the conversion `MainWindow._make_param_editor` does today.

- [ ] **Step 1: Write the failing tests**

```python
PITCH = specs.Parameter("pitch", "Pitch", 1.26, 0.5, 5.0, step=0.01, decimals=3, unit="cm")
N = specs.Parameter("n_side", "Pins per side", 7, 1, 17, step=1, kind="int")

def test_builds_one_editor_per_parameter(qapp):
    form = ParameterForm(); form.set_fields([PITCH, N], {"pitch": 1.26, "n_side": 7}, "SI")
    assert form.keys() == ["pitch", "n_side"]
    assert form.editor("pitch").value() == pytest.approx(1.26) and form.editor("pitch").suffix() == " cm"
    assert isinstance(form.editor("n_side"), QSpinBox) and form.label_text("pitch") == "Pitch"

def test_user_edit_emits_stored_units(qapp):
    form = ParameterForm(); form.set_fields([PITCH], {"pitch": 1.26}, "US")
    seen = []; form.edited.connect(lambda k, v: seen.append((k, v)))
    assert form.editor("pitch").suffix() == " in"
    form.editor("pitch").setValue(1.0)
    assert seen == [("pitch", pytest.approx(2.54))]

def test_set_value_does_not_emit(qapp):
    form = ParameterForm(); form.set_fields([PITCH], {"pitch": 1.26}, "SI")
    seen = []; form.edited.connect(lambda *a: seen.append(a))
    form.set_value("pitch", 1.5)
    assert form.editor("pitch").value() == pytest.approx(1.5) and not seen

def test_same_fields_keep_their_editors(qapp):
    form = ParameterForm(); form.set_fields([PITCH], {"pitch": 1.26}, "SI")
    before = form.editor("pitch")
    form.set_fields([PITCH], {"pitch": 1.4}, "SI")
    assert form.editor("pitch") is before and before.value() == pytest.approx(1.4)
    form.set_fields([PITCH], {"pitch": 1.4}, "US")
    assert form.editor("pitch") is not before

def test_empty_field_list_is_allowed(qapp):
    form = ParameterForm(); form.set_fields([], {}, "SI"); assert form.keys() == []
```

- [ ] **Step 2: Run** `python -m pytest tests/test_parameter_form.py -q` — Expected: FAIL, module not found.
- [ ] **Step 3: Implement `ParameterForm`.**
- [ ] **Step 4: Run** the same command — Expected: 5 passed.
- [ ] **Step 5: Commit** — `git commit -m "guided: ParameterForm, unit-aware editors for template parameters"`

---

### Task 4: Step bar and guided theme roles

**Files:**
- Create: `src/nbeast/gui/step_bar.py`
- Modify: `src/nbeast/gui/theme.py`
- Test: `tests/test_step_bar.py`, `tests/test_theme.py` (append)

**Interfaces:**
- Consumes: `steps.STEPS`, `steps.StepState`.
- Produces, `theme.py`: `set_prop(widget, name: str, value) -> None` (sets a dynamic property and re-polishes; `set_role` becomes a call to it). New sheet rules:
  - `QPushButton[role="step"]` — flat, `$muted` text; `[state="done"]` text `$text`; `[state="attention"]` text `$warning`; `[current="true"]` text `$accent`, 2px bottom border `$accent`, weight 600; `:disabled` text `$disabled`.
  - `QPushButton[role="card"]` — `$panel` background, 1px `$line` border, 8px radius, left-aligned text, 10px padding; `:checked` border `$accent`, background `$selection`.
  - `QPushButton[role="segment"]` — `$field` background, 1px `$line` border; `:checked` background `$accent`, text `$on_accent`.
- Produces `StepBar(QWidget)`:
  - `stepRequested = Signal(str)`
  - `set_states(states: dict[str, StepState])`, `set_current(key: str)`, `current() -> str`, `button(key: str) -> QPushButton`
  - Button text: `"1  Template"`; a done step is prefixed with the `check` icon (`theme.icon("check", "good")`), an attention step with `triangle-alert` (`"warning"`), others have no icon. Icons are re-tinted on theme change via `theme.on_change`. `unavailable` disables the button; `reason` is the tooltip.

- [ ] **Step 1: Write the failing tests**

```python
def states(**over):
    snap = replace(OK, **over)          # OK as in tests/test_steps.py
    return steps.derive_states(snap)

def test_seven_numbered_buttons(qapp):
    bar = StepBar(); bar.set_states(states())
    assert [bar.button(k).text() for k, _ in steps.STEPS][:2] == ["1  Template", "2  Materials"]

def test_states_map_to_properties_and_enabled(qapp):
    bar = StepBar(); bar.set_states(states(missing_materials=("UO2",)))
    assert bar.button("materials").property("state") == "attention"
    assert "UO2" in bar.button("materials").toolTip()
    assert not bar.button("materials").icon().isNull()
    assert not bar.button("results").isEnabled() and bar.button("run").isEnabled()

def test_current_is_exclusive(qapp):
    bar = StepBar(); bar.set_states(states()); bar.set_current("geometry")
    assert bar.current() == "geometry"
    assert [k for k, _ in steps.STEPS if bar.button(k).property("current") == "true"] == ["geometry"]

def test_click_requests_the_step(qapp):
    bar = StepBar(); bar.set_states(states()); seen = []
    bar.stepRequested.connect(seen.append); bar.button("run").click()
    assert seen == ["run"]
```

Append to `tests/test_theme.py`:

```python
def test_stylesheet_has_guided_roles():
    sheet = theme.build_stylesheet(theme.DARK)
    for needle in ('role="step"', 'state="attention"', 'current="true"',
                   'QPushButton[role="card"]', 'role="segment"'):
        assert needle in sheet
```

- [ ] **Step 2: Run** `python -m pytest tests/test_step_bar.py tests/test_theme.py -q` — Expected: FAIL (module not found; missing roles).
- [ ] **Step 3: Implement** `theme.set_prop`, the sheet rules, and `StepBar`.
- [ ] **Step 4: Run** `python -m pytest tests/test_step_bar.py tests/test_theme.py tests/test_theme_lint.py -q` — Expected: all pass.
- [ ] **Step 5: Commit** — `git commit -m "guided: step bar and theme roles for steps, cards and segments"`

---

### Task 5: Model pages — Template, Materials, Geometry

**Files:**
- Create: `src/nbeast/gui/step_pages.py`
- Modify: `src/nbeast/gui/main_window.py` (hoist example labels; `unitsChanged`)
- Test: `tests/test_step_pages.py`

**Interfaces:**
- Consumes: `ParameterForm`, `MainWindow` (`spec`, `doc`, `_is_cad`, `_cad`, `_unit_system`, `_cross_sections`, `_make_material_combo(role, available)`, `_on_material_selected`, `_unavailable_materials()`, `_open_data_library(focus_category=)`, `_data_category_for(mspec)`, `_open_cad_import()`, `set_template`, `load_example`, `set_param`).
- Produces, `MainWindow`: `EXAMPLES: tuple[tuple[str, str], ...]` — the (label, key) pairs now inlined in `_build_menu`, hoisted so the menu and the Template page share them. `_on_units_changed` ends with `self.stateChanged.emit()`.
- Produces `StepPage(QWidget)`: class attributes `key: str`, `title: str`, `intro: str` (one plain-language sentence under the title); `__init__(self, main)`; `refresh(self) -> None` — re-reads everything from `main`, idempotent, must not steal focus or rebuild an editor the user is typing in.
- Produces `TemplatePage`: `cards: dict[str, QPushButton]` keyed by template name including `CAD_TEMPLATE` (checkable, role `card`, exclusive; text = template label, a line break, `spec.geometry`, and `"Fixed source"` for fixed-source templates; the CAD card reads `"Import CAD…"`); `example_buttons: dict[str, QPushButton]` keyed by example key. Clicking a card calls `main.set_template(name)`; `refresh` checks the card for `main._template` (which also reverts the CAD card when CAD support is not installed).
- Produces `MaterialsPage`: `pickers: dict[str, QComboBox]` keyed by role key; `form: ParameterForm` (the `group="Materials"` parameters); `banner: QLabel` (role `banner-warning`, hidden when nothing is missing, text `"Needs cross-section data: A, B"`); `data_button: QPushButton` (`"Open Data Library…"`, visible with the banner, opens the library at the first missing material's category); `cad: CadSummary` (shown instead of pickers and form for CAD). Pickers are rebuilt only when `(template, frozenset(available names))` changes; otherwise the current index is set with signals blocked.
- Produces `GeometryPage`: `form: ParameterForm` (the `group="Geometry"` parameters); `fixed_note: QLabel` (shown when the template has no geometry parameters: `"<spec.geometry> — this template's geometry is fixed."`); `error: QLabel` (role `banner-warning`, shows `main._build_error()` when there is one); `cad: CadSummary`.
- Produces `CadSummary(QWidget)`: `file_label: QLabel` (`"CAD file: name.step"` or `"No CAD file imported yet."`), `solids: QListWidget` (`"Solid 0: <material label>"` from `main._cad["materials"]` and `cad.MATERIAL_PRESETS`), `open_button: QPushButton` (`"Open CAD import…"` → `main._open_cad_import()`), `refresh()`.
- Both forms connect `edited` to `main.set_param`.

- [ ] **Step 1: Write the failing tests**

```python
@pytest.mark.parametrize("template", list(specs.SPECS))
def test_every_template_renders_every_page(win, template):
    win.set_template(template)
    pages = [TemplatePage(win), MaterialsPage(win), GeometryPage(win)]
    for page in pages:
        page.refresh(); page.refresh()                      # idempotent
    geo = pages[2]
    assert geo.form.keys() == [p.key for p in win.spec.params_in("Geometry")]
    assert geo.fixed_note.isHidden() == bool(geo.form.keys())
    assert set(pages[1].pickers) == {r.key for r in win.spec.material_roles}
    assert pages[0].cards[template].isChecked()

def test_template_card_switches_template(win):
    page = TemplatePage(win); page.refresh()
    other = next(n for n in specs.SPECS if n != win._template)
    page.cards[other].click()
    assert win._template == other

def test_cad_card_reverts_when_cad_is_unavailable(win, monkeypatch):
    monkeypatch.setattr(cad, "is_available", lambda: False)
    page = TemplatePage(win); page.refresh(); before = win._template
    page.cards[CAD_TEMPLATE].click(); page.refresh()
    assert win._template == before and page.cards[before].isChecked()

def test_example_button_loads_the_example(win):
    page = TemplatePage(win); page.example_buttons["godiva"].click()
    assert win._template == "Godiva"

def test_geometry_edit_goes_through_the_document(win):
    page = GeometryPage(win); page.refresh()
    p = win.spec.params_in("Geometry")[0]
    page.form.editor(p.key).setValue(p.default + p.step)
    assert win._param_values[win._template][p.key] == pytest.approx(p.default + p.step)
    assert win.doc.undo_stack.count() == 1

def test_undo_updates_field_without_new_command(win):
    page = GeometryPage(win); page.refresh()
    p = win.spec.params_in("Geometry")[0]
    page.form.editor(p.key).setValue(p.default + p.step)
    win.doc.undo_stack.undo(); page.refresh()
    assert page.form.editor(p.key).value() == pytest.approx(p.default)
    assert win.doc.undo_stack.count() == 1 and win.doc.undo_stack.canRedo()

def test_units_switch_converts_the_field_not_the_model(win):
    page = GeometryPage(win); page.refresh()
    p = next(q for q in win.spec.params_in("Geometry") if q.unit == "cm")
    win.units_combo.setCurrentIndex(1); page.refresh()
    assert page.form.editor(p.key).suffix() == " in"
    assert win._param_values[win._template][p.key] == pytest.approx(p.default)
    assert win.doc.undo_stack.count() == 0

def test_missing_material_data_shows_banner_and_button(win, monkeypatch):
    monkeypatch.setattr(materials, "available_names", lambda *_a, **_k: set())
    opened = []; monkeypatch.setattr(win, "_open_data_library", lambda **k: opened.append(k))
    page = MaterialsPage(win); page.refresh()
    assert not page.banner.isHidden() and "Needs cross-section data" in page.banner.text()
    page.data_button.click(); assert opened

def test_material_pick_is_undoable(win):
    page = MaterialsPage(win); page.refresh()
    role = win.spec.material_roles[0]; combo = page.pickers[role.key]
    other = next(i for i in range(combo.count()) if combo.itemData(i) != win._material_values[win._template][role.key])
    combo.setCurrentIndex(other); combo.activated.emit(other)
    assert win._material_values[win._template][role.key] == combo.itemData(other)
    assert win.doc.undo_stack.count() == 1

def test_cad_pages_show_the_summary(win):
    win.doc.set_template(CAD_TEMPLATE)
    win._cad.update(step="/tmp/part.step", materials=["heu"])
    for page in (MaterialsPage(win), GeometryPage(win)):
        page.refresh()
        assert not page.cad.isHidden() and page.form.isHidden()
        assert "part.step" in page.cad.file_label.text() and page.cad.solids.count() == 1
```

(`win` fixture: `MainWindow(run_root=tmp_path, project_dir=tmp_path / "p")`, `set_template("Pin cell")`, closed on teardown.)

- [ ] **Step 2: Run** `python -m pytest tests/test_step_pages.py -q` — Expected: FAIL, module not found.
- [ ] **Step 3: Implement** `MainWindow.EXAMPLES` (menu built from it), the `stateChanged` emit in `_on_units_changed`, then `StepPage`, `CadSummary`, `TemplatePage`, `MaterialsPage`, `GeometryPage`.
- [ ] **Step 4: Run** `python -m pytest tests/test_step_pages.py tests/test_gui_params.py tests/test_gui_materials.py tests/test_gui_cad.py tests/test_theme_lint.py -q` — Expected: all pass.
- [ ] **Step 5: Commit** — `git commit -m "guided: Template, Materials and Geometry step pages"`

---

### Task 6: Run pages — Run settings, Run, Results, interim Analyze

**Files:**
- Create: `src/nbeast/gui/step_pages_run.py`
- Modify: `src/nbeast/gui/main_window.py` (hoist presets)
- Test: `tests/test_step_pages_run.py`

**Interfaces:**
- Consumes: `StepPage`; `MainWindow` (`quality_combo`, `batches_spin`, `particles_spin`, `seed_spin`, `_new_seed`, `_on_power_changed`, `_power_w`, `_source_strength`, `_is_fixed_source`, `_make_action_button`, `run_action`, `stop_action`, `_freshness`, `_FRESHNESS`, `_unavailable_materials`, `_result_entries()`, `_on_result_selected(score)`, `_current_score`, `tabs`, `spectrum_view`, `project.runs`, `_load_history_run(id)`, `_compare_history_runs(a, b)`, `studies`, `set_mode` (Task 7; the page calls it by name)); `main_window._3D_SUFFIX`, `_inactive_for`.
- Produces, `main_window.py`: module constant `QUALITY_PRESETS = {"Quick": (50, 1000), "Standard": (100, 2000), "High": (200, 5000)}` used by `_apply_quality`.
- Produces `SettingsPage`: `quality_buttons: dict[str, QPushButton]` (role `segment`, exclusive, mirror `main.quality_combo` both ways); `advanced_toggle: QPushButton` (checkable, `"Advanced"`, unchecked by default) and `advanced: QWidget` (hidden until toggled) holding `batches`, `particles`, `seed` (`QSpinBox`, two-way bound to the canonical spin boxes), `dice: QPushButton` (→ `main._new_seed`), `inactive: QLabel` (read-only, `"20 (derived from batches)"`, or `"0 (not used for a fixed source)"`), `norm: QDoubleSpinBox` (label `"Reactor power (W)"` or `"Source strength (n/s)"`, special value text `"relative (per source n)"`, → `main._on_power_changed`); `preview: QWidget` — built by the page, shown by the shell on the right: one row per preset reading `"Standard — 100 batches × 2,000 particles = 200,000 histories"` with the chosen one emphasised, and the sentence `"More histories give a smaller uncertainty on k-eff and smoother maps, and take proportionally longer."` No time estimate.
- Produces `RunPage`: `run_button`, `stop_button` (mirrors of the actions via `_make_action_button`, roles `run` / `stop`); `status: QLabel` (the `_FRESHNESS` label for the current state); `detail: QLabel` (role `muted`; the same sentence the badge's tooltip shows); `blocked: QLabel` (role `banner-warning`; shown when materials are missing: `"Run can't start: A, B need cross-section data. Fix this on the Materials step."`); `fixed_note: QLabel` (shown for fixed-source templates: `"Fixed-source run — there is no k-eff; the result is the flux and dose maps."`).
- Produces `ResultsPage`: `fields: QListWidget` — one row per field (from `main._result_entries()` with the `(3D)` twins folded in), plus `"Neutron tracks"` when present and always `"Neutron spectrum"`; each item's `Qt.UserRole` is the base score (`"spectrum"` for the last); `dim_buttons: dict[str, QPushButton]` keyed `"2d"` / `"3d"` (role `segment`; `"3d"` enabled only when the selected field has a `__3d` entry); `select(score: str)`, `set_3d(on: bool)`. Selecting calls `main._on_result_selected(base or base + _3D_SUFFIX)`; `"spectrum"` calls `main.tabs.setCurrentWidget(main.spectrum_view)`. `runs: QListWidget` (extended selection; text `record.title()`, `Qt.UserRole` `record.id`), `load_button` (enabled with one run selected), `compare_button` (enabled with exactly two; passes the ids in list order). `refresh` re-reads fields and runs and re-selects `main._current_score`.
- Produces `AnalyzeInterimPage`: `note: QLabel` (`"Analyses run from Expert mode for now. They move into this step in the next update."`), `studies: QListWidget` (`"<name> — <summary or 'not run yet'>"`, `Qt.UserRole` study id, excluding `kind == "keff"`), `open_button: QPushButton` (`"Open in Expert mode"` → `main.set_mode("expert")`, then `main.model_tree.select_study(id)` and `main._show_study(id)` when a study is selected).

- [ ] **Step 1: Write the failing tests**

```python
def test_quality_buttons_mirror_the_preset(win):
    page = SettingsPage(win); page.refresh()
    assert page.quality_buttons["Standard"].isChecked()
    page.quality_buttons["High"].click()
    assert win.quality_combo.currentText() == "High"
    assert (win.batches_spin.value(), win.particles_spin.value()) == (200, 5000)
    win.quality_combo.setCurrentText("Quick"); page.refresh()
    assert page.quality_buttons["Quick"].isChecked() and page.batches.value() == 50

def test_advanced_is_collapsed_and_bound_both_ways(win):
    page = SettingsPage(win); page.refresh()
    assert page.advanced.isHidden()
    page.advanced_toggle.click(); assert not page.advanced.isHidden()
    page.batches.setValue(300); assert win.batches_spin.value() == 300
    win.seed_spin.setValue(42); assert page.seed.value() == 42
    assert page.inactive.text().startswith(str(_inactive_for(300)))

def test_fixed_source_settings_wording(win):
    win.set_template("Shield slab"); page = SettingsPage(win); page.refresh()
    assert page.inactive.text().startswith("0")
    assert "Source strength" in page.norm_label.text()

def test_preview_names_every_preset(win):
    page = SettingsPage(win); page.refresh()
    text = " ".join(l.text() for l in page.preview.findChildren(QLabel))
    assert "100 batches × 2,000 particles = 200,000 histories" in text
    assert all(name in text for name in QUALITY_PRESETS)

def test_run_page_buttons_mirror_actions(win):
    page = RunPage(win); page.refresh()
    assert page.run_button.isEnabled() and not page.stop_button.isEnabled()
    win.run_action.setEnabled(False); assert not page.run_button.isEnabled()

@pytest.mark.parametrize("state", ["none", "running", "fresh", "stale", "saved"])
def test_run_page_status_follows_freshness(win, state):
    page = RunPage(win); win._set_freshness(state); page.refresh()
    assert page.status.text() == win._FRESHNESS[state][0] and page.detail.text()

def test_run_page_explains_blocked_run(win, monkeypatch):
    monkeypatch.setattr(materials, "available_names", lambda *_a, **_k: set())
    page = RunPage(win); page.refresh()
    assert not page.blocked.isHidden() and "Materials step" in page.blocked.text()

def test_run_page_fixed_source_note(win):
    page = RunPage(win); page.refresh(); assert page.fixed_note.isHidden()
    win.set_template("Shield slab"); page.refresh(); assert not page.fixed_note.isHidden()

def test_results_fields_fold_3d_into_a_toggle(win, monkeypatch):
    picked = []; monkeypatch.setattr(win, "_on_result_selected", picked.append)
    page = ResultsPage(win); page.refresh()
    scores = [page.fields.item(i).data(Qt.UserRole) for i in range(page.fields.count())]
    assert "flux" in scores and "spectrum" in scores and not any(s.endswith("__3d") for s in scores)
    page.select("flux"); assert picked[-1] == "flux" and page.dim_buttons["3d"].isEnabled()
    page.set_3d(True); assert picked[-1] == "flux__3d"

def test_results_spectrum_row_shows_the_spectrum(win):
    page = ResultsPage(win); page.refresh(); page.select("spectrum")
    assert win.tabs.currentWidget() is win.spectrum_view

def test_saved_runs_load_and_compare(win, monkeypatch):
    from nbeast.core.project import RunRecord
    win.project.runs[:] = [RunRecord(id="a", template="Pin cell"), RunRecord(id="b", template="Pin cell")]
    loaded, compared = [], []
    monkeypatch.setattr(win, "_load_history_run", loaded.append)
    monkeypatch.setattr(win, "_compare_history_runs", lambda a, b: compared.append((a, b)))
    page = ResultsPage(win); page.refresh()
    assert page.runs.count() == 2 and not page.compare_button.isEnabled()
    page.runs.item(0).setSelected(True); assert page.load_button.isEnabled()
    page.load_button.click(); assert loaded == ["a"]
    page.runs.item(1).setSelected(True); assert page.compare_button.isEnabled()
    page.compare_button.click(); assert compared == [("a", "b")]

def test_interim_analyze_lists_studies_without_keff(win):
    win._add_study("sweep"); page = AnalyzeInterimPage(win); page.refresh()
    assert page.studies.count() == 1 and "Expert mode" in page.note.text()
```

- [ ] **Step 2: Run** `python -m pytest tests/test_step_pages_run.py -q` — Expected: FAIL, module not found.
- [ ] **Step 3: Implement** `QUALITY_PRESETS`, then the four pages. `SettingsPage` exposes `norm_label` for the test above.
- [ ] **Step 4: Run** `python -m pytest tests/test_step_pages_run.py tests/test_run_stop_buttons.py tests/test_gui_viz.py tests/test_theme_lint.py -q` — Expected: all pass.
- [ ] **Step 5: Commit** — `git commit -m "guided: Run settings, Run, Results and interim Analyze pages"`

---

### Task 7: Guided shell and mode switch

**Files:**
- Create: `src/nbeast/gui/guided_shell.py`
- Modify: `src/nbeast/gui/main_window.py` (`__init__`, `_build_menu`, `_build_toolbar`, `_build_shell`, `_update_title`, `closeEvent`)
- Test: `tests/test_guided_shell.py`

**Interfaces:**
- Consumes: `StepBar`, all seven pages, `steps.derive_states`, `steps.neighbours`, `MainWindow.stateChanged`, `step_snapshot`, `tabs` and the five views, `_frame`, `_shell_stack`, `_expert_viewport_slot`.
- Produces `GuidedShell(QWidget)`:
  - `__init__(self, main)`; attributes `step_bar: StepBar`, `pages: dict[str, StepPage]`, `title: QLabel`, `intro: QLabel`, `back_button`, `next_button: QPushButton`, `viewport_slot: QWidget` (zero-margin layout that receives `main.tabs`), `preview_stack: QStackedWidget` (page 0 `viewport_slot`, page 1 the Settings page's `preview`)
  - `current() -> str`, `go_to(key: str) -> bool` (False and no change when the step is unavailable), `refresh() -> None` (recompute states, update the step bar, the current page, Back / Next)
  - Layout: step bar on top; below it a horizontal `QSplitter` — left a 380px column (title, intro, the page stack in a `QScrollArea`, Back / Next footer), right `preview_stack`.
  - Back / Next text names the neighbour: `"← Materials"`, `"Run settings →"`; hidden at the ends; Next is disabled when the neighbour is unavailable, with the neighbour's reason as tooltip.
  - `stateChanged` is debounced through a 150 ms single-shot timer into `refresh()`.
- Step → view (applied by `go_to`): template, materials, geometry → `geometry_view`; settings → preview page 1; run → `monitor`; results → `flux_view` unless the tab is already `flux_view` or `spectrum_view`; analyze → the tab is left as it is.
- View → step (`tabs.currentChanged`, only while guided is the active mode):

| New tab | Current step | Action |
|---|---|---|
| `geometry_view` | template / materials / geometry / settings | none |
| `geometry_view` | run | set the tab back to `monitor` |
| `geometry_view` | results / analyze | `go_to("run")` |
| `monitor` | any other than run | `go_to("run")` |
| `flux_view`, `spectrum_view` | any other than results | `go_to("results")` |
| `excursion_view` | any other than analyze | `go_to("analyze")` |

  If the target step is unavailable, the tab is left as it is and the step does not change. When `refresh()` finds the current step has become unavailable it calls `go_to("run")`.
- Produces, `MainWindow`:
  - `__init__(..., mode: str | None = None)`; `mode` property; `set_mode(name: str) -> None` (`ValueError` on anything but `"guided"` / `"expert"`); `modeChanged = Signal(str)`; `guided: GuidedShell`; `mode_actions: dict[str, QAction]` (View ▸ Mode, exclusive, checkable); `mode_buttons: dict[str, QPushButton]` (role `segment`, in the toolbar before Units).
  - Initial mode: the `mode` argument, else `NBEAST_UI_MODE`, else `QSettings` key `interface/mode`, else `"guided"`. Any value that is not a string naming one of the two modes is treated as absent. `set_mode` from the UI saves to `QSettings`; the constructor never writes.
  - `set_mode` moves `self.tabs` into the active shell's slot, sets `tabs.tabBar().setVisible(name == "expert")`, switches `_shell_stack`, and carries the selection across:
    - guided → expert: materials / geometry / settings select the tree's Materials / Geometry / Settings group and, unless the template is CAD, call `_on_tree_click` on it; results selects the current result; other steps leave the tree alone.
    - expert → guided: a `group` node goes to that step; a `result` node to results (when available); a `study` node to analyze; otherwise the last guided step.
  - Top bar (the existing toolbar): logo (`brand.logo_pixmap(20)`), `self._project_label` (set in `_update_title` to `self.project.name`), the template dropdown (expert) or `self._template_label` (guided; kept current from `doc.template_changed`), a stretch, the mode buttons, Units.
  - View ▸ Geometry / Convergence / Flux map / Spectrum / Excursion (`Ctrl+1…5`): in expert mode set the tab as today; in guided mode call `guided.go_to` for the step that owns the view, then set the tab.

- [ ] **Step 1: Write the failing tests**

```python
@pytest.fixture
def win(qapp, tmp_path):
    w = MainWindow(run_root=tmp_path, project_dir=tmp_path / "p", mode="guided")
    w.set_template("Pin cell"); yield w; w.close()

def test_guided_is_the_default_and_hosts_the_views(win):
    assert win.mode == "guided" and win._shell_stack.currentWidget() is win.guided
    assert win.guided.viewport_slot.isAncestorOf(win.tabs) and win.tabs.tabBar().isHidden()
    assert win.guided.current() == "template" and win.tabs.currentWidget() is win.geometry_view

def test_steps_show_the_right_view(win):
    win.guided.go_to("run"); assert win.tabs.currentWidget() is win.monitor
    win.guided.go_to("settings"); assert win.guided.preview_stack.currentIndex() == 1
    win.guided.go_to("geometry")
    assert win.guided.preview_stack.currentIndex() == 0 and win.tabs.currentWidget() is win.geometry_view

def test_results_is_locked_until_a_result_exists(win):
    assert win.guided.go_to("results") is False and win.guided.current() == "template"
    win._statepoint = "x/statepoint.h5"; win.stateChanged.emit(); win.guided.refresh()
    assert win.guided.go_to("results") is True

def test_back_and_next_name_their_neighbours(win):
    win.guided.go_to("materials")
    assert win.guided.back_button.text() == "← Template"
    assert win.guided.next_button.text() == "Geometry →"
    win.guided.next_button.click(); assert win.guided.current() == "geometry"
    win.guided.go_to("run")
    assert not win.guided.next_button.isEnabled() and win.guided.next_button.toolTip()

def test_step_bar_reflects_edits(win, monkeypatch):
    monkeypatch.setattr(materials, "available_names", lambda *_a, **_k: set())
    win.guided.refresh()
    assert win.guided.step_bar.button("materials").property("state") == "attention"

def test_results_step_leaves_when_results_clear(win):
    win._statepoint = "x/statepoint.h5"; win.guided.refresh(); win.guided.go_to("results")
    win._freshness = "fresh"; win._run_signature_done = "something else"
    win._mark_config_changed(); win.guided.refresh()
    assert win.guided.current() == "run" and win.tabs.currentWidget() is win.monitor
    assert win.guided.pages["run"].status.text() == win._FRESHNESS["stale"][0]

def test_run_step_keeps_the_monitor_when_results_clear(win):
    win.guided.go_to("run"); win._clear_results()
    assert win.guided.current() == "run" and win.tabs.currentWidget() is win.monitor

def test_view_menu_shortcut_navigates_steps(win):
    win.view_actions[1].trigger()                           # Convergence
    assert win.guided.current() == "run"

def test_mode_switch_moves_views_and_keeps_state(win):
    p = win.spec.params_in("Geometry")[0]
    win.set_param(p.key, p.default + p.step); win.guided.go_to("geometry")
    win.set_mode("expert")
    assert win.mode == "expert" and win._expert_viewport_slot.isAncestorOf(win.tabs)
    assert not win.tabs.tabBar().isHidden() and win.tabs.count() == 5
    assert win.model_tree.currentItem() is win.model_tree.model_group("Geometry")
    assert win._settings_stack.currentWidget() is win.properties and win.properties.rowCount() > 0
    assert win._param_values[win._template][p.key] == pytest.approx(p.default + p.step)
    assert win.doc.undo_stack.count() == 1
    win.model_tree.setCurrentItem(win.model_tree.model_group("Materials"))
    win.set_mode("guided")
    assert win.guided.current() == "materials" and win.guided.viewport_slot.isAncestorOf(win.tabs)

def test_mode_switch_during_run_keeps_updating(win):
    from types import SimpleNamespace
    win.guided.go_to("run"); win._on_started(10)
    win._on_batch(SimpleNamespace(batch=1, keff=1.0, keff_std=0.1, entropy=None))
    win.set_mode("expert")
    win._on_batch(SimpleNamespace(batch=2, keff=1.0, keff_std=0.1, entropy=None))
    win.set_mode("guided")
    assert win.monitor.point_count() == 2 and win.run_bar.batch_label.text() == "batch 2 / 10"

def test_mode_controls_stay_in_sync_and_persist(win, tmp_path, monkeypatch):
    path = str(tmp_path / "s.ini")
    monkeypatch.setattr(MainWindow, "_qsettings", staticmethod(lambda: QSettings(path, QSettings.IniFormat)))
    monkeypatch.delenv("NBEAST_UI_MODE", raising=False)
    win.mode_buttons["expert"].click()
    assert win.mode == "expert" and win.mode_actions["expert"].isChecked()
    assert QSettings(path, QSettings.IniFormat).value("interface/mode") == "expert"
    other = MainWindow(run_root=tmp_path / "r2", project_dir=tmp_path / "p2")
    assert other.mode == "expert"; other.close()

@pytest.mark.parametrize("junk", ["tabs", ["guided", "expert"], 3])
def test_bad_saved_mode_falls_back_to_guided(qapp, tmp_path, monkeypatch, junk):
    path = str(tmp_path / "s.ini")
    monkeypatch.setattr(MainWindow, "_qsettings", staticmethod(lambda: QSettings(path, QSettings.IniFormat)))
    monkeypatch.delenv("NBEAST_UI_MODE", raising=False)
    QSettings(path, QSettings.IniFormat).setValue("interface/mode", junk)
    w = MainWindow(run_root=tmp_path, project_dir=tmp_path / "p"); assert w.mode == "guided"; w.close()

def test_env_override_and_bad_argument(qapp, tmp_path, monkeypatch):
    monkeypatch.setenv("NBEAST_UI_MODE", "expert")
    w = MainWindow(run_root=tmp_path, project_dir=tmp_path / "p"); assert w.mode == "expert"
    with pytest.raises(ValueError): w.set_mode("wizard")
    w.close()

def test_top_bar_shows_project_and_template(win):
    assert win._project_label.text() == win.project.name
    assert win._template_label.text() == "Pin cell"
    win.set_template("Godiva"); assert win._template_label.text() == "Godiva"

def test_interim_analyze_opens_the_study_in_expert_mode(win):
    win._add_study("sweep"); sid = [c.study_id for c in win.studies.configs() if c.kind == "sweep"][0]
    win.guided.go_to("analyze"); page = win.guided.pages["analyze"]; page.refresh()
    page.studies.setCurrentRow(0); page.open_button.click()
    assert win.mode == "expert" and win._settings_stack.currentWidget() is win.study_pane
```

`win.view_actions` is the list of the five View-menu view actions (new attribute).

- [ ] **Step 2: Run** `python -m pytest tests/test_guided_shell.py -q` — Expected: FAIL, `TypeError: MainWindow.__init__() got an unexpected keyword argument 'mode'`.
- [ ] **Step 3: Implement `GuidedShell`.**
- [ ] **Step 4: Implement the `MainWindow` side:** mode resolution, `set_mode`, the top bar, View ▸ Mode, `view_actions`. Build the guided shell after `_build_shell` so every view exists; apply the initial mode last in `__init__`.
- [ ] **Step 5: Run** `python -m pytest tests/test_guided_shell.py tests/test_step_pages.py tests/test_step_pages_run.py tests/test_run_bar.py tests/test_steps.py -q` — Expected: all pass.
- [ ] **Step 6: Run the GUI-touching test files under both modes.** Build the list with `grep -lE "MainWindow|nbeast\.gui" tests/test_*.py`, then run it twice, once with `NBEAST_UI_MODE=guided` and once with `NBEAST_UI_MODE=expert` (zsh: `python -m pytest ${=FILES} -q`). Expected: the same pass count both times, no failures. A test that passes in one mode only is a defect in the shell, not in the test.
- [ ] **Step 7: Commit** — `git commit -m "guided: guided shell is the default; Guided / Expert switch"`

---

### Task 8: Screenshots, docs, push

**Files:**
- Modify: `scripts/gui_screenshots.py`, `docs/gui-redesign.md`, `README.md` (the GUI section), `docs/screenshots/shell.png`, `renders/gui_shell.png`
- Create: `docs/screenshots/guided-{template,materials,geometry,settings,run,results}.png`
- Test: `tests/test_guided_shell.py` (append)

**Interfaces:**
- Consumes: `MainWindow(mode=...)`, `win.guided.go_to`.
- Produces: `python scripts/gui_screenshots.py --theme {dark,light} --mode {guided,expert} --out DIR`. `--mode guided` (default) shoots `guided-<step>.png` for the six steps (Results is shot with the step forced open through `win._statepoint` only if a statepoint is supplied with `--statepoint PATH`; otherwise it is skipped and reported as skipped, not as a failure) and then the dialogs. `--mode expert` shoots what the script shoots today.

- [ ] **Step 1: Write the failing test** (append to `tests/test_guided_shell.py`)

```python
def test_screenshot_script_shoots_each_guided_step(tmp_path):
    out = tmp_path / "shots"
    env = {**os.environ, "QT_QPA_PLATFORM": "offscreen"}
    done = subprocess.run([sys.executable, "scripts/gui_screenshots.py", "--theme", "dark",
                           "--mode", "guided", "--out", str(out)], env=env, capture_output=True, text=True)
    assert done.returncode == 0, done.stdout + done.stderr
    for step in ("template", "materials", "geometry", "settings", "run"):
        assert (out / f"guided-{step}.png").stat().st_size > 5_000
```

- [ ] **Step 2: Run** `python -m pytest tests/test_guided_shell.py::test_screenshot_script_shoots_each_guided_step -q` — Expected: FAIL (`unrecognized arguments: --mode`).
- [ ] **Step 3: Implement** `--mode` and `--statepoint` in the script.
- [ ] **Step 4: Run** the same test — Expected: PASS.
- [ ] **Step 5: Regenerate the images.** Run the script for `dark` / `guided` into a scratch directory, **open and look at every PNG** (clipped text, overlapping widgets, an unreadable state, an empty panel are defects to fix before continuing), repeat for `light`. Copy the dark guided shots into `docs/screenshots/`, and `guided-geometry.png` to `docs/screenshots/shell.png` and `renders/gui_shell.png`.
- [ ] **Step 6: Update the docs.** `docs/gui-redesign.md`: add a "Phase 2 (2026-12)" note — guided shell is the default, Expert under View ▸ Mode, Analyze is interim. `README.md`: replace the description of the three-pane window with the guided flow in three or four sentences and point the screenshot at the new `shell.png`.
- [ ] **Step 7: Final check.** Run Task 7 Step 6 again (both modes) plus `tests/test_theme_lint.py`. Expected: all pass.
- [ ] **Step 8: Commit and push** — `git commit -m "Phase 2 guided shell: screenshots and docs"`, then verify `git log origin/main..HEAD --format='%an <%ae> | %cn <%ce>'` shows only `SharpClaw007 <juanquiviri@gmail.com>` and no trailers, then `git push origin main` (the owner's standing rule is to push after each phase).
