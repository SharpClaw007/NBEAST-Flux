# UI Redesign Phase 3 — Analyze Step Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Replace the interim Analyze page with a gallery of the eight analyses, each opening in-pane as a Configure · Run · Result study that saves its settings and reopens with its full result, with one computation running at a time.

**Architecture:** Each analysis dialog's content moves into an `AnalysisPanel` (a `QObject` owning a form widget and a preview widget) that lives in the same file as the dialog; the `QDialog` class stays as a thin `PanelDialog` wrapper that forwards attribute access to its panel, so `MainWindow._open_*` and the existing dialog tests keep working. A `RunArbiter` on `MainWindow` is the single owner of "something is running": the baseline run, the excursion and every panel acquire it, and its `changed` signal drives Run / Stop enablement and the model edit lock. The guided Analyze step is a new `AnalyzePage`: a full-width gallery whose card states come from one pure function, and a study host that puts the open panel's form in the left column and its preview on the right.

**Tech Stack:** Python 3.12, PySide6 6.11 (Qt Widgets, Fusion + generated QSS from `nbeast/gui/theme.py`), pyqtgraph, pytest (offscreen).

**Spec:** `docs/superpowers/specs/2026-12-01-guided-ui-redesign-design.md` — this plan implements §5.3 (all of it), the "one computation at a time" rule, and §7 item 3. §5.4 (expert shell refresh, study panels in the expert settings pane) is Phase 4.

## Global Constraints

