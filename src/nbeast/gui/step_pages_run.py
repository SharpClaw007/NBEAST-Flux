"""Guided step pages for running: Run settings, Run, Results and the interim Analyze.

Like the model pages (``step_pages``), these are views over ``MainWindow``: they bind
to the window's canonical widgets and actions (``quality_combo``, the spin boxes,
``run_action`` / ``stop_action``) and call its existing entry points, so guided and
expert mode always show and change the same state.

``main_window`` is imported inside functions: it will import the guided shell, which
imports these pages.
"""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QButtonGroup,
    QDoubleSpinBox,
    QFormLayout,
    QFrame,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from . import theme
from .step_pages import StepPage, _label, _section

_SPECTRUM = "spectrum"
_HISTORY_SENTENCE = ("More histories give a smaller uncertainty on k-eff and smoother maps, "
                     "and take proportionally longer.")


def _mw():
    from . import main_window

    return main_window


def _set_quietly(widget, value) -> None:
    if widget.value() == value:
        return
    widget.blockSignals(True)
    try:
        widget.setValue(value)
    finally:
        widget.blockSignals(False)


class SettingsPage(StepPage):
    key = "settings"
    title = "Run settings"
    intro = "Choose how long to simulate: more histories give a more precise answer."

    def __init__(self, main, parent=None):
        super().__init__(main, parent)
        mw = _mw()

        # Quality: one segmented row mirroring main.quality_combo.
        self._layout.addWidget(_section("Quality"))
        row = QHBoxLayout()
        row.setSpacing(0)
        self._quality_group = QButtonGroup(self)
        self._quality_group.setExclusive(True)
        self.quality_buttons: dict[str, QPushButton] = {}
        for name in mw.QUALITY_PRESETS:
            button = QPushButton(name)
            button.setCheckable(True)
            button.setCursor(Qt.PointingHandCursor)
            theme.set_role(button, "segment")
            button.clicked.connect(lambda _c=False, n=name: self._choose_quality(n))
            self._quality_group.addButton(button)
            self.quality_buttons[name] = button
            row.addWidget(button)
        row.addStretch(1)
        self._layout.addLayout(row)

        # Advanced: the exact numbers, collapsed by default.
        self.advanced_toggle = QPushButton("Advanced")
        self.advanced_toggle.setCheckable(True)
        self.advanced_toggle.setChecked(False)
        self.advanced_toggle.toggled.connect(self._on_advanced_toggled)
        self._layout.addWidget(self.advanced_toggle, 0, Qt.AlignLeft)

        self.advanced = QWidget()
        form = QFormLayout(self.advanced)
        form.setContentsMargins(0, 0, 0, 0)
        form.setFieldGrowthPolicy(QFormLayout.AllNonFixedFieldsGrow)
        self.batches = self._bound_spin(main.batches_spin, 10, 100_000)
        self.particles = self._bound_spin(main.particles_spin, 100, 10_000_000, step=1000)
        self.seed = self._bound_spin(main.seed_spin, 1, 2_147_483_647)
        self.dice = QPushButton("🎲")
        self.dice.setFixedWidth(34)
        self.dice.setToolTip("New random seed — an independent realization (needed to average "
                             "or statistically compare runs of the same configuration)")
        self.dice.clicked.connect(lambda: self.main._new_seed())
        seed_row = QWidget()
        seed_layout = QHBoxLayout(seed_row)
        seed_layout.setContentsMargins(0, 0, 0, 0)
        seed_layout.setSpacing(4)
        seed_layout.addWidget(self.seed, 1)
        seed_layout.addWidget(self.dice)
        self.inactive = _label(role="muted", wrap=False)
        self.norm_label = QLabel()
        self.norm = QDoubleSpinBox()
        self.norm.setRange(0.0, 1e24)
        self.norm.setDecimals(1)
        self.norm.setSingleStep(1000.0)
        self.norm.setSpecialValueText("relative (per source n)")
        self.norm.valueChanged.connect(self.main._on_power_changed)
        form.addRow("Batches", self.batches)
        form.addRow("Particles / batch", self.particles)
        form.addRow("Seed", seed_row)
        form.addRow("Inactive batches", self.inactive)
        form.addRow(self.norm_label, self.norm)
        self.advanced.setVisible(False)
        self._layout.addWidget(self.advanced)
        self._layout.addStretch(1)

        main.quality_combo.currentTextChanged.connect(self._sync_quality)
        # Bound methods (not lambdas), so the connections die with the page.
        for canonical in (main.batches_spin, main.particles_spin, main.seed_spin):
            canonical.valueChanged.connect(self._sync_numbers)

        # The preview the shell shows on the right for this step.
        self.preview = QWidget()
        outer = QVBoxLayout(self.preview)
        outer.setContentsMargins(32, 32, 32, 32)
        card = QFrame()
        card.setMaximumWidth(640)
        theme.set_role(card, "card")
        centred = QHBoxLayout()            # no alignment flag: it would drop word-wrap
        centred.addStretch(1)
        centred.addWidget(card, 4)
        centred.addStretch(1)
        outer.addLayout(centred)
        outer.addStretch(1)
        preview_layout = QVBoxLayout(card)
        preview_layout.setContentsMargins(20, 18, 20, 18)
        preview_layout.setSpacing(10)
        preview_layout.addWidget(_section("Histories per preset"))
        self._preset_rows: dict[str, QLabel] = {}
        for name, (b, n) in mw.QUALITY_PRESETS.items():
            label = _label(f"{name} — {b} batches × {n:,} particles = {b * n:,} histories",
                           wrap=False)
            self._preset_rows[name] = label
            preview_layout.addWidget(label)
        preview_layout.addSpacing(4)
        preview_layout.addWidget(_label(_HISTORY_SENTENCE, role="muted"))

    def _bound_spin(self, canonical: QSpinBox, minimum: int, maximum: int, step: int = 1):
        spin = QSpinBox()
        spin.setRange(minimum, maximum)
        spin.setSingleStep(step)
        spin.setValue(canonical.value())
        spin.valueChanged.connect(canonical.setValue)
        return spin

    def _on_advanced_toggled(self, on: bool) -> None:
        self.advanced.setVisible(on)

    def _choose_quality(self, name: str) -> None:
        self.main.quality_combo.setCurrentText(name)   # _apply_quality sets the numbers
        self.refresh()

    def _sync_quality(self, _name: str = "") -> None:
        name = self.main.quality_combo.currentText()
        button = self.quality_buttons.get(name)
        if button is not None and not button.isChecked():
            button.setChecked(True)
        for preset, label in self._preset_rows.items():
            font = label.font()
            font.setBold(preset == name)
            label.setFont(font)
            theme.set_role(label, None if preset == name else "muted")

    def _sync_numbers(self, _value=None) -> None:
        main = self.main
        _set_quietly(self.batches, main.batches_spin.value())
        _set_quietly(self.particles, main.particles_spin.value())
        _set_quietly(self.seed, main.seed_spin.value())
        if main._is_fixed_source:
            self.inactive.setText("0 (not used for a fixed source)")
        else:
            self.inactive.setText(
                f"{_mw()._inactive_for(main.batches_spin.value())} (derived from batches)")

    def refresh(self) -> None:
        main = self.main
        self._sync_quality()
        self._sync_numbers()
        fixed = main._is_fixed_source
        self.norm_label.setText("Source strength (n/s)" if fixed else "Reactor power (W)")
        self.norm.setToolTip(
            "Neutron source rate (n/s) — sets absolute units and reports induced fission "
            "power. 0 = relative maps." if fixed else
            "Fission power used to normalize result maps to absolute units "
            "(n/cm²·s, W/cm³, Sv/h). 0 = relative maps (per source neutron)."
        )
        _set_quietly(self.norm, main._source_strength if fixed else main._power_w)


