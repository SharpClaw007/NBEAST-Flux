# UI Redesign Phase 1 — App-wide Theme: Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Give the existing NBEAST window, dialogs, plots and custom-painted widgets one central theme (dark by default, light variant, switchable live) with no layout changes.

**Architecture:** A new `nbeast/gui/theme.py` owns two palettes with identical keys, a generated stylesheet + `QPalette`, a change notifier, and helpers for widget roles, plot styling and icons. Every other GUI module stops naming colours and asks the theme instead; a lint test enforces that. The current three-pane layout is untouched, so the existing GUI tests keep passing.

**Tech Stack:** Python 3.12, PySide6 (Qt Widgets, Fusion style), pyqtgraph, pyvista/pyvistaqt for the 3D viewport, pytest with `QT_QPA_PLATFORM=offscreen`.

**Spec:** `docs/superpowers/specs/2026-12-01-guided-ui-redesign-design.md` (sections 5.1, 5.6, 7 phase 1). This plan covers Phase 1 only. Phases 2–5 each get their own plan, written when the previous phase has landed, because their interfaces depend on what this phase produces.

## Global Constraints

- `nbeast.core` stays Qt-free and is not modified. No physics or solver changes.
- No layout or behaviour changes in this phase; only appearance and the theme switch.
- Dark is the default theme regardless of the OS setting; light is selectable.
- The accent is `brand.CYAN` (`#35d0ff`); the dark base is `brand.NAVY` (`#0b1e3d`) family.
- Exported reports and figures stay light: `report.py` and `render.py` must not import `theme`.
- After Task 7, no file under `src/nbeast/gui/` except `theme.py`, `brand.py` and `report.py` contains a hex colour literal or passes a colour to `setStyleSheet`.
- Existing test assertions stay. The only test whose assertion changes form is `tests/test_run_stop_buttons.py::test_buttons_exist_and_are_colored` (Task 3) and the void-colour line in `tests/test_geometry_preview.py` (Task 5).
- `MainWindow` is constructed directly by about 210 tests without `app.main()`. Everything must work when `theme.apply()` was never called.
- Tests must never write the user's real `QSettings("NBEAST", "NBEAST")`; theme persistence goes through `theme._settings()`, which tests monkeypatch.
- Run targeted tests only (the files each task names). Do not run the full suite unless a failure cannot be localised.
- Commits are authored as `SharpClaw007 <juanquiviri@gmail.com>` with no AI attribution or co-author trailer. Commit after each task; push to `main` after Task 8.
- Running the tests: `QT_QPA_PLATFORM=offscreen python -m pytest <files> -q` from the repo root, in the project's conda env.

## Review Focus

1. **A window built without `theme.apply()`** (every existing test, and scripts): widgets must still construct and paint; `theme.current()` is dark by default. Pinned in Task 1 and Task 3.
2. **Switching theme while windows, dialogs and plots are open**: everything already on screen recolours, including custom-painted widgets and existing plot curves. Pinned in Tasks 4, 5, 7.
3. **A saved theme name that is not a known palette** (hand-edited or from a future version): the app starts in dark, it does not crash. Pinned in Task 2.
4. **Disabled and status states in dark mode**: disabled buttons, the unavailable-material combo rows, the five freshness badges and the periodic-table cell states must stay readable (contrast ≥ 3:1 for disabled, ≥ 4.5:1 otherwise). Pinned in Tasks 1, 3, 5.
5. **Report export while the app is dark**: the HTML/PDF report and off-screen flux PNG look the same as before. Pinned in Task 7.

---

## File structure

| File | Responsibility |
|---|---|
| `src/nbeast/gui/theme.py` (new) | Palettes, current theme + notifier, stylesheet / `QPalette`, roles, plot helpers, icons, persistence |
| `src/nbeast/gui/icons/*.svg`, `icons/LICENSE` (new) | Vendored Lucide icons (ISC) |
| `tests/test_theme.py` (new) | Unit tests for everything in `theme.py` |
| `tests/test_theme_lint.py` (new) | No colour literals outside the allowed files |
| `scripts/gui_screenshots.py` (new) | Off-screen screenshots of the main window and dialogs in a chosen theme |
| `src/nbeast/gui/app.py` | Calls `theme.apply(app)` |
| Every other `src/nbeast/gui/*.py` with colours | Replace literals with roles / tokens |

---

### Task 1: Palettes and the current theme

**Files:**
- Create: `src/nbeast/gui/theme.py`
- Test: `tests/test_theme.py`