- `nbeast.core` stays Qt-free. The only core change in this phase is one additive field, `StudyResult.data` (Task 3). No physics or solver behaviour changes.
- No hex colour literal and no colour in `setStyleSheet` outside `theme.py` (`tests/test_theme_lint.py` enforces it). New QSS rules go in `theme.py`'s sheet template; widgets opt in with `theme.set_role` / `theme.set_prop`.
- Every model edit goes through `Document` / `MainWindow.set_template` / `set_param`, so undo / redo and the stale badge keep working.
- `MainWindow` keeps its public surface and the attributes tests reach (listed in the Phase 2 plan's Global Constraints), plus `_open_sweep`, `_open_moderation`, `_open_poisoning`, `_open_mgxs`, `_open_depletion`, `_open_decay`, `_run_study`, `_store_study_result`, `_active_study`.
- The dialog classes keep their names, constructors (`Dialog(main_window, parent=None)`), the `studyResult` signal, and every attribute an existing test reaches (`run_btn`, `stop_btn`, `status`, `param_combo`, `mode_combo`, `sweep_group`, `search_group`, `knob_combo`, `lo_spin`, `hi_spin`, `batches_spin`, `level_combo`, `download_btn`, `structure_combo`, `steps_spin`, `integrator_combo`, `mode`, `power`, `irr`, `_nd_check`, `_points`, `_last_res`, `_make_builder`, `_critical_crossings`, `_on_knob_changed`, `_config`, `_compute`, `_on_bands`, `_toggle_bands`, `_yield_energy`). Module-level names tests import stay where they are (`poisoning_dialog._PoisonWorker`, `decay_dialog._BandWorker`, `decay_dialog.data_uncertainty`).
- Existing tests keep their assertions. The only tests removed are the two that assert the interim page this phase deletes (`test_interim_analyze_lists_studies_without_keff` in `tests/test_step_pages_run.py`, `test_interim_analyze_opens_the_study_in_expert_mode` in `tests/test_guided_shell.py`); Task 8 replaces them. If any other existing test fails, the code is wrong.
- Honesty information moves with the panel and stays visible: each dialog's intro / caveat text, the depletion "not benchmarked" banner, the poisoning cross-section note, the excursion cautions, uncertainties in tables.
- No analysis result is lost by closing a view, leaving the step or switching mode. Results persist through `StudyStore`.
- Pruning of incompatible saved studies keeps its current behaviour and log message.
- Test command, from the repo root:
  `export PATH=$HOME/miniforge3/envs/nbeast/bin:$PATH QT_QPA_PLATFORM=offscreen OPENMC_CROSS_SECTIONS=$PWD/data/cross_sections.xml; python -m pytest <files> -q`
  Targeted files only; the full suite is run on the owner's request.
- Commits: author and committer `SharpClaw007 <juanquiviri@gmail.com>`, no `Co-Authored-By` or other AI trailer. Work on `main`; commit after each task, push after Task 9.

## Decisions this plan makes (owner may overrule)

1. **The gallery uses the full window width.** With no study open, the Analyze step shows the gallery across the form and preview area (as in the mockup). Opening a study brings back the form-left / preview-right layout.
2. **Configure · Run · Result is a status strip, not navigation.** It shows where the study is (no result yet / running / result shown). The form stays visible in all three, disabled while running, so a result is always shown next to the settings that produced it.
3. **Each study saves its own per-run quality.** The batches and particles controls each dialog has today are saved in the study's `params` (`batches`, `particles`), with today's light defaults.
4. **Activation has no Run button.** It computes instantly on every change, as the dialog does today; its strip always reads Result.
5. **A result says when the model has changed since it was computed.** Each stored study result records the model signature; the open study shows "The model changed since this result was computed." when it differs. The spec does not ask for this; it follows from the anti-goal about hiding honesty information.
6. **The edit lock also refuses programmatic edits.** While anything runs, `set_template`, `set_param`, `load_example`, material selection and undo / redo return without changing the model and say why in the status bar.
7. **Expert mode keeps opening the dialogs** (now wrappers) from a study's Run button until Phase 4 puts the panels in the expert settings pane.
8. **`StudyResult` gains a `data` dict** in `nbeast.core.studies` for what a full result view needs beyond `points` and `scalars` (the mgxs table, the poisoning case k-values). Older projects load with it empty.
9. **⌘R runs the open study when one is open in the guided Analyze step; otherwise the baseline run.** The run bar's Run button is always the baseline run.
10. **Card icons are drawn for NBEAST** like the existing set (`src/nbeast/gui/icons/README.md`), not taken from Lucide.

## Review Focus

1. **Leaving a study while it runs** (back to the gallery, another step, the other mode). The run continues, the run bar keeps showing it, the result is stored, and reopening the study shows it. (Task 8 tests `test_leaving_a_running_study_keeps_it_running`, `test_mode_switch_during_study_run`.)
2. **Stop, failure and window close mid-study.** Stop keeps the points already computed and stores them; a failure and a close both release the arbiter and unlock editing; no thread outlives the window. (Task 3 tests `test_stop_keeps_partial_points`, `test_failed_run_releases_the_arbiter`; Task 8 test `test_closing_the_window_stops_a_running_study`.)
3. **Projects saved before this phase.** A mgxs or poisoning result without `data` shows its summary and "Run again to see the full result."; a study whose saved `parameter` is not in the current template opens on the first parameter instead of failing. (Task 5 test `test_old_results_fall_back_to_summary`, Task 3 test `test_unknown_parameter_falls_back`.)
4. **A result older than the model.** Editing the model after a study ran must not leave the old plot looking current. (Task 8 test `test_result_notes_a_changed_model`.)
5. **Data or an add-on installed while the gallery is open.** After the Data Library closes or the active library changes, the card leaves "Needs data" without a restart. (Task 7 test `test_card_updates_when_data_arrives`.)

## File Structure

| File | Responsibility |
|---|---|
| `src/nbeast/gui/run_arbiter.py` (new) | `RunArbiter`: who is running, how to cancel it. No widgets. |
| `src/nbeast/gui/analysis_state.py` (new) | `AnalysisContext`, `CardState`, `card_states`, card copy. Pure, no Qt widgets. |
| `src/nbeast/gui/analysis_panel.py` (new) | `AnalysisPanel` base, `PreviewFrame`, `PanelDialog`, `jsonable`. |
| `src/nbeast/gui/sweep_dialog.py` | `SweepPanel` (sweep + search); `SweepDialog` becomes a wrapper. Worker and `SweepController` unchanged. |
| `src/nbeast/gui/moderation_dialog.py`, `depletion_dialog.py`, `poisoning_dialog.py`, `mgxs_dialog.py`, `decay_dialog.py` | Same split: `ModerationPanel`, `DepletionPanel`, `PoisoningPanel`, `MgxsPanel`, `DecayPanel` + wrapper. |
| `src/nbeast/gui/excursion_panel.py` (new) | `ExcursionPanel`: the study's fields; runs through `MainWindow`; preview is the existing `ExcursionView`. |
| `src/nbeast/gui/studies.py` | `StudyFieldsForm` factored out of `StudyPane`. |
| `src/nbeast/gui/analyze_page.py` (new) | `AnalysisCard`, `AnalyzeGallery`, `StudyHost`, `AnalyzePage`, `panel_class`. |
| `src/nbeast/gui/step_pages_run.py` | `AnalyzeInterimPage` removed. |
| `src/nbeast/gui/guided_shell.py` | Body stack (gallery / form + preview), analysis preview slot. |
| `src/nbeast/gui/main_window.py` | `arbiter`, edit lock, `analysis_context`, `run_current`, study ↔ tree sync on mode switch. |
| `src/nbeast/gui/run_bar.py` | `start_task`, `set_task`. |
| `src/nbeast/gui/theme.py`, `src/nbeast/gui/icons/` | Roles `chip`, `crumb`, `substep`, card `state`; seven new icons. |
| `src/nbeast/core/studies.py` | `StudyResult.data`. |
| `scripts/gui_screenshots.py` | Shots of the gallery and an open study. |

---

### Task 1: Run arbiter and edit lock

**Files:**
- Create: `src/nbeast/gui/run_arbiter.py`
- Modify: `src/nbeast/gui/main_window.py`
- Test: `tests/test_run_arbiter.py`

**Interfaces:**
- Produces, in `run_arbiter.py`:
  - `class RunArbiter(QObject)` with `changed = Signal(bool)` (busy), properties `busy: bool` and `owner: str | None`
  - `acquire(self, owner: str, cancel: Callable[[], None]) -> bool` — `False`, and nothing changes, when already held
  - `release(self, owner: str) -> None` — no-op unless `owner` holds it
  - `cancel(self) -> None` — calls the holder's `cancel`; no-op when idle
- Produces, on `MainWindow`:
  - `arbiter: RunArbiter`; the baseline run holds it as `"baseline"`, a study as its `study_id`
  - `edit_locked: bool` (property) and `_set_edit_locked(self, locked: bool) -> None`
  - `EDIT_LOCKED_MESSAGE = "Stop the run to edit the model."`

- [ ] **Step 1: Write the failing tests**

```python
def test_acquire_release_cancel():
    arb = RunArbiter(); seen = []; arb.changed.connect(seen.append); hits = []
    assert arb.acquire("a", lambda: hits.append("a")) and arb.busy and arb.owner == "a"
    assert not arb.acquire("b", lambda: hits.append("b"))
    arb.cancel(); assert hits == ["a"]
    arb.release("b"); assert arb.busy            # not the holder
    arb.release("a"); assert not arb.busy and arb.owner is None
    assert seen == [True, False]

def test_baseline_run_locks_editing(win, monkeypatch):      # win: Pin cell, guided
    monkeypatch.setattr(win.controller, "start", lambda *a, **k: None)
    pitch = win.doc.current_params()["pitch"]
    win.start_run()
    assert win.arbiter.owner == "baseline" and win.edit_locked
    assert not win.run_action.isEnabled() and win.stop_action.isEnabled()
    assert not win.guided.pages["geometry"].isEnabled()
    win.set_param("pitch", pitch + 0.1); win.set_template("Godiva")
    assert win.doc.current_params()["pitch"] == pitch and win._template == "Pin cell"
    assert win.statusBar().currentMessage() == win.EDIT_LOCKED_MESSAGE
    win._on_failed("boom")
    assert not win.arbiter.busy and not win.edit_locked and win.run_action.isEnabled()

def test_stop_cancels_whoever_holds_the_arbiter(win):
    hits = []; win.arbiter.acquire("study-002", lambda: hits.append(1))
    win.stop_run(); assert hits == [1]

def test_undo_and_study_run_are_disabled_while_locked(win):
    win.set_param("pitch", 1.5); win.arbiter.acquire("x", lambda: None)
    assert not win._undo_action.isEnabled() and not win._redo_action.isEnabled()
    assert not win.study_pane._run_btn.isEnabled()
    win.arbiter.release("x"); assert win._undo_action.isEnabled() and win.study_pane._run_btn.isEnabled()
```

- [ ] **Step 2: Run** `python -m pytest tests/test_run_arbiter.py -q` — expect failures on the missing module.

- [ ] **Step 3: Implement `RunArbiter`** as specified above.

- [ ] **Step 4: Wire it into `MainWindow`.**
  - `start_run` acquires `"baseline"` with `self.controller.cancel` after its existing refusals and before `controller.start`; `_on_finished` and `_on_failed` release it.
  - `_run_excursion_study` acquires `config.study_id` with `self.excursion_controller.cancel` in place of its two `running` checks; `_on_excursion_finished` / `_on_excursion_failed` release it.
  - `stop_run` calls `self.arbiter.cancel()` and keeps the "Stopping…" status message.
  - `arbiter.changed` → `_on_busy_changed(busy)`: `run_action.setEnabled(not busy)`, `stop_action.setEnabled(busy)`, `_set_edit_locked(busy)`, `stateChanged.emit()`. Delete the scattered `run_action` / `stop_action` `setEnabled` pairs this replaces.
  - `_set_edit_locked` disables: the guided `template`, `materials`, `geometry` and `settings` pages; page 0 of `_settings_stack` (the expert editors); the toolbar template dropdown; the quality combo and batches / particles / seed spins; the undo and redo actions (today the locals `undo_action` / `redo_action` in `_build_menu`; keep them as `self._undo_action` / `self._redo_action`, and since `QUndoStack` re-enables its own actions, lock them by `doc.undo_stack.setActive(not locked)`); `study_pane._run_btn` (the expert study Run button); New / Open project, the Examples menu and Import CAD. Units and theme stay enabled.
  - `set_template`, `set_param`, `load_example` and `_on_material_selected` return early with `statusBar().showMessage(EDIT_LOCKED_MESSAGE)` when locked.

- [ ] **Step 5: Run** `python -m pytest tests/test_run_arbiter.py tests/test_run_stop_buttons.py tests/test_run_bar.py tests/test_guided_shell.py tests/test_excursion_gui.py tests/test_result_freshness.py tests/test_gui_smoke.py -q` — all pass.

- [ ] **Step 6: Commit** — `git commit -m "analyze: one run arbiter; model editing locks while anything runs"`

---

### Task 2: Availability and card states

**Files:**
- Create: `src/nbeast/gui/analysis_state.py`
- Modify: `src/nbeast/gui/main_window.py`
- Test: `tests/test_analysis_state.py`

**Interfaces:**
- Produces, in `analysis_state.py`:
  - `ANALYSIS_KINDS: tuple[str, ...]` — `STUDY_KINDS` keys without `"keff"`, registry order
  - `@dataclass(frozen=True) class AnalysisContext`: `is_cad: bool`, `fixed_source: bool`, `moderated: bool`, `poisons_ready: bool`, `depletion_ready: bool`, `decay_ready: bool`, `saved: dict[str, int]` (kind → number of saved studies)
  - `@dataclass(frozen=True) class CardState`: `kind`, `label`, `question`, `icon`, `status` (`"ready" | "saved" | "needs_data" | "needs_addon" | "not_applicable"`), `status_text`, `reason`, `action` (`"setup" | "new" | "download" | "install" | "why"`), `action_text`
  - `card_states(ctx: AnalysisContext) -> dict[str, CardState]` (keys in `ANALYSIS_KINDS` order)
  - `none_apply(ctx: AnalysisContext) -> str | None` — the one sentence shown above an all-dimmed gallery
- Produces, on `MainWindow`: `analysis_context(self) -> AnalysisContext`; `_analysis_refusal(self, kind: str) -> str | None` (the `reason` when `not_applicable`, else `None`).

Copy and precedence (first match wins):

| Condition | status | status_text | action / action_text | reason |
|---|---|---|---|---|
| `is_cad` | not_applicable | Not for this model | why / Why? | This analysis works on a parametric template, not an imported CAD model. |
| `fixed_source` and `eigenvalue_only` | not_applicable | Not for this model | why / Why? | This analysis needs an eigenvalue (criticality) model; a fixed-source problem has no k-effective. |
| `needs_moderator` and not `moderated` | not_applicable | Not for this model | why / Why? | This analysis needs a moderator, and this model is a bare assembly. |
| `bare_only` and `moderated` | not_applicable | Not for this model | why / Why? | A moderated lattice has no expansion feedback, so the burst model does not apply. Use a bare metal assembly. |
| activation, not `decay_ready` | needs_addon | Needs add-on | install / How to install | Needs the optional radioactivedecay package. |
| depletion, not `depletion_ready` | needs_data | Needs chain data | download / Download… | Needs a depletion chain file. |
| poisoning, not `poisons_ready` | needs_data | Needs Xe/Sm data | download / Download… | Needs Xe-135 and Sm-149 cross sections. |
| `saved[kind] > 0` | saved | `{n} saved` | new / New → | |
| otherwise | ready | Ready | setup / Set up → | |

`none_apply`: for CAD, "These analyses work on a parametric template. Pick one on the Template step to use them."; for fixed source, "These analyses need an eigenvalue model. This is a fixed-source problem, so there is no k-effective to study."; otherwise `None`.

Questions and icons: sweep "How does k change as one parameter varies?" `chart-line`; search "What value of a parameter makes the model exactly critical?" `target`; moderation "How does k respond from voided to flooded?" `droplets`; poisoning "How much reactivity do Xe-135 and Sm-149 cost?" `flask-conical`; mgxs "What few-group constants does this model collapse to?" `table`; depletion "How does k change as the fuel burns?" `flame`; excursion "What happens in a prompt-critical burst?" `zap`; activation "How hot and how radioactive is it after shutdown?" `radiation`. `label` is `STUDY_KINDS[kind].label`.

- [ ] **Step 1: Write the failing tests**

```python
BASE = dict(is_cad=False, fixed_source=False, moderated=True, poisons_ready=True,
            depletion_ready=True, decay_ready=True, saved={})
def ctx(**kw): return AnalysisContext(**{**BASE, **kw})

def test_all_eight_kinds_in_registry_order():
    assert tuple(card_states(ctx())) == ANALYSIS_KINDS == (
        "sweep", "search", "moderation", "poisoning", "mgxs", "depletion", "excursion", "activation")

def test_moderated_lattice():
    st = card_states(ctx())
    assert st["excursion"].status == "not_applicable" and "expansion feedback" in st["excursion"].reason
    assert all(st[k].status == "ready" for k in ANALYSIS_KINDS if k != "excursion")

def test_bare_assembly():
    st = card_states(ctx(moderated=False))
    assert st["excursion"].status == "ready"
    assert st["moderation"].status == st["poisoning"].status == "not_applicable"

def test_fixed_source_and_cad_dim_everything():
    for c in (ctx(fixed_source=True, moderated=False), ctx(is_cad=True)):
        assert all(s.status == "not_applicable" for s in card_states(c).values())
        assert none_apply(c)
    assert none_apply(ctx()) is None

def test_missing_data_and_addon():
    st = card_states(ctx(poisons_ready=False, depletion_ready=False, decay_ready=False))
    assert (st["depletion"].status, st["depletion"].status_text) == ("needs_data", "Needs chain data")
    assert (st["poisoning"].status, st["poisoning"].action) == ("needs_data", "download")
    assert (st["activation"].status, st["activation"].action) == ("needs_addon", "install")

def test_not_applicable_wins_over_missing_data():
    assert card_states(ctx(moderated=False, poisons_ready=False))["poisoning"].status == "not_applicable"

def test_saved_count():
    s = card_states(ctx(saved={"sweep": 2}))["sweep"]
    assert (s.status, s.status_text, s.action) == ("saved", "2 saved", "new")

@pytest.mark.parametrize("template", ["Pin cell", "Godiva", "Shield slab"])
def test_addable_kinds_unchanged(qapp, tmp_path, template):
    # the tree's Add-study list is the same set core.available_kinds gave before
    win = MainWindow(run_root=tmp_path, project_dir=tmp_path / "p"); win.set_template(template)
    eigen = not win._is_fixed_source; moderated = eigen and win._moderated()
    expected = core_studies.available_kinds(eigenvalue=eigen, moderated=moderated)
    applicable = ["keff"] + [k for k, s in card_states(win.analysis_context()).items()
                             if s.status != "not_applicable"]
    assert applicable == expected
```

- [ ] **Step 2: Run** `python -m pytest tests/test_analysis_state.py -q` — expect import failures.
- [ ] **Step 3: Implement `analysis_state.py`** from the table above.
- [ ] **Step 4: Implement `MainWindow.analysis_context`** (`depletion.is_available()`, `decay.is_available()`, `poisons.is_available(self._cross_sections)`, `saved` counted from `self.studies.configs()`) **and `_analysis_refusal`.** `_update_analysis_availability` builds the addable list from `card_states`; `_analysis_needs_template` and the moderator checks in `_open_moderation` / `_open_poisoning` become `_analysis_refusal(kind)` shown in the status bar.
- [ ] **Step 5: Run** `python -m pytest tests/test_analysis_state.py tests/test_gui_moderation.py tests/test_studies.py tests/test_gui_tier4.py -q` — all pass.
- [ ] **Step 6: Commit** — `git commit -m "analyze: one availability function for every analysis kind"`

---

### Task 3: Panel base, dialog wrapper, and the sweep / search panel

**Files:**
- Create: `src/nbeast/gui/analysis_panel.py`
- Modify: `src/nbeast/core/studies.py`, `src/nbeast/gui/sweep_dialog.py`
- Test: `tests/test_analysis_panels.py`, `tests/test_studies.py` (add one test)

**Interfaces:**
- Consumes: `MainWindow.arbiter` (Task 1).
- Produces, in `core/studies.py`: `StudyResult.data: dict = field(default_factory=dict)`, included in `to_dict` / `from_dict` (missing → `{}`).
- Produces, in `analysis_panel.py`:
  - `jsonable(value)` — numpy scalars and arrays, tuples and nested containers to plain JSON types
  - `class AnalysisPanel(QObject)`
    - class attributes `kinds: tuple[str, ...]`, `live: bool = False`
    - signals `studyResult = Signal(object)`, `runningChanged = Signal(bool)`, `progressed = Signal(int, int, str)` (done, total with 0 = unknown, text)
    - `__init__(self, main, kind: str | None = None, parent=None)`; `owner_id: str` (defaults to `f"panel-{id(self)}"`; the host sets it to the study id)
    - widgets: `form: QWidget` (notes, controls, Run / Stop row, `status`), `controls: QWidget` (the part of `form` disabled while running), `preview: QWidget | None`, `export_row: QWidget` (the export buttons), `run_btn`, `stop_btn`, `status: QLabel`
    - `views(self) -> tuple[str, ...]` (subset of `("plot", "table")`), `set_view(self, name: str) -> None`
    - `load_config(self, config: StudyConfig) -> None`, `params(self) -> dict`
    - `load_result(self, result: StudyResult) -> bool` — `True` when the full view was rebuilt, `False` when only the summary could be shown
    - `start(self) -> None`, `cancel(self) -> None`, `stop_and_wait(self) -> None`, property `running: bool`, `phase(self) -> str` (`"run"` while running, else `"result"` if a result is shown, else `"configure"`)
    - for subclasses: `_begin(self) -> bool` (acquires the arbiter as `owner_id` with `self.cancel`; on refusal sets `status` to `"Another computation is running. Stop it or wait for it to finish."` and returns `False`; on success disables `controls`, flips Run / Stop, emits `runningChanged(True)`), `_end(self) -> None` (the reverse, releases), `_emit_result(self, *, ok, summary, scalars=None, points=None, data=None, warnings=None) -> None` (stamps `created_utc`, marks the result shown, emits `studyResult`), `_can_run(self) -> bool` (default `True`)
    - `run_btn` is enabled only when `_can_run()` and the arbiter is idle (the panel follows `main.arbiter.changed`)
  - `class PreviewFrame(QWidget)`: `__init__(self, panel)`; a header with Plot / Table segment buttons (role `segment`; hidden when `len(panel.views()) < 2`) and `panel.export_row` on the right, over `panel.preview`
  - `class PanelDialog(QDialog)`: class attributes `panel_class`, `title: str`, `size: tuple[int, int]`; `__init__(self, main_window, parent=None)`; attributes `main`, `panel`; lays out `panel.form` over `PreviewFrame(panel)`; `__getattr__` / `__setattr__` forward any name the dialog does not own to `panel`; `closeEvent` calls `panel.stop_and_wait()`
- Produces, in `sweep_dialog.py`: `class SweepPanel(AnalysisPanel)` with `kinds = ("sweep", "search")`; `SweepDialog(PanelDialog)`.

`SweepPanel` specifics:
- `kind=None` (the dialog): the Mode combo is shown as today. `kind="sweep"` / `"search"`: the mode is fixed and the combo hidden.
- `params()` keys: `parameter`, `lo`, `hi`, `points`, `target`, `max_evals`, `batches`, `particles`. In search mode `lo` / `hi` are the bracket spins; in sweep mode the range spins (the `STUDY_KINDS` field names).
- `load_config`: a missing or unknown `parameter` selects the first parameter; missing `lo` / `hi` keep the defaults `_on_param_changed` computes; `target`, `max_evals`, `points`, `batches`, `particles` default to today's values (1.0, 12, 7, 60, 1500).
- Result: `points` and `scalars` as today, plus `data = {"parameter": key, "mode": "sweep" | "search", "target", "converged", "n_evals", "bracketed"}`. A stopped sweep emits what it has.
- `load_result`: rebuilds the table, the curve and the target line; `status` shows `result.summary`; Export is enabled when there are points; Apply to model is enabled when `scalars["x"]` is set and `data["parameter"]` is a parameter of the current template. Returns `True`.
- `progressed(i, n, text)` per point for a sweep; `(i, 0, text)` for a search.
- `views()` is `("plot", "table")`.

- [ ] **Step 1: Write the failing tests** (fixture `win`: `MainWindow(run_root=tmp_path, project_dir=tmp_path / "p")` on Pin cell)

```python
def test_study_result_data_round_trips():                    # tests/test_studies.py
    r = StudyResult(ok=True, summary="s", data={"table": {"n_groups": 2}})
    assert StudyResult.from_dict(r.to_dict()).data == {"table": {"n_groups": 2}}
    assert StudyResult.from_dict({"ok": True}).data == {}

def cfg(kind, **params): return StudyConfig(kind=kind, name=kind, params=params, study_id="study-009")

def test_sweep_params_round_trip(win):
    p = SweepPanel(win, "sweep")
    saved = dict(parameter="pitch", lo=1.2, hi=1.6, points=5, target=1.0, max_evals=12,
                 batches=30, particles=400)
    p.load_config(cfg("sweep", **saved)); assert p.params() == saved

def test_empty_params_use_defaults(win):
    p = SweepPanel(win, "sweep"); p.load_config(cfg("sweep"))
    out = p.params()
    assert out["parameter"] == win.spec.parameters[0].key and out["hi"] > out["lo"]
    assert (out["points"], out["batches"], out["particles"]) == (7, 60, 1500)

def test_unknown_parameter_falls_back(win):
    p = SweepPanel(win, "sweep"); p.load_config(cfg("sweep", parameter="radius", lo=5, hi=9))
    assert p.params()["parameter"] == win.spec.parameters[0].key

def test_search_kind_fixes_the_mode_and_prefills(win):
    p = SweepPanel(win, "search"); p.load_config(cfg("search", parameter="pitch", target=0.98, max_evals=9))
    assert p.mode_combo.isHidden() and p.mode_combo.currentIndex() == 1
    assert p.target_spin.value() == 0.98 and p.maxeval_spin.value() == 9

def test_load_result_rebuilds_the_view(win):
    p = SweepPanel(win, "sweep"); p.load_config(cfg("sweep", parameter="pitch"))
    ok = p.load_result(StudyResult(ok=True, summary="3 points swept over Pitch",
        points=[[1.2, 1.31, 0.001], [1.3, 1.36, 0.001], [1.4, 1.39, 0.001]],
        data={"parameter": "pitch", "mode": "sweep"}))
    assert ok and p.table.rowCount() == 3 and p.phase() == "result"
    assert list(p._curve.getData()[0]) == [1.2, 1.3, 1.4] and p.export_btn.isEnabled()

def _started(win, monkeypatch, kind="sweep"):
    p = SweepPanel(win, kind); p.load_config(cfg(kind, parameter="pitch"))
    monkeypatch.setattr(p.controller, "start", lambda *a, **k: None)
    out = []; p.studyResult.connect(out.append); p.start()
    return p, out

def test_run_holds_the_arbiter_and_locks_the_form(win, monkeypatch):
    p, _ = _started(win, monkeypatch)
    assert win.arbiter.owner == p.owner_id and win.edit_locked
    assert not p.controls.isEnabled() and p.stop_btn.isEnabled() and p.phase() == "run"

def test_stop_keeps_partial_points(win, monkeypatch):
    p, out = _started(win, monkeypatch)
    p._on_point(1.2, 1.31, 0.001)
    p._on_finished({"mode": "sweep", "points": [(1.2, 1.31, 0.001)], "stopped": True})
    assert len(out) == 1 and out[0].ok and len(out[0].points) == 1
    assert json.dumps(out[0].to_dict())                     # project-serializable
    assert not win.arbiter.busy and p.controls.isEnabled() and p.phase() == "result"

def test_failed_run_releases_the_arbiter(win, monkeypatch):
    p, out = _started(win, monkeypatch); p._on_failed("no cross sections")
    assert not win.arbiter.busy and out == [] and "no cross sections" in p.status.text()

def test_second_run_is_refused_while_busy(win, monkeypatch):
    p, _ = _started(win, monkeypatch); q = SweepPanel(win, "sweep")
    assert not q.run_btn.isEnabled()
    q.start(); assert win.arbiter.owner == p.owner_id and "Another computation" in q.status.text()

def test_dialog_wrapper_forwards_to_the_panel(win):
    d = SweepDialog(win, parent=win)
    assert d.param_combo is d.panel.param_combo
    d._points = [(1.0, 1.0, 0.0)]; assert d.panel._points == [(1.0, 1.0, 0.0)]
    d.close()
```

- [ ] **Step 2: Run** `python -m pytest tests/test_analysis_panels.py tests/test_studies.py -q` — expect failures.
- [ ] **Step 3: Add `StudyResult.data`.**
- [ ] **Step 4: Implement `analysis_panel.py`** to the interfaces above.
- [ ] **Step 5: Move `SweepDialog`'s content into `SweepPanel`** and make `SweepDialog` a `PanelDialog` (`title = "Parameter sweep / criticality search"`, `size = (760, 640)`). The plot and table become the two pages of `preview`; Apply to model stays in the form's action row; Export CSV goes in `export_row`.
- [ ] **Step 6: Run** `python -m pytest tests/test_analysis_panels.py tests/test_studies.py tests/test_gui_tier3.py tests/test_gui_ultimate.py tests/test_sweep.py tests/test_theme_lint.py -q` — all pass.
- [ ] **Step 7: Commit** — `git commit -m "analyze: analysis panel base; sweep and search move into a panel"`

---

### Task 4: Moderation and depletion panels

**Files:**
- Modify: `src/nbeast/gui/moderation_dialog.py`, `src/nbeast/gui/depletion_dialog.py`
- Test: `tests/test_analysis_panels.py`

**Interfaces:**
- Consumes: `AnalysisPanel`, `PanelDialog` (Task 3).
- Produces: `ModerationPanel` (`kinds = ("moderation",)`), `DepletionPanel` (`kinds = ("depletion",)`); `ModerationDialog` and `DepletionDialog` as `PanelDialog`s with their current titles and sizes.

Specifics:
- `ModerationPanel.params()`: `knob` (`"density"` | `"pitch"`), `lo`, `hi`, `points`, `batches`, `particles`. A saved `knob` the template does not offer falls back to `"density"`. Result adds `data = {"knob": knob}`. `load_result` rebuilds both curves (k and M) from `points`, sets `status` to the summary, enables Export. `views()` is `("plot",)`. The intro paragraph stays at the top of the form.
- `DepletionPanel.params()`: `steps`, `step_days`, `normalization` (`"power"` | `"source-rate"`), `value`, `integrator`, `batches`, `particles`. Result `points` become `(days, k, std)`; `load_result` accepts two- or three-element points (std 0.0 when absent), rebuilds the curve and table, and Export writes from the loaded points. `views()` is `("plot", "table")`. The "not benchmarked" banner stays the first widget of the form, and the result keeps its warning line. `_can_run()` is `False` for a fixed-source model or when `depletion.is_available()` is false, with the reason in `status`.

- [ ] **Step 1: Write the failing tests**

```python
def test_moderation_params_and_reload(win):
    p = ModerationPanel(win, "moderation")
    saved = dict(knob="pitch", lo=1.1, hi=1.9, points=6, batches=40, particles=800)
    p.load_config(cfg("moderation", **saved)); assert p.params() == saved
    assert p.load_result(StudyResult(ok=True, summary="Complete — 2 points",
        points=[[10.0, 0.8, 0.0], [30.0, 1.2, 0.0]], data={"knob": "density"}))
    assert list(p.k_curve.getData()[1]) == [0.8, 1.2] and p.export_btn.isEnabled()

def test_moderation_unknown_knob_falls_back(win):
    p = ModerationPanel(win, "moderation"); p.load_config(cfg("moderation", knob="nope"))
    assert p.params()["knob"] == "density"

def test_depletion_params_and_reload(win):
    p = DepletionPanel(win, "depletion")
    saved = dict(steps=3, step_days=10.0, normalization="source-rate", value=1e16,
                 integrator=p.integrator_combo.itemText(0), batches=20, particles=300)
    p.load_config(cfg("depletion", **saved)); assert p.params() == saved
    assert p.load_result(StudyResult(ok=True, summary="k vs burnup", points=[[0.0, 1.3], [30.0, 1.27]]))
    assert p.table.rowCount() == 2 and list(p._curve.getData()[1]) == [1.3, 1.27]

def test_depletion_keeps_its_honesty_banner(win):
    p = DepletionPanel(win, "depletion")
    assert "not benchmarked" in " ".join(l.text() for l in p.form.findChildren(QLabel))

def test_depletion_finish_stores_std(win):
    p = DepletionPanel(win, "depletion"); out = []; p.studyResult.connect(out.append)
    p._on_finished(SimpleNamespace(error=None, days=[0.0, 30.0], keff=[1.3, 1.27], keff_std=[1e-3, 1e-3]))
    assert out[0].points == [(0.0, 1.3, 1e-3), (30.0, 1.27, 1e-3)] and out[0].warnings
```

- [ ] **Step 2: Run** `python -m pytest tests/test_analysis_panels.py -q` — the new tests fail.
- [ ] **Step 3: Split `ModerationDialog` into `ModerationPanel` + wrapper.**
- [ ] **Step 4: Split `DepletionDialog` into `DepletionPanel` + wrapper.** `_begin` / `_end` replace the Run / Stop toggling; `_teardown` runs before `_end`.
- [ ] **Step 5: Run** `python -m pytest tests/test_analysis_panels.py tests/test_gui_moderation.py tests/test_gui_tier4.py tests/test_studies.py tests/test_theme_lint.py -q` — all pass.
- [ ] **Step 6: Commit** — `git commit -m "analyze: moderation and depletion move into panels"`

---

### Task 5: Poisoning and multigroup panels

**Files:**
- Modify: `src/nbeast/gui/poisoning_dialog.py`, `src/nbeast/gui/mgxs_dialog.py`
- Test: `tests/test_analysis_panels.py`

**Interfaces:**
- Consumes: `AnalysisPanel`, `PanelDialog`, `jsonable` (Task 3).
- Produces: `PoisoningPanel` (`kinds = ("poisoning",)`), `MgxsPanel` (`kinds = ("mgxs",)`); wrappers with current titles and sizes.

Specifics:
- `PoisoningPanel.params()`: `level` (`"saturation"` | `"1e13"` | `"1e14"`, the `STUDY_KINDS` choices; maps to the combo's `None` / `1e13` / `1e14` data), `batches`, `particles`. The result table and its cross-section note are produced by one `_render(k: list[float], sigma: dict)` used by both the finish path and `load_result`. Result adds `data = {"k": [k0, k1, k2], "sigma": sigma}`. `load_result` returns `False` (and shows nothing in the result label) when `data` has no `"k"`. `preview` is the result label; `views()` is `("table",)`. `_can_run()` follows `poisons.is_available`; the Download button stays in the form. `progressed(case_index + 1, 3, text)` per case.
- `MgxsPanel.params()`: `structure`, `domain`, `batches`, `particles`. Result adds `data = {"table": jsonable(table)}`. `load_result` repopulates the grid from `data["table"]`, enables both exports (which write from the loaded table), and returns `False` when there is no table. `views()` is `("table",)`. `_can_run()` is `False` for a fixed-source model, with today's sentence in `status`.

- [ ] **Step 1: Write the failing tests**

```python
TABLE = {"n_groups": 2, "group_edges_eV": [0.0, 0.625, 2e7],
         "group_bounds_eV": [[0.625, 2e7], [0.0, 0.625]], "mgxs_types": ["total", "absorption"],
         "domains": {"fuel": {"total": {"mean": [0.3, 0.5], "std": [0.0, 0.0]},
                              "absorption": {"mean": [0.01, 0.1], "std": [0.0, 0.0]}}}}

def test_poisoning_params_round_trip(win):
    p = PoisoningPanel(win, "poisoning")
    p.load_config(cfg("poisoning", level="1e14", batches=30, particles=500))
    assert p.params() == dict(level="1e14", batches=30, particles=500) and p.level_combo.currentData() == 1e14

def test_poisoning_reload_shows_the_worth_table(win):
    p = PoisoningPanel(win, "poisoning")
    assert p.load_result(StudyResult(ok=True, summary="Xe-135 -2700 pcm",
        data={"k": [1.30, 1.285, 1.24], "sigma": {"sigma_f_u235": 40.0, "sigma_a_xe": 1e6, "sigma_a_sm": 6e4}}))
    text = p.result.text()
    assert "Xe-135 worth" in text and "Spectrum-averaged" in text and "Typical reference" in text

def test_poisoning_finish_stores_case_k(win):
    p = PoisoningPanel(win, "poisoning"); out = []; p.studyResult.connect(out.append)
    p._k = {0: 1.30, 1: 1.285, 2: 1.24}; p._on_finished({"sigma": {}})
    assert out[0].data["k"] == [1.30, 1.285, 1.24] and "xe_worth" in out[0].scalars

def test_mgxs_params_and_reload(win, tmp_path):
    p = MgxsPanel(win, "mgxs")
    saved = dict(structure="CASMO-4", domain="cell", batches=50, particles=700)
    p.load_config(cfg("mgxs", **saved)); assert p.params() == saved
    assert p.load_result(StudyResult(ok=True, summary="2-group constants", data={"table": TABLE}))
    assert p.table.rowCount() == 2 and p.export_csv_btn.isEnabled()
    out = mgxs_gen.export_constants(p._table, str(tmp_path / "x.csv"), fmt="csv"); assert Path(out).exists()

def test_mgxs_table_is_stored_as_plain_json(win):
    assert json.dumps(jsonable({"a": np.float64(1.5), "b": np.arange(2), "c": (1, 2)})) == '{"a": 1.5, "b": [0, 1], "c": [1, 2]}'

def test_old_results_fall_back_to_summary(win):
    old = StudyResult(ok=True, summary="2-group constants for 3 domains", scalars={"n_groups": 2})
    assert MgxsPanel(win, "mgxs").load_result(old) is False
    assert PoisoningPanel(win, "poisoning").load_result(StudyResult(ok=True, summary="Xe")) is False
```

- [ ] **Step 2: Run** `python -m pytest tests/test_analysis_panels.py -q` — the new tests fail.
- [ ] **Step 3: Split `PoisoningDialog` into `PoisoningPanel` + wrapper.**
- [ ] **Step 4: Split `MgxsDialog` into `MgxsPanel` + wrapper.**
- [ ] **Step 5: Run** `python -m pytest tests/test_analysis_panels.py tests/test_gui_moderation.py tests/test_gui_tier4.py tests/test_gui_ultimate.py tests/test_poisons.py tests/test_theme_lint.py -q` — all pass.
- [ ] **Step 6: Commit** — `git commit -m "analyze: poisoning and multigroup panels store and reload their full result"`

---

### Task 6: Activation and excursion panels

**Files:**
- Create: `src/nbeast/gui/excursion_panel.py`
- Modify: `src/nbeast/gui/decay_dialog.py`, `src/nbeast/gui/studies.py`
- Test: `tests/test_analysis_panels.py`

**Interfaces:**
- Consumes: `AnalysisPanel`, `PanelDialog` (Task 3); `MainWindow._run_excursion_study`, `_reload_excursion`, `excursion_controller`, `_active_study`.
- Produces:
  - `DecayPanel` (`kinds = ("activation",)`, `live = True`), attribute `available: bool`; `DecayDialog(PanelDialog)`
  - in `studies.py`: `class StudyFieldsForm(QWidget)` — `set_fields(self, fields: tuple[StudyField, ...], params: dict, param_choices: list[tuple[str, str]]) -> None`, `values(self) -> dict`; `StudyPane` uses it for its form (its `current_params()` and `_editors` keep working)
  - `ExcursionPanel` (`kinds = ("excursion",)`), `preview = None`

Specifics:
- `DecayPanel.params()`: `mode`, `power_mw`, `flux`, `irradiation_days`, `nd_band` (bool). `load_config` sets the controls with signals blocked, then computes once. `phase()` is always `"result"`; `run_btn` and `stop_btn` exist but are hidden. `load_result` returns `True` (the view is already live). When the add-on is missing, `available` is `False` and the form shows today's install message. `views()` is `("plot",)`; no exports. `DecayDialog` loads the active study's config on construction when `main._active_study` is an activation study (today's `_seed_from_config`). `stop_and_wait` tears down the band thread.
- `ExcursionPanel`: the form is a one-line summary (`STUDY_KINDS["excursion"].summary`), a `StudyFieldsForm` for the kind's two fields, Run / Stop and `status`. `start()` saves `params()` to the study through `main.studies`, sets `main._active_study = owner_id` and calls `main._run_excursion_study(config)`; `running` is `main.arbiter.owner == owner_id`; it follows `excursion_controller.progress` (to `status` and `progressed(0, 3, text)`), `finished` and `failed` for `runningChanged`. It does not emit `studyResult` (`MainWindow._on_excursion_finished` stores the result). `load_result` calls `main._reload_excursion(owner_id)` and returns `"keff" in result.scalars`. `cancel()` is `main.excursion_controller.cancel`.

- [ ] **Step 1: Write the failing tests**

```python
def test_decay_params_round_trip_and_live_result(godiva):      # godiva: win on Godiva
    p = DecayPanel(godiva, "activation")
    if not p.available: pytest.skip("radioactivedecay not installed")
    out = []; p.studyResult.connect(out.append)
    saved = dict(mode="Fission products", power_mw=200.0, flux=1e14, irradiation_days=100.0, nd_band=False)
    p.load_config(cfg("activation", **saved))
    assert p.params() == saved and p.phase() == "result" and p.run_btn.isHidden()
    assert out and out[-1].points and not godiva.arbiter.busy

def test_decay_dialog_seeds_from_the_active_study(godiva):
    godiva._add_study("activation")
    sid = next(c.study_id for c in godiva.studies.configs() if c.kind == "activation")
    c = godiva.studies.get(sid); c.params = {"power_mw": 250.0}; godiva.studies.update(c)
    godiva._active_study = sid
    d = DecayDialog(godiva)
    if d.panel.available: assert d.power.value() == 250.0
    d.close()

def test_study_fields_form_round_trip(qapp):
    f = StudyFieldsForm(); f.set_fields(STUDY_KINDS["excursion"].fields, {"system": "Pu", "mass_kg": 12.0}, [])
    assert f.values() == {"system": "Pu", "mass_kg": 12.0}

def test_excursion_panel_runs_through_the_window(godiva, monkeypatch):
    godiva._add_study("excursion")
    sid = next(c.study_id for c in godiva.studies.configs() if c.kind == "excursion")
    monkeypatch.setattr(godiva.excursion_controller, "start", lambda *a, **k: None)
    p = ExcursionPanel(godiva, "excursion"); p.owner_id = sid; p.load_config(godiva.studies.get(sid))
    p.start()
    assert godiva.arbiter.owner == sid and p.running and p.phase() == "run" and p.preview is None
    godiva._on_excursion_failed("boom"); assert not p.running and not godiva.arbiter.busy

def test_excursion_reload_needs_a_saved_run(godiva):
    p = ExcursionPanel(godiva, "excursion"); p.owner_id = "study-404"
    assert p.load_result(StudyResult(ok=True, summary="x")) is False
```

- [ ] **Step 2: Run** `python -m pytest tests/test_analysis_panels.py -q` — the new tests fail.
- [ ] **Step 3: Split `DecayDialog` into `DecayPanel` + wrapper.**
- [ ] **Step 4: Factor `StudyFieldsForm` out of `StudyPane`.**
- [ ] **Step 5: Implement `ExcursionPanel`.**
- [ ] **Step 6: Run** `python -m pytest tests/test_analysis_panels.py tests/test_decay.py tests/test_data_uncertainty.py tests/test_new_features_edge.py tests/test_excursion_gui.py tests/test_studies.py tests/test_scriptability_gui.py tests/test_theme_lint.py -q` — all pass.
- [ ] **Step 7: Commit** — `git commit -m "analyze: activation and excursion panels"`

---

### Task 7: The gallery

**Files:**
- Create: `src/nbeast/gui/analyze_page.py`, seven SVGs in `src/nbeast/gui/icons/` (`target`, `droplets`, `table`, `flame`, `zap`, `radiation`, `arrow-left`)
- Modify: `src/nbeast/gui/theme.py`
- Test: `tests/test_analyze_gallery.py`

**Interfaces:**
- Consumes: `card_states`, `none_apply`, `CardState` (Task 2); `MainWindow.analysis_context`.
- Produces, in `analyze_page.py`:
  - `class AnalysisCard(QFrame)`: `__init__(self, kind: str)`; `set_state(self, state: CardState) -> None`; attributes `icon_label`, `title`, `question`, `status`, `reason` (hidden until Why? is clicked), `action_button`; signal `actionRequested = Signal(str, str)` (kind, action). Role `card`; `theme.set_prop(self, "state", "dimmed")` for `not_applicable`, `"attention"` for `needs_data` / `needs_addon`, `""` otherwise.
  - `class AnalyzeGallery(QWidget)`: `__init__(self, main)`; `refresh(self) -> None`; attributes `heading` ("What else do you want to know?"), `subheading` ("Each analysis is saved in the project with its results."), `banner` (the `none_apply` sentence; hidden when `None`), `studies_label` ("Your studies"), `chips: list[QPushButton]` (role `chip`, text `"<name> · <summary>"` with `"not run yet"` when there is no result, one per saved study except `keff`; the label and row are hidden when there are none), `cards: dict[str, AnalysisCard]` in a four-column grid; signals `studyRequested = Signal(str)` (study id), `newStudyRequested = Signal(str)` (kind)
  - Gallery handling of card actions: `setup` / `new` → `newStudyRequested(kind)`; `download` → `main._open_data_library(focus_category="Depletion" | "Poisons")` then `refresh()`; `install` → `main._warn_selectable("Activation add-on", "Activation and decay heat need the optional radioactivedecay package.\n\nInstall it into NBEAST's environment:\n\n    pip install radioactivedecay\n\nthen restart NBEAST.")`; `why` → toggles the card's `reason`.
- Produces, in `theme.py`: QSS for `QFrame[role="card"][state="dimmed"]` (muted text, no hover), `QFrame[role="card"][state="attention"] QLabel[role="card-status"]` (warning colour), `QPushButton[role="chip"]`, `QLabel[role="crumb"]`, `QLabel[role="substep"]` with `[current="true"]`.

- [ ] **Step 1: Write the failing tests** (fixture `win` on Pin cell)

```python
def test_eight_cards_with_copy(win):
    g = AnalyzeGallery(win); g.refresh()
    assert list(g.cards) == list(ANALYSIS_KINDS)
    c = g.cards["sweep"]
    assert c.title.text() == "Parameter sweep" and c.question.text().endswith("?")
    assert c.status.text() == "Ready" and c.action_button.text() == "Set up →"

def test_inapplicable_card_is_dimmed_and_explains(win):
    g = AnalyzeGallery(win); g.refresh(); c = g.cards["excursion"]
    assert c.property("state") == "dimmed" and c.action_button.text() == "Why?" and c.reason.isHidden()
    c.action_button.click(); assert not c.reason.isHidden() and "expansion feedback" in c.reason.text()

def test_shield_slab_dims_everything_under_one_sentence(win):
    win.set_template("Shield slab"); g = AnalyzeGallery(win); g.refresh()
    assert all(c.property("state") == "dimmed" for c in g.cards.values())
    assert not g.banner.isHidden() and "eigenvalue model" in g.banner.text()

def test_saved_studies_show_as_chips_and_counts(win):
    win._add_study("sweep"); sid = win.studies.configs()[-1].study_id
    win.studies.set_result(sid, StudyResult(ok=True, summary="5 points swept over Pitch"))
    g = AnalyzeGallery(win); g.refresh(); got = []; g.studyRequested.connect(got.append)
    assert [b.text() for b in g.chips] == ["Parameter sweep · 5 points swept over Pitch"]   # no keff chip
    assert g.cards["sweep"].status.text() == "1 saved" and g.cards["sweep"].action_button.text() == "New →"
    g.chips[0].click(); assert got == [sid]

def test_card_asks_for_a_new_study(win):
    g = AnalyzeGallery(win); g.refresh(); got = []; g.newStudyRequested.connect(got.append)
    g.cards["mgxs"].action_button.click(); assert got == ["mgxs"]

def test_card_updates_when_data_arrives(win, monkeypatch):
    from nbeast.core import poisons
    monkeypatch.setattr(poisons, "is_available", lambda *_: False)
    g = AnalyzeGallery(win); g.refresh(); opened = []
    assert g.cards["poisoning"].status.text() == "Needs Xe/Sm data"
    def fake_library(focus_category=None):
        opened.append(focus_category); monkeypatch.setattr(poisons, "is_available", lambda *_: True)
    monkeypatch.setattr(win, "_open_data_library", fake_library)
    g.cards["poisoning"].action_button.click()
    assert opened == ["Poisons"] and g.cards["poisoning"].status.text() == "Ready"

def test_gallery_renders_in_both_themes(win):
    g = AnalyzeGallery(win); g.refresh()
    for name in ("light", "dark"):
        theme.apply(QApplication.instance(), name); g.grab()
```

- [ ] **Step 2: Run** `python -m pytest tests/test_analyze_gallery.py -q` — expect import failures.
- [ ] **Step 3: Draw the seven icons** to the conventions in `src/nbeast/gui/icons/README.md` (24×24, stroke, `currentColor`).
- [ ] **Step 4: Add the QSS roles to `theme.py`.**
- [ ] **Step 5: Implement `AnalysisCard` and `AnalyzeGallery`.** `refresh()` is idempotent: it updates cards in place and rebuilds the chips only when their texts or ids changed.
- [ ] **Step 6: Run** `python -m pytest tests/test_analyze_gallery.py tests/test_theme.py tests/test_theme_lint.py -q` — all pass.
- [ ] **Step 7: Commit** — `git commit -m "analyze: gallery of analysis cards with availability and saved studies"`

---

### Task 8: The Analyze step — open studies in-pane

**Files:**
- Modify: `src/nbeast/gui/analyze_page.py`, `src/nbeast/gui/guided_shell.py`, `src/nbeast/gui/step_pages_run.py`, `src/nbeast/gui/main_window.py`, `src/nbeast/gui/run_bar.py`
- Test: `tests/test_analyze_page.py`, `tests/test_run_bar.py` (add), `tests/test_step_pages_run.py` and `tests/test_guided_shell.py` (remove the two interim tests)

**Interfaces:**
- Consumes: every panel (Tasks 3–6), `AnalyzeGallery` (Task 7), `PreviewFrame` (Task 3), `RunArbiter` (Task 1).
- Produces, in `analyze_page.py`:
  - `panel_class(kind: str) -> type[AnalysisPanel]` — `sweep` and `search` → `SweepPanel`, `moderation` → `ModerationPanel`, `poisoning` → `PoisoningPanel`, `mgxs` → `MgxsPanel`, `depletion` → `DepletionPanel`, `activation` → `DecayPanel`, `excursion` → `ExcursionPanel` (imported lazily)
  - `class StudyHost(QWidget)` — the left column for an open study: `back_button` ("← All analyses"), `crumb` (`"Analyze › <study name>"`), `substeps: dict[str, QLabel]` (keys `configure`, `run`, `result`; the current one has property `current="true"`), the panel's `form`, `note: QLabel` (role `warning`; hidden when empty)
  - `class AnalyzePage(StepPage)` with `key = "analyze"`, `title = "Analyze"`, `intro = ""`:
    - attributes `gallery: AnalyzeGallery`, `host: StudyHost`, `preview_slot: QWidget` (holds the open panel's `PreviewFrame`)
    - `open_id: str | None`, `panel: AnalysisPanel | None` (the open study's)
    - `open_study(self, study_id: str) -> bool`, `new_study(self, kind: str) -> None` (`main._add_study(kind)` then `open_study`), `close_study(self) -> None`, `flush(self) -> None` (saves the open panel's `params()` to its study), `reset(self) -> None` (stops and drops every cached panel, closes the open study), `refresh(self) -> None`
    - signal `layoutChanged = Signal()` — the shell re-reads `open_id` and `panel.preview`
- Produces, on `MainWindow`: `run_current(self) -> None`; `run_bar.start_task(label: str)`, `run_bar.set_task(done: int, total: int, text: str)` on `RunBar`.

Behaviour:
- **Panel lifetime.** `AnalyzePage` keeps one panel per study id for the session. `reset()` runs on `doc.template_changed`, at the start of `_switch_project`, and in `closeEvent` before `guided.stop()`.
- **Opening.** `open_study` creates or reuses the panel (`panel_class(config.kind)(main, config.kind)`, `owner_id = study_id`). For a new panel: `load_config(config)`; if the study has a result, `load_result(result)`; when that returns `False` the note reads `"Run again to see the full result."` and `panel.status` shows `result.summary`. Returns `False` (and stays on the gallery) for an unknown id or a `keff` study.
- **Saving settings.** `flush()` runs on `runningChanged(True)`, in `close_study()`, when the shell leaves the Analyze step, and from `MainWindow._persist_state`.
- **Storing results.** On `panel.studyResult`, the page sets `result.data["model_signature"] = main._current_signature()` and calls `main._store_study_result(study_id, result)`. This is connected for as long as the panel is cached, not only while it is open. `MainWindow._on_excursion_finished` adds the same key to the result it stores.
- **Changed-model note.** In `refresh()`: when the open study's stored `data["model_signature"]` exists and differs from `main._current_signature()`, the note reads `"The model changed since this result was computed."`. The "run again" note takes precedence.
- **Sub-steps.** Follow `panel.phase()`; updated on `runningChanged`, `studyResult` and `refresh()`.
- **Run bar.** `runningChanged(True)` → `run_bar.start_task(study name)`; `progressed` → `run_bar.set_task`; `runningChanged(False)` → `run_bar.finish()`. `start_task` shows the progress bar indeterminate and the label in `batch_label`; `set_task(done, total, text)` sets the range to `(0, total)` (indeterminate when `total == 0`) and the label to `text`. The k-eff readout is left as it is.
- **Shell layout.** `GuidedShell` gets a body stack, `_body`: page 0 is today's splitter, page 1 is `pages["analyze"].gallery` at full width. `preview_stack` gains index 2, `pages["analyze"].preview_slot`. On the Analyze step: no open study → body page 1; open study with a `preview` → body page 0, preview index 2; open study with `preview is None` (excursion) → body page 0, preview index 0 with `main.tabs` on `excursion_view`. The shell's title and intro labels are hidden while a study is open (the crumb replaces them); Back / Next stay. Every other step uses body page 0. `AnalyzeInterimPage` and its import are deleted; `_PAGES` uses `AnalyzePage`.
- **⌘R and the Run button.** `run_action.triggered` connects to `run_current`: in guided mode on the Analyze step with an open, non-live study, `panel.start()`; otherwise `start_run()`. The run bar's Run button is connected to `start_run` directly (give `_make_action_button` an optional `on_click`), still mirroring `run_action`'s enabled state.
- **Mode switch.** `_select_tree_for_step("analyze")` selects the open study's tree node and shows it (`model_tree.select_study`, `_show_study`) when a study is open. `_step_for_tree()` returns `"analyze"` for a selected study node, and `set_mode("guided")` then opens that study (not for the `keff` study, which maps to the Run step as today).
- **Stale gallery.** `AnalyzePage.refresh()` refreshes the gallery when it is showing; `MainWindow._refresh_studies` and `set_active_library` already emit or lead to `stateChanged`.

- [ ] **Step 1: Write the failing tests.** Fixture `win`: the one in `tests/test_guided_shell.py` (Pin cell, guided mode, shown). `page` is `win.guided.pages["analyze"]`, read inside each test. Helpers to write in the test file: `stub(panel)` replaces `panel.controller.start` with a no-op; `reopen(win, tmp_path)` closes the window and returns a new `MainWindow` on the same project directory; `wait_until(predicate, timeout_s)` spins `QApplication.processEvents()` until the predicate holds; `make_run_bar()` (in `tests/test_run_bar.py`) builds a `RunBar` from two buttons, a label and the messages widget from `messages.py`.

```python
def test_gallery_is_full_width_until_a_study_opens(win):
    win.guided.go_to("analyze")
    assert page.open_id is None and win.guided._body.currentWidget() is page.gallery
    page.new_study("sweep")
    sid = page.open_id
    assert win.studies.get(sid).kind == "sweep" and win.guided._body.currentIndex() == 0
    assert win.guided.preview_stack.currentWidget() is page.preview_slot
    assert page.host.crumb.text() == "Analyze › Parameter sweep"
    assert page.host.substeps["configure"].property("current") == "true"
    page.host.back_button.click(); assert page.open_id is None and win.guided._body.currentWidget() is page.gallery

@pytest.mark.parametrize("template,kind", [("Pin cell", k) for k in
    ("sweep", "search", "moderation", "poisoning", "mgxs", "depletion")] + [("Godiva", "excursion"), ("Godiva", "activation")])
def test_every_kind_opens_in_pane(win, template, kind):
    win.set_template(template); win.guided.go_to("analyze"); page.new_study(kind)
    assert page.open_id and kind in page.panel.kinds and page.host.isVisibleTo(win)

def test_excursion_previews_in_the_excursion_view(win):
    win.set_template("Godiva"); win.guided.go_to("analyze"); page.new_study("excursion")
    assert win.guided.preview_stack.currentIndex() == 0 and win.tabs.currentWidget() is win.excursion_view
    assert win.guided.current() == "analyze"

def test_settings_and_result_survive_reopening(win, tmp_path):
    win.guided.go_to("analyze"); page.new_study("sweep"); sid = page.open_id
    page.panel.n_spin.setValue(4); page.panel.batches_spin.setValue(25); page.close_study()
    assert win.studies.get(sid).params["points"] == 4 and win.studies.get(sid).params["batches"] == 25
    win.studies.set_result(sid, StudyResult(ok=True, summary="2 points", points=[[1.2, 1.3, 0.001], [1.3, 1.35, 0.001]],
                                            data={"parameter": "pitch", "mode": "sweep"}))
    win2 = reopen(win, tmp_path); page2 = win2.guided.pages["analyze"]      # close, MainWindow on the same project
    win2.guided.go_to("analyze"); assert page2.open_study(sid)
    assert page2.panel.n_spin.value() == 4 and page2.panel.table.rowCount() == 2
    assert page2.host.substeps["result"].property("current") == "true" and page2.host.note.isHidden()

def test_old_mgxs_result_asks_to_run_again(win):
    win._add_study("mgxs"); sid = win.studies.configs()[-1].study_id
    win.studies.set_result(sid, StudyResult(ok=True, summary="2-group constants for 3 domains"))
    win.guided.go_to("analyze"); page.open_study(sid)
    assert page.host.note.text() == "Run again to see the full result."
    assert "2-group constants" in page.panel.status.text()

def test_result_is_stored_with_the_model_signature(win):
    win.guided.go_to("analyze"); page.new_study("sweep"); sid = page.open_id; stub(page.panel)
    page.panel.start(); page.panel._on_point(1.2, 1.3, 0.001)
    page.panel._on_finished({"mode": "sweep", "points": [(1.2, 1.3, 0.001)], "stopped": False})
    saved = win.studies.get_result(sid)
    assert len(saved.points) == 1 and saved.data["model_signature"] == win._current_signature()

def test_result_notes_a_changed_model(win):
    test_result_is_stored_with_the_model_signature(win)
    assert page.host.note.isHidden()
    win.set_param("pitch", win.doc.current_params()["pitch"] + 0.1); page.refresh()
    assert page.host.note.text() == "The model changed since this result was computed."

def test_leaving_a_running_study_keeps_it_running(win):
    win.guided.go_to("analyze"); page.new_study("sweep"); sid = page.open_id; panel = page.panel; stub(panel)
    panel.start(); page.close_study(); win.guided.go_to("geometry")
    assert win.arbiter.owner == sid and not win.run_bar.progress.isHidden()
    assert not win.guided.pages["geometry"].isEnabled()
    panel._on_point(1.2, 1.3, 0.001); panel._on_finished({"mode": "sweep", "points": [(1.2, 1.3, 0.001)], "stopped": False})
    assert win.studies.get_result(sid).ok and not win.arbiter.busy and win.run_bar.progress.isHidden()
    win.guided.go_to("analyze"); page.open_study(sid); assert page.panel is panel and panel.table.rowCount() == 1

def test_mode_switch_during_study_run(win):
    win.guided.go_to("analyze"); page.new_study("sweep"); sid = page.open_id; stub(page.panel); page.panel.start()
    win.set_mode("expert")
    assert win.arbiter.owner == sid and win.model_tree.currentItem() is not None
    assert win.model_tree.node_kind(win.model_tree.currentItem()) == ("study", sid)
    win.set_mode("guided"); assert win.guided.current() == "analyze" and page.open_id == sid and page.panel.running

def test_stop_in_the_run_bar_stops_the_study(win, monkeypatch):
    win.guided.go_to("analyze"); page.new_study("sweep"); stub(page.panel); page.panel.start()
    hits = []; monkeypatch.setattr(page.panel.controller, "cancel", lambda: hits.append(1))
    win.stop_action.trigger(); assert hits == [1]

def test_cmd_r_runs_the_open_study_and_the_run_button_runs_the_baseline(win, monkeypatch):
    calls = []; monkeypatch.setattr(win, "start_run", lambda: calls.append("baseline"))
    win.guided.go_to("analyze"); page.new_study("sweep")
    monkeypatch.setattr(page.panel, "start", lambda: calls.append("study"))
    win.run_action.trigger(); win.run_button.click(); page.close_study(); win.run_action.trigger()
    assert calls == ["study", "baseline", "baseline"]

def test_template_change_drops_open_studies(win):
    win.guided.go_to("analyze"); page.new_study("sweep"); win.set_template("Godiva")
    assert page.open_id is None and page.panel is None

def test_closing_the_window_stops_a_running_study(win):
    win.guided.go_to("analyze"); page.new_study("sweep"); panel = page.panel; stub(panel); panel.start()
    win.close(); assert not panel.running and not win.arbiter.busy

def test_analyze_page_lists_studies_without_keff(win):           # replaces the interim-page test
    win._add_study("sweep"); win.guided.go_to("analyze")
    assert [b.text().split(" · ")[0] for b in page.gallery.chips] == ["Parameter sweep"]

def test_run_bar_shows_a_task(qapp):                             # tests/test_run_bar.py
    bar = make_run_bar(); bar.start_task("Pitch sweep")
    assert not bar.progress.isHidden() and bar.progress.maximum() == 0 and bar.batch_label.text() == "Pitch sweep"
    bar.set_task(2, 7, "Run 3/7: 1.3"); assert (bar.progress.value(), bar.progress.maximum()) == (2, 7)
    bar.finish(); assert bar.progress.isHidden()
```

One end-to-end test with a real run, with the same skip conditions as the existing run tests in `tests/test_gui_viz.py`:

```python
def test_sweep_runs_from_the_analyze_step_and_persists(win):
    win.guided.go_to("analyze"); page.new_study("sweep"); sid = page.open_id; p = page.panel
    p.n_spin.setValue(2); p.batches_spin.setValue(10); p.particles_spin.setValue(100)
    p.start(); wait_until(lambda: not p.running, timeout_s=180)
    r = win.studies.get_result(sid)
    assert r.ok and len(r.points) == 2 and p.table.rowCount() == 2 and not win.edit_locked
```

- [ ] **Step 2: Run** `python -m pytest tests/test_analyze_page.py tests/test_run_bar.py -q` — expect failures.
- [ ] **Step 3: Add `RunBar.start_task` / `set_task`.**
- [ ] **Step 4: Implement `panel_class`, `StudyHost` and `AnalyzePage`** per Behaviour above.
- [ ] **Step 5: Rework `GuidedShell`** (body stack, preview index 2, `layoutChanged`, flush on leaving the step) **and delete `AnalyzeInterimPage`** with its two tests.
- [ ] **Step 6: Wire `MainWindow`**: `run_current`, the run-bar Run button, `reset()` / `flush()` call sites, the model signature on the excursion result, study ↔ tree sync in `_select_tree_for_step` / `_step_for_tree` / `set_mode`.
- [ ] **Step 7: Run** `python -m pytest tests/test_analyze_page.py tests/test_analyze_gallery.py tests/test_analysis_panels.py tests/test_run_arbiter.py tests/test_run_bar.py tests/test_guided_shell.py tests/test_step_pages.py tests/test_step_pages_run.py tests/test_steps.py tests/test_studies.py tests/test_excursion_gui.py tests/test_run_stop_buttons.py tests/test_theme_lint.py -q` — all pass.
- [ ] **Step 8: Run the existing GUI tests under both modes**, as Phase 2 did: the files above plus `tests/test_gui_smoke.py tests/test_gui_tier3.py tests/test_gui_tier4.py tests/test_gui_ultimate.py tests/test_gui_moderation.py tests/test_stress_gui.py`, once with `NBEAST_UI_MODE=guided` and once with `NBEAST_UI_MODE=expert` — all pass.
- [ ] **Step 9: Commit** — `git commit -m "analyze: studies open in-pane from the Analyze step"`

---

### Task 9: Screenshots, docs, push

**Files:**
- Modify: `scripts/gui_screenshots.py`, `docs/gui-redesign.md`, `README.md`, `docs/screenshots/`

- [ ] **Step 1: Extend `scripts/gui_screenshots.py`.** In guided mode, after the existing steps, shoot `guided-analyze` (the gallery on Pin cell, with one saved sweep study that has a result) and `guided-analyze-sweep` (that study open, result shown). Seed the study and its result through `win.studies` so no transport run is needed. The dialog shots stay.
- [ ] **Step 2: Shoot both themes**: `python scripts/gui_screenshots.py --theme dark --mode guided --out docs/screenshots` and the same with `--theme light --out /tmp/…/light` (scratch). Expected: exit code 0 and no entry in the script's failure list.
- [ ] **Step 3: Look at every new and changed shot in both themes.** Check: card text is readable on dimmed cards; chips do not clip; the open study's form fits the 420 px column without a horizontal scrollbar; plots, the mgxs grid and the poisoning table follow the theme; the depletion banner is visible without scrolling. Fix what is wrong, re-shoot, and commit the fixes separately (`analyze: fixes from the screenshot review`).
- [ ] **Step 4: Update the docs.** `docs/gui-redesign.md`: add a "Phase 3 (2026-12)" note — the Analyze step is the gallery, studies run in-pane, one computation at a time with the edit lock, Expert mode still opens the dialogs until Phase 4; remove the sentence that calls the Analyze step interim. `README.md`: one or two sentences on the Analyze step and the new gallery screenshot.
- [ ] **Step 5: Run the phase's test set once more** (the two commands from Task 8 Steps 7 and 8) — all pass.
- [ ] **Step 6: Commit and push** — `git commit -m "Phase 3 Analyze step: screenshots and docs"`, then `git push origin main`. Confirm `git log -1 --format='%an <%ae> | %cn <%ce>'` prints `SharpClaw007 <juanquiviri@gmail.com>` twice and the message has no trailer.