class RunPage(StepPage):
    key = "run"
    title = "Run"
    intro = "Run the simulation and watch it converge."

    def __init__(self, main, parent=None):
        super().__init__(main, parent)
        self.run_button = main._make_action_button(main.run_action, "run", " ▶  Run ")
        self.stop_button = main._make_action_button(main.stop_action, "stop", " ■  Stop ")
        buttons = QHBoxLayout()
        buttons.addWidget(self.run_button)
        buttons.addWidget(self.stop_button)
        buttons.addStretch(1)
        self._layout.addLayout(buttons)
        self.status = _label(wrap=False)
        font = self.status.font()
        font.setBold(True)
        self.status.setFont(font)
        self.detail = _label(role="muted")
        self.blocked = _label(role="banner-warning")
        self.fixed_note = _label(
            "Fixed-source run — there is no k-eff; the result is the flux and dose maps.",
            role="muted")
        for widget in (self.status, self.detail, self.blocked, self.fixed_note):
            self._layout.addWidget(widget)
        self._layout.addStretch(1)

    def refresh(self) -> None:
        main = self.main
        self.status.setText(main._FRESHNESS[main._freshness][0])
        self.detail.setText(main._fresh_badge.toolTip())
        missing = [] if main._is_cad else main._unavailable_materials()
        if missing:
            names = ", ".join((m.label if m else r.label) for r, m in missing)
            self.blocked.setText(f"Run can't start: {names} need cross-section data. "
                                 "Fix this on the Materials step.")
        self.blocked.setVisible(bool(missing))
        self.fixed_note.setVisible(main._is_fixed_source)