**Interfaces:**
- Produces:
  - `@dataclass(frozen=True) class Palette` with `str` fields `name, bg, bar, panel, field, line, text, muted, disabled, accent, on_accent, selection, selection_text, canvas, good, good_bg, warning, warning_bg, danger, danger_bg, neutral_bg, void, run, stop` and `series: tuple[str, ...]` (6 entries).
  - `DARK: Palette`, `LIGHT: Palette`, `PALETTES: dict[str, Palette]` keyed `"dark"`, `"light"`.
  - `MATERIAL_COLORS: dict[str, str]` and `MATERIAL_FALLBACK: str`, moved verbatim from `geometry_view._CATEGORY_COLORS` / `_FALLBACK` (same in both themes).
  - `current() -> Palette`; `set_current(name: str) -> None` (raises `ValueError` on an unknown name; emits only when the name changes).
  - `notifier() -> ThemeNotifier` where `ThemeNotifier(QObject)` has `changed = Signal(str)`; created lazily so importing `theme` needs no `QApplication`.
  - `color(key: str, alpha: int = 255) -> QColor` for the current palette; `key` is a `Palette` field name.
  - `contrast(a: str, b: str) -> float` (WCAG contrast ratio).

Palette values:

| key | DARK | LIGHT |
|---|---|---|
| bg | `#0d1626` | `#ffffff` |
| bar | `#0a1220` | `#f7f8fa` |
| panel | `#111d31` | `#f5f7fa` |
| field | `#16243b` | `#ffffff` |
| line | `#22324c` | `#dde2e9` |
| text | `#e3eaf4` | `#18212c` |
| muted | `#8fa0b8` | `#5b6676` |
| disabled | `#607088` | `#838e9e` |
| accent | `#35d0ff` | `#097ab7` |
| on_accent | `#04121f` | `#ffffff` |
| selection | `#12344d` | `#e3f4fc` |
| selection_text | `#7fe0ff` | `#075a85` |
| canvas | `#091120` | `#ffffff` |
| good / good_bg | `#4cd08a` / `#12301f` | `#1c7b44` / `#e4f6ea` |
| warning / warning_bg | `#ffb454` / `#3a2a10` | `#9c5900` / `#fbecd2` |
| danger / danger_bg | `#ff6b5e` / `#3b1512` | `#c0392b` / `#fde8e6` |
| neutral_bg | `#1a2a44` | `#e9edf3` |
| void | `#1a2333` | `#f2f2f2` |
| run / stop | `#34c759` / `#ff3b30` | `#34c759` / `#ff3b30` |
| series | `#35d0ff, #ff9f43, #4cd08a, #c792ea, #ff6b5e, #8fa0b8` | `#1f77b4, #e67e22, #2e9d5b, #7b4fb5, #c0392b, #5b6676` |

- [ ] **Step 1: Write the failing tests** in `tests/test_theme.py` (module header as in `tests/test_run_stop_buttons.py`: offscreen env var, `importorskip("PySide6")`, module-scoped `qapp` fixture; add an autouse fixture that calls `theme.set_current("dark")` after each test).

```python
def test_palettes_share_keys_and_are_valid_colours(qapp):
    from dataclasses import fields
    from PySide6.QtGui import QColor
    for p in theme.PALETTES.values():
        for f in fields(p):
            if f.name in ("name", "series"):
                continue
            assert QColor(getattr(p, f.name)).isValid(), (p.name, f.name)
        assert len(p.series) == 6

@pytest.mark.parametrize("name", ["dark", "light"])
def test_contrast_floors(name):
    p = theme.PALETTES[name]
    for surface in (p.bg, p.panel, p.field, p.canvas):
        assert theme.contrast(p.text, surface) >= 7.0
        assert theme.contrast(p.muted, surface) >= 4.5
        assert theme.contrast(p.disabled, surface) >= 3.0
    assert theme.contrast(p.on_accent, p.accent) >= 4.5
    assert theme.contrast(p.selection_text, p.selection) >= 4.5
    for fg, bg in ((p.good, p.good_bg), (p.warning, p.warning_bg), (p.danger, p.danger_bg)):
        assert theme.contrast(fg, bg) >= 4.5

def test_default_is_dark_and_switch_notifies(qapp):
    assert theme.current().name == "dark"
    seen = []
    theme.notifier().changed.connect(seen.append)
    theme.set_current("light"); theme.set_current("light")
    assert theme.current() is theme.LIGHT and seen == ["light"]

def test_unknown_name_raises():
    with pytest.raises(ValueError):
        theme.set_current("solarized")

def test_color_helper(qapp):
    assert theme.color("accent").name() == "#35d0ff"
    assert theme.color("accent", alpha=60).alpha() == 60
```