class ResultsPage(StepPage):
    key = "results"
    title = "Results"
    intro = "Pick a field to map, or reload and compare saved runs."

    def __init__(self, main, parent=None):
        super().__init__(main, parent)
        self._three_d: set[str] = set()      # base scores that have a 3D twin
        self._field_rows: list[tuple[str, str]] = []
        self._run_rows: list[tuple[str, str]] = []

        self._layout.addWidget(_section("Fields"))
        self.fields = QListWidget()
        self.fields.itemClicked.connect(lambda item: self.select(item.data(Qt.UserRole)))
        self._layout.addWidget(self.fields)

        row = QHBoxLayout()
        row.setSpacing(0)
        self._dim_group = QButtonGroup(self)
        self._dim_group.setExclusive(True)
        self.dim_buttons: dict[str, QPushButton] = {}
        for key, text in (("2d", "2D slice"), ("3d", "3D")):
            button = QPushButton(text)
            button.setCheckable(True)
            theme.set_role(button, "segment")
            button.clicked.connect(lambda _c=False, on=(key == "3d"): self.set_3d(on))
            self._dim_group.addButton(button)
            self.dim_buttons[key] = button
            row.addWidget(button)
        row.addStretch(1)
        self.dim_buttons["2d"].setChecked(True)
        self._layout.addLayout(row)

        self._layout.addSpacing(6)
        self._layout.addWidget(_section("Saved runs"))
        self.runs = QListWidget()
        self.runs.setSelectionMode(QListWidget.ExtendedSelection)
        self.runs.itemSelectionChanged.connect(self._update_run_buttons)
        self._layout.addWidget(self.runs)
        self.no_runs = _label("No saved runs yet. Every finished run is saved here, to "
                              "reload or compare later.", role="muted")
        self._layout.addWidget(self.no_runs)
        self._run_buttons = QWidget()
        buttons = QHBoxLayout(self._run_buttons)
        buttons.setContentsMargins(0, 0, 0, 0)
        self.load_button = QPushButton("Load")
        self.load_button.setToolTip("Show the selected saved run's results.")
        self.load_button.clicked.connect(self._load)
        self.compare_button = QPushButton("Compare")
        self.compare_button.setToolTip("Compare the two selected saved runs.")
        self.compare_button.clicked.connect(self._compare)
        buttons.addWidget(self.load_button)
        buttons.addWidget(self.compare_button)
        buttons.addStretch(1)
        self._layout.addWidget(self._run_buttons)
        self._layout.addStretch(1)
        self._update_run_buttons()

    # ---- fields -------------------------------------------------------------
    def _current_base(self) -> str | None:
        item = self.fields.currentItem()
        return item.data(Qt.UserRole) if item is not None else None

    def _split(self, score: str | None) -> tuple[str | None, bool]:
        suffix = _mw()._3D_SUFFIX
        if score and score.endswith(suffix):
            return score[: -len(suffix)], True
        return score, False

    def _show_selection(self, base: str | None, is_3d: bool) -> None:
        """Reflect a selection in the list and the 2D / 3D toggle without acting."""
        row = next((i for i in range(self.fields.count())
                    if self.fields.item(i).data(Qt.UserRole) == base), -1)
        self.fields.blockSignals(True)
        self.fields.setCurrentRow(row)
        self.fields.blockSignals(False)
        has_3d = base in self._three_d
        self.dim_buttons["3d"].setEnabled(has_3d)
        self.dim_buttons["2d"].setEnabled(base is not None and base != _SPECTRUM)
        self.dim_buttons["3d" if (is_3d and has_3d) else "2d"].setChecked(True)

    def select(self, score: str) -> None:
        base, is_3d = self._split(score)
        if base not in self._three_d:
            is_3d = False
        self._show_selection(base, is_3d)
        self._apply(base, is_3d)

    def set_3d(self, on: bool) -> None:
        base = self._current_base()
        if base is None:
            return
        on = on and base in self._three_d
        self._show_selection(base, on)
        self._apply(base, on)

    def _apply(self, base: str | None, is_3d: bool) -> None:
        main = self.main
        if base is None:
            return
        if base == _SPECTRUM:
            main.tabs.setCurrentWidget(main.spectrum_view)
            return
        main._on_result_selected(base + _mw()._3D_SUFFIX if is_3d else base)

    def _refresh_fields(self) -> None:
        suffix = _mw()._3D_SUFFIX
        rows: list[tuple[str, str]] = []
        three_d: set[str] = set()
        for label, score in self.main._result_entries():
            if score.endswith(suffix):
                three_d.add(score[: -len(suffix)])
            else:
                rows.append((label, score))
        rows.append(("Neutron spectrum", _SPECTRUM))
        self._three_d = three_d
        if rows != self._field_rows:
            self.fields.blockSignals(True)
            self.fields.clear()
            for label, score in rows:
                item = QListWidgetItem(label)
                item.setData(Qt.UserRole, score)
                self.fields.addItem(item)
            self.fields.blockSignals(False)
            self._field_rows = rows
        current = self.main._current_score
        if current:
            self._show_selection(*self._split(current))
        else:
            self._show_selection(self._current_base(), self.dim_buttons["3d"].isChecked())

    # ---- saved runs ---------------------------------------------------------
    def _selected_run_ids(self) -> list[str]:
        rows = sorted(self.runs.row(item) for item in self.runs.selectedItems())
        return [self.runs.item(r).data(Qt.UserRole) for r in rows]

    def _update_run_buttons(self) -> None:
        n = len(self.runs.selectedItems())
        self.load_button.setEnabled(n == 1)
        self.compare_button.setEnabled(n == 2)

    def _load(self) -> None:
        ids = self._selected_run_ids()
        if len(ids) == 1:
            self.main._load_history_run(ids[0])

    def _compare(self) -> None:
        ids = self._selected_run_ids()
        if len(ids) == 2:
            self.main._compare_history_runs(ids[0], ids[1])

    def _refresh_runs(self) -> None:
        rows = [(record.title(), record.id) for record in getattr(self.main.project, "runs", [])]
        self.runs.setVisible(bool(rows))
        self._run_buttons.setVisible(bool(rows))
        self.no_runs.setVisible(not rows)
        if rows == self._run_rows:
            return
        selected = set(self._selected_run_ids())
        self.runs.blockSignals(True)
        self.runs.clear()
        for title, run_id in rows:
            item = QListWidgetItem(title)
            item.setData(Qt.UserRole, run_id)
            self.runs.addItem(item)
            item.setSelected(run_id in selected)
        self.runs.blockSignals(False)
        self._run_rows = rows
        self._update_run_buttons()

    def refresh(self) -> None:
        self._refresh_fields()
        self._refresh_runs()