- [ ] **Step 2: Run** `QT_QPA_PLATFORM=offscreen python -m pytest tests/test_theme.py -q`. Expected: FAIL, `No module named nbeast.gui.theme`.
- [ ] **Step 3: Implement** the Interfaces above. If a contrast test fails, adjust the failing value in the table by lightness only and update the table in this plan.
- [ ] **Step 4: Run** the same command. Expected: PASS.
- [ ] **Step 5: Commit** `theme: palettes, current theme and change notifier`.

---

### Task 2: Applying the theme to the application

**Files:**
- Modify: `src/nbeast/gui/theme.py`, `src/nbeast/gui/app.py:79` (after `QApplication(sys.argv)`)
- Test: `tests/test_theme.py`

**Interfaces:**
- Consumes: Task 1.
- Produces:
  - `build_qpalette(p: Palette) -> QPalette` (Window=`bg`, Base=`field`, AlternateBase=`panel`, Text/WindowText/ButtonText=`text`, Button=`panel`, Highlight=`selection`, HighlightedText=`selection_text`, PlaceholderText=`muted`, and the Disabled group's text roles=`disabled`).
  - `build_stylesheet(p: Palette) -> str` covering: `QMainWindow`, `QDialog`, `QMenuBar`, `QMenu`, `QToolBar`, `QStatusBar`, `QSplitter::handle`, `QTabWidget`/`QTabBar` (pill-style selected tab), `QTreeWidget`/`QListWidget`/`QTableWidget` + `QHeaderView`, `QLineEdit`/`QSpinBox`/`QDoubleSpinBox`/`QComboBox` (6 px radius, `field` background, `accent` focus border), `QPushButton` (6 px radius), `QCheckBox`, `QProgressBar` (`accent` chunk), `QScrollBar` (thin, no arrows), `QToolTip`, `QGroupBox`, and the role selectors below.
  - Roles, set as the dynamic property `role`: `QPushButton[role="primary"]` (`accent`/`on_accent`), `QPushButton[role="run"]` (`run`, white text), `QPushButton[role="stop"]` (`stop`, white text), `QLabel[role="muted"]`, `QLabel[role="caption"]` (muted + 4 px padding), `QLabel[role="good"|"warning"|"danger"]`, `QLabel[role="badge-good"|"badge-warning"|"badge-danger"|"badge-neutral"]` (pill: matching `*_bg` background, 7 px radius, `3px 10px` padding, weight 600), `QFrame[role="card"]` (`panel`, 1 px `line`, 8 px radius), `QLabel[role="banner-warning"]`.
  - `set_role(widget: QWidget, role: str | None) -> None`: sets the property and re-polishes so it takes effect on a live widget.
  - `apply(app: QApplication, name: str | None = None) -> None`: `name=None` means `saved_name()`; sets `set_current`, `app.setStyle("Fusion")`, `app.setPalette`, `app.setStyleSheet`. Re-applies on later calls.
  - `numeric_font(base: QFont | None = None) -> QFont`: the given (or application) font with tabular figures enabled via `QFont.setFeature("tnum", 1)` when the installed Qt has `setFeature`; otherwise returns the font unchanged. The family is never changed: the app uses the system UI font.
  - `_settings() -> QSettings` (`QSettings("NBEAST", "NBEAST")`), `saved_name() -> str` (key `appearance/theme`; any value not in `PALETTES` returns `"dark"`), `save_name(name: str) -> None`.

- [ ] **Step 1: Write the failing tests** (add a fixture `settings(tmp_path, monkeypatch)` that patches `theme._settings` to return `QSettings(str(tmp_path / "s.ini"), QSettings.IniFormat)`; add a module teardown that calls `qapp.setStyleSheet("")`).

```python
@pytest.mark.parametrize("name", ["dark", "light"])
def test_apply_sets_style_palette_and_sheet(qapp, name):
    from PySide6.QtGui import QPalette
    theme.apply(qapp, name)
    p = theme.PALETTES[name]
    assert qapp.style().objectName().lower() == "fusion"
    assert qapp.palette().color(QPalette.Window).name() == p.bg
    assert p.accent in qapp.styleSheet()
    assert theme.current() is p

def test_saved_name_defaults_and_rejects_garbage(settings):
    assert theme.saved_name() == "dark"
    theme._settings().setValue("appearance/theme", "solarized")
    assert theme.saved_name() == "dark"
    theme.save_name("light")
    assert theme.saved_name() == "light"

def test_apply_without_name_uses_saved(qapp, settings):
    theme.save_name("light")
    theme.apply(qapp)
    assert theme.current().name == "light"

def test_set_role_sets_property(qapp):
    from PySide6.QtWidgets import QLabel
    lab = QLabel("x"); theme.set_role(lab, "muted")
    assert lab.property("role") == "muted"

def test_numeric_font_keeps_family(qapp):
    f = theme.numeric_font()
    assert f.family() == qapp.font().family()

def test_stylesheet_has_every_role():
    sheet = theme.build_stylesheet(theme.DARK)
    for role in ("primary", "run", "stop", "muted", "caption", "good", "warning", "danger",
                 "badge-good", "badge-warning", "badge-danger", "badge-neutral", "card",
                 "banner-warning"):
        assert f'role="{role}"' in sheet
```

- [ ] **Step 2: Run** `tests/test_theme.py`. Expected: the six new tests FAIL with `AttributeError`.
- [ ] **Step 3: Implement** the Interfaces. Build the stylesheet from one template string formatted with the palette; no colour appears outside the palette tables.
- [ ] **Step 4: Call** `theme.apply(app)` in `app.main()` immediately after `app.setWindowIcon(...)`.
- [ ] **Step 5: Run** `tests/test_theme.py tests/test_gui_smoke.py`. Expected: PASS.
- [ ] **Step 6: Commit** `theme: Fusion style, palette, stylesheet, roles, persistence`.

---

### Task 3: Roles replace inline styles; lint test with a shrinking allowlist

**Files:**
- Create: `tests/test_theme_lint.py`
- Modify: `main_window.py`, `studies.py`, `welcome.py`, `report_center.py`, `depletion_setup.py`, `messages.py`, `monitor.py` (labels only), `spectrum.py` (caption only), `viewport3d.py` (caption only), `sweep_dialog.py`, `moderation_dialog.py`, `poisoning_dialog.py`, `depletion_dialog.py`, `decay_dialog.py`, `compare_dialog.py` (labels only), `cad_import.py` (labels only) — all under `src/nbeast/gui/`
- Modify: `tests/test_run_stop_buttons.py`

**Interfaces:**
- Consumes: `theme.set_role`, `theme.color`, `theme.notifier` (Tasks 1–2).
- Produces: `MainWindow.run_button` / `stop_button` carry `role` `"run"` / `"stop"`; `_fresh_badge` carries a `badge-*` role.

Mapping for every inline label style:

| Today's inline colour | Becomes |
|---|---|
| `#555`, `#666`, `#888`, `#6b7683` (with padding → `caption`) | `role="muted"` or `role="caption"` |
| `#9c5900`, `#b26a00` | `role="warning"` |
| any red text, `Qt.red` foreground in `messages.py` | `role="danger"` / `theme.color("danger")` |
| the depletion dialog banner | `role="banner-warning"` |
| freshness badge: `none`→`badge-neutral`, `running`→`badge-neutral`, `fresh`→`badge-good`, `stale`→`badge-warning`, `saved`→`badge-neutral` | drop the fg/bg columns from `_FRESHNESS` |
| `_RUN_BUTTON_QSS` / `_STOP_BUTTON_QSS` / `_action_button_qss` | delete; `_make_action_button(action, role, text)` |
| unavailable-material combo rows (`main_window.py:1263`, `QColor("#999")`) | `theme.color("disabled")`, re-set on `notifier().changed` |

- [ ] **Step 1: Write the lint test.**

```python
ALLOWED = {"theme.py", "brand.py", "report.py"}
# Files not migrated yet. Tasks 4 and 5 remove entries; Task 7 asserts it is empty.
PENDING = {"geometry_view.py", "excursion_view.py", "data_library.py", "cad_import.py",
           "compare_dialog.py", "monitor.py", "spectrum.py", "viewport3d.py",
           "sweep_dialog.py", "moderation_dialog.py", "depletion_dialog.py",
           "decay_dialog.py"}
HEX = re.compile(r"""["'][^"']*#[0-9a-fA-F]{3,8}\b""")
NAMED = re.compile(r"""setBackground\(\s*["']\w+["']\)|Qt\.(white|black|red|green|blue|gray|darkGray|lightGray)\b""")

def test_no_colour_literals_outside_theme():
    gui = Path(nbeast.gui.__file__).parent
    bad = [f"{p.name}:{n}" for p in sorted(gui.glob("*.py"))
           if p.name not in ALLOWED | PENDING
           for n, line in enumerate(p.read_text().splitlines(), 1)
           if not line.lstrip().startswith("#") and (HEX.search(line) or NAMED.search(line))]
    assert not bad, bad
```

- [ ] **Step 2: Rewrite** `test_buttons_exist_and_are_colored` so the two hex assertions become:

```python
    assert win.run_button.property("role") == "run"
    assert win.stop_button.property("role") == "stop"
    sheet = theme.build_stylesheet(theme.current())
    assert "#34c759" in sheet and "#ff3b30" in sheet            # system green / red
```

- [ ] **Step 3: Add** to `tests/test_theme.py`:

```python
def test_main_window_builds_without_apply(qapp, tmp_path):
    from nbeast.gui.main_window import MainWindow
    qapp.setStyleSheet("")
    win = MainWindow(run_root=tmp_path, project_dir=tmp_path / "p")
    win.set_template("Pin cell")
    for state, role in (("fresh", "badge-good"), ("stale", "badge-warning"),
                        ("saved", "badge-neutral"), ("none", "badge-neutral")):
        win._set_freshness(state)
        assert win._fresh_badge.property("role") == role
    win.close()
```

- [ ] **Step 4: Run** `tests/test_theme_lint.py tests/test_run_stop_buttons.py tests/test_theme.py`. Expected: lint FAILS listing the files in this task; the other two new assertions FAIL.
- [ ] **Step 5: Migrate** each file in this task per the mapping table. Files that also appear in `PENDING` only have their label styles done here; their plots and painting come later.
- [ ] **Step 6: Run** the three files plus `tests/test_result_freshness.py tests/test_gui_smoke.py tests/test_gui_materials.py tests/test_welcome_report.py tests/test_copyable_errors.py`. Expected: PASS.
- [ ] **Step 7: Commit** `theme: widget roles replace inline label and button styles`.

---

### Task 4: Plots follow the theme

**Files:**
- Modify: `src/nbeast/gui/theme.py`, and the plot code in `monitor.py`, `spectrum.py`, `sweep_dialog.py`, `moderation_dialog.py`, `depletion_dialog.py`, `decay_dialog.py`, `compare_dialog.py`, `excursion_view.py` (plot only), `viewport3d.py`
- Test: `tests/test_theme.py`, `tests/test_theme_lint.py`

**Interfaces:**
- Consumes: Tasks 1–2.
- Produces:
  - `style_plot(plot: pg.PlotWidget) -> None`: background `canvas`, axis lines and tick text `muted`, axis label text `text`; registers the plot (weakly) so it restyles on `notifier().changed`.
  - `bind_pen(item, key: str | int, **pen_kwargs) -> None`: sets `item`'s pen from a palette field name or a `series` index and re-sets it on theme change. `pen_kwargs` pass to `pg.mkPen` (`width`, `style`). Works for curve items and `InfiniteLine`.
  - `bind_symbols(item, key: str | int) -> None`: same for a curve's symbol pen and brush.
  - `brush(key: str | int, alpha: int = 255) -> QBrush`.

Colour mapping for existing plots: the main curve of each plot → series `0`; a second curve → series `1`; "critical" / limit lines (`#c0392b`) → `"danger"`; reference / target dashed lines (`#888`) → `"muted"`; compare A / B → series `0` / `4`; decay heat → `"danger"`, activity → series `0`, its uncertainty band → `brush(0, alpha=60)`; excursion power curve → `"accent"`.

`viewport3d.py`: when an interactor exists, set its background to `theme.current().canvas` on render and on theme change. `render.py` (off-screen export) is not touched.

- [ ] **Step 1: Write the failing tests.**

```python
def test_style_plot_follows_theme(qapp):
    import pyqtgraph as pg
    plot = pg.PlotWidget(); theme.style_plot(plot)
    assert plot.backgroundBrush().color().name() == theme.DARK.canvas
    theme.set_current("light")
    assert plot.backgroundBrush().color().name() == theme.LIGHT.canvas

def test_bind_pen_follows_theme(qapp):
    import pyqtgraph as pg
    plot = pg.PlotWidget(); curve = plot.plot([0, 1], [0, 1])
    theme.bind_pen(curve, 0, width=2)
    assert curve.opts["pen"].color().name() == theme.DARK.series[0]
    theme.set_current("light")
    assert curve.opts["pen"].color().name() == theme.LIGHT.series[0]
    line = plot.addLine(y=1.0); theme.bind_pen(line, "danger")
    assert line.pen.color().name() == theme.LIGHT.danger

def test_dead_plots_do_not_break_switching(qapp):
    import gc, pyqtgraph as pg
    plot = pg.PlotWidget(); theme.style_plot(plot); del plot; gc.collect()
    theme.set_current("light"); theme.set_current("dark")       # must not raise

def test_convergence_monitor_uses_theme(qapp):
    from nbeast.gui.monitor import ConvergenceMonitor
    mon = ConvergenceMonitor()
    assert mon._k_plot.backgroundBrush().color().name() == theme.DARK.canvas
```

- [ ] **Step 2: Run** `tests/test_theme.py`. Expected: the four new tests FAIL.
- [ ] **Step 3: Implement** the helpers; then replace every `setBackground("w")`, `pg.mkPen("#…")`, `pg.mkBrush(...)` and the `pg.setConfigOptions(... foreground="#333")` call in the listed files using the mapping. Remove those files from `PENDING` except `excursion_view.py`, `cad_import.py`, `compare_dialog.py`.
- [ ] **Step 4: Run** `tests/test_theme.py tests/test_theme_lint.py tests/test_gui_viz.py tests/test_gui_moderation.py tests/test_compare.py tests/test_gui_tier3.py tests/test_gui_tier4.py`. Expected: PASS.
- [ ] **Step 5: Commit** `theme: pyqtgraph plots and 3D viewport follow the theme`.

---

### Task 5: Custom-painted widgets follow the theme

**Files:**
- Modify: `geometry_view.py`, `data_library.py` (`_ElementCell`, disk label), `excursion_view.py` (`_CoreGlow`, `_ScaleBar`, `_Gauge`, readouts, verdict), `cad_import.py` (preview label, table cell colours), `compare_dialog.py` (changed-cell highlight) — under `src/nbeast/gui/`
- Modify: `tests/test_geometry_preview.py:69`
- Test: `tests/test_theme.py`, `tests/test_theme_lint.py`

**Interfaces:**
- Consumes: Tasks 1–2; `theme.MATERIAL_COLORS`, `theme.MATERIAL_FALLBACK`.
- Produces: `geometry_view.material_color(key) -> QColor` keeps its signature; void now returns `theme.color("void")`.

Rules:
- A widget that paints reads `theme.color(...)` inside `paintEvent`, and connects `notifier().changed` to `self.update` in `__init__`. No module-level `QColor` constants.
- `geometry_view`: background `canvas`, outlines and divider `line`, labels `text`, secondary labels `muted`, missing-data label `danger`.
- `_ElementCell`: its `_BG` / `_BORDER` status tables become palette lookups (available → `good_bg` / `good`; partial → `warning_bg` / `warning`; missing → `neutral_bg` / `line`; map the existing status keys one-to-one, keeping their meaning). Symbol text `text` when enabled, `disabled` otherwise. The three label font sizes move to the theme stylesheet as `QLabel[role="element-num"|"element-sym"|"element-count"]`. Cells restyle on theme change.
- `_Gauge`: `role="card"`; value `text`; label `muted`. `_ScaleBar` ticks `muted`, marker `danger`. `_CoreGlow` keeps its cyan→white glow but lerps toward `theme.color("text")` instead of `#ffffff`. Verdict colour → `good` / `warning` / `danger` roles.
- Numeric readouts use `theme.numeric_font()`: the gauge values and readout line in `excursion_view.py`, and the k-eff / batch readouts in `monitor.py` and the status bar.
- `compare_dialog` changed cell → `warning_bg` background with `text` foreground. `cad_import` preview label → `role="card"` with `muted` text; per-material table cell backgrounds come from `material_color`, with the cell foreground chosen by `theme.contrast` between black and white.

- [ ] **Step 1: Write the failing tests.**

```python
@pytest.mark.parametrize("name", ["dark", "light"])
def test_geometry_view_paints_theme_background(qapp, name):
    from nbeast.gui.geometry_view import GeometryView
    theme.set_current(name)
    view = GeometryView(); view.resize(300, 200)
    img = view.grab().toImage()
    assert img.pixelColor(2, 2).name() == theme.PALETTES[name].canvas

def test_geometry_view_repaints_on_switch(qapp):
    from nbeast.gui.geometry_view import GeometryView
    view = GeometryView(); view.resize(300, 200)
    theme.set_current("light")
    assert view.grab().toImage().pixelColor(2, 2).name() == theme.LIGHT.canvas

@pytest.mark.parametrize("name", ["dark", "light"])
def test_element_cell_states_are_readable(qapp, name):
    from nbeast.gui import data_library
    theme.set_current(name)
    for status in data_library._ElementCell._BG:           # whatever the status keys are
        fg, bg = data_library.element_cell_colors(status, enabled=True)
        assert theme.contrast(fg, bg) >= 4.5
```

`element_cell_colors(status: str, enabled: bool) -> tuple[str, str]` (symbol colour, background) is a new module-level function in `data_library.py` that `_ElementCell` uses; `_BG` stays as the tuple of status keys.

- [ ] **Step 2: Change** `tests/test_geometry_preview.py:69` to `assert material_color(None).name() == theme.current().void`.
- [ ] **Step 3: Run** `tests/test_theme.py tests/test_geometry_preview.py`. Expected: new tests FAIL.
- [ ] **Step 4: Implement** per the rules. Empty `PENDING` in `tests/test_theme_lint.py`.
- [ ] **Step 5: Run** `tests/test_theme.py tests/test_theme_lint.py tests/test_geometry_preview.py tests/test_data_library.py tests/test_data_library_search.py tests/test_gui_data.py tests/test_excursion_gui.py tests/test_gui_cad.py tests/test_compare.py`. Expected: PASS.
- [ ] **Step 6: Commit** `theme: geometry preview, periodic table, excursion and CAD widgets follow the theme`.

---

### Task 6: Icons

**Needs the owner's OK before starting:** this task downloads about 20 small SVG files from the Lucide project (ISC licence). If that is declined, draw the same set with `QPainter` in `theme.py`, following `brand.py`, and keep the `icon()` signature.

**Files:**
- Create: `src/nbeast/gui/icons/{play,square,box,atom,sliders-horizontal,chart-line,layers,folder-open,save,download,triangle-alert,check,info,sun,moon,search,plus,file-text,database,flask-conical}.svg`, `src/nbeast/gui/icons/LICENSE`
- Modify: `src/nbeast/gui/theme.py`, `pyproject.toml`, `src/nbeast/gui/model_builder.py`, `src/nbeast/gui/main_window.py` (menu actions)
- Test: `tests/test_theme.py`

**Interfaces:**
- Produces: `icon(name: str, key: str = "text", size: int = 16) -> QIcon`. Loads `icons/<name>.svg`, substitutes `currentColor` with the palette colour for `key`, renders at `size` and `2×size`. Unknown name raises `KeyError`. Icons are not cached across theme changes.
- `pyproject.toml` gains `[tool.setuptools.package-data]` with `nbeast = ["gui/icons/*.svg", "gui/icons/LICENSE"]`.

Usage in this phase: top-level and group nodes of `ModelBuilderTree` (Model → `box`, Materials → `atom`, Geometry → `layers`, Settings → `sliders-horizontal`, Studies → `flask-conical`, Results → `chart-line`, Saved runs → `database`) and File-menu actions (Open → `folder-open`, Save → `save`, Report → `file-text`, Data Library → `download`). Tree and menu icons refresh on `notifier().changed`. Run / Stop keep their text glyphs.

- [ ] **Step 1: Write the failing tests.**

```python
def test_icon_tints_with_theme(qapp):
    def dominant(icon):
        img = icon.pixmap(32, 32).toImage()
        cols = [img.pixelColor(x, y) for x in range(32) for y in range(32)]
        return max((c for c in cols if c.alpha() > 200), key=lambda c: c.alpha()).name()
    assert dominant(theme.icon("play", "accent")) == theme.DARK.accent
    theme.set_current("light")
    assert dominant(theme.icon("play", "accent")) == theme.LIGHT.accent

def test_unknown_icon_raises(qapp):
    with pytest.raises(KeyError):
        theme.icon("no-such-icon")

def test_tree_groups_have_icons(qapp, tmp_path):
    from nbeast.gui.main_window import MainWindow
    win = MainWindow(run_root=tmp_path, project_dir=tmp_path / "p")
    win.set_template("Pin cell")
    assert not win.model_tree.topLevelItem(0).icon(0).isNull()
    win.close()
```

- [ ] **Step 2: Run** `tests/test_theme.py`. Expected: new tests FAIL.
- [ ] **Step 3: Vendor** the SVG files and licence, add package data, implement `icon()`, wire the usages.
- [ ] **Step 4: Run** `tests/test_theme.py tests/test_theme_lint.py tests/test_gui_smoke.py tests/test_gui_ultimate.py`, then `pip install -e . --no-deps` and `python -c "from importlib.resources import files; assert (files('nbeast.gui') / 'icons' / 'play.svg').is_file()"`. Expected: PASS, no output.
- [ ] **Step 5: Commit** `theme: bundled icon set, tinted from the palette`.

---

### Task 7: Theme switch, export safety, final lint

**Files:**
- Modify: `src/nbeast/gui/main_window.py` (View menu, near line 223)
- Test: `tests/test_theme.py`, `tests/test_theme_lint.py`

**Interfaces:**
- Produces: `MainWindow.theme_actions: dict[str, QAction]` keyed `"dark"`, `"light"`; checkable, mutually exclusive, in a View ▸ Appearance submenu; the action for `theme.current().name` is checked at construction. Triggering one calls `theme.apply(QApplication.instance(), name)` then `theme.save_name(name)`.

- [ ] **Step 1: Write the failing tests** (use the `settings` fixture from Task 2).

```python
def test_view_menu_switches_theme_live(qapp, tmp_path, settings):
    from PySide6.QtGui import QPalette
    from nbeast.gui.main_window import MainWindow
    win = MainWindow(run_root=tmp_path, project_dir=tmp_path / "p")
    win.set_template("Pin cell")
    assert win.theme_actions["dark"].isChecked()
    win.theme_actions["light"].trigger()
    assert theme.current().name == "light" and theme.saved_name() == "light"
    assert qapp.palette().color(QPalette.Window).name() == theme.LIGHT.bg
    assert win.geometry_view.grab().toImage().pixelColor(2, 2).name() == theme.LIGHT.canvas
    assert win.monitor._k_plot.backgroundBrush().color().name() == theme.LIGHT.canvas
    assert not win.theme_actions["dark"].isChecked()
    win.close()

def test_export_modules_do_not_use_theme():
    import nbeast.gui
    gui = Path(nbeast.gui.__file__).parent
    for name in ("report.py", "render.py"):
        assert "theme" not in (gui / name).read_text()
```

and in `tests/test_theme_lint.py`:

```python
def test_migration_is_complete():
    assert PENDING == set()
```

- [ ] **Step 2: Run** `tests/test_theme.py tests/test_theme_lint.py`. Expected: the switch test FAILS on `theme_actions`.
- [ ] **Step 3: Implement** the submenu.
- [ ] **Step 4: Run** `tests/test_theme.py tests/test_theme_lint.py tests/test_export_report.py tests/test_welcome_report.py tests/test_gui_smoke.py`. Expected: PASS.
- [ ] **Step 5: Commit** `theme: live Dark / Light switch under View ▸ Appearance`.

---

### Task 8: Screenshots, visual check, docs, push

**Files:**
- Create: `scripts/gui_screenshots.py`
- Modify: `docs/gui-redesign.md`, `docs/screenshots/*.png`, `renders/gui_shell.png`

**Interfaces:**
- Produces: `python scripts/gui_screenshots.py --theme {dark,light} --out DIR` writes `shell.png` (Pin cell, Geometry tab), `convergence.png`, `spectrum.png`, `studies.png` (a sweep study selected), `welcome.png`, `data-library.png`, and one PNG per analysis dialog (`sweep`, `moderation`, `poisoning`, `mgxs`, `depletion`, `decay`), using `QT_QPA_PLATFORM=offscreen`, `theme.apply`, a temporary project directory and `widget.grab()`. It runs no simulations and never touches the user's `QSettings`.

- [ ] **Step 1: Write** the script.
- [ ] **Step 2: Run** it for both themes into a scratch directory. Expected: every listed PNG exists in both.
- [ ] **Step 3: Look at every PNG.** Fix anything unreadable, unstyled (stock grey Qt), or clipped, in the stylesheet or the owning widget; re-run. Check specifically: disabled Stop button, greyed result rows in the tree, spin-box arrows, combo popups, table headers, the periodic table, tooltips.
- [ ] **Step 4: Run** the targeted set once more: `tests/test_theme.py tests/test_theme_lint.py tests/test_run_stop_buttons.py tests/test_gui_smoke.py tests/test_gui_ultimate.py tests/test_stress_gui.py tests/test_excursion_gui.py tests/test_gui_cad.py tests/test_gui_data.py`. Expected: PASS.
- [ ] **Step 5: Update docs.** Copy the dark screenshots over `docs/screenshots/` and `renders/gui_shell.png`. In `docs/gui-redesign.md`, mark the "native macOS polish, not a custom theme" decision and principle 5 as superseded by `docs/superpowers/specs/2026-12-01-guided-ui-redesign-design.md`.
- [ ] **Step 6: Commit** `Phase 1 theme: screenshots and docs` and push `main`.

---

## Later phases (each gets its own plan)

2. Guided shell, steps 1–6, run bar, mode switch.
3. Analyze step: gallery, availability function, panel extraction, result restore, single-computation arbiter.
4. Expert shell refresh and test migration off `win.properties`.
5. Welcome and remaining dialogs in both themes, final screenshots, README.