class AnalyzeInterimPage(StepPage):
    key = "analyze"
    title = "Analyze"
    intro = "Studies that run the model many times: sweeps, comparisons and transients."

    def __init__(self, main, parent=None):
        super().__init__(main, parent)
        self.note = _label("Analyses run from Expert mode for now. They move into this step "
                           "in the next update.", role="muted")
        self.studies = QListWidget()
        self.open_button = QPushButton("Open in Expert mode")
        self.open_button.clicked.connect(self._open)
        self._rows: list[tuple[str, str]] = []
        self._layout.addWidget(self.note)
        self._layout.addWidget(self.studies)
        self._layout.addWidget(self.open_button, 0, Qt.AlignLeft)
        self._layout.addStretch(1)

    def _open(self) -> None:
        item = self.studies.currentItem()
        study_id = item.data(Qt.UserRole) if item is not None else None
        main = self.main
        main.set_mode("expert")      # added with the guided shell (Task 7)
        if study_id:
            main.model_tree.select_study(study_id)
            main._show_study(study_id)

    def refresh(self) -> None:
        store = self.main.studies
        rows = []
        for config in store.configs():
            if config.kind == "keff":
                continue
            result = store.get_result(config.study_id)
            summary = result.summary if result else "not run yet"
            rows.append((f"{config.name} — {summary}", config.study_id))
        if rows == self._rows:
            return
        current = self.studies.currentItem()
        current_id = current.data(Qt.UserRole) if current is not None else None
        self.studies.clear()
        for text, study_id in rows:
            item = QListWidgetItem(text)
            item.setData(Qt.UserRole, study_id)
            self.studies.addItem(item)
            if study_id == current_id:
                self.studies.setCurrentItem(item)
        self._rows = rows
