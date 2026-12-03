"""Parameter sweep & criticality search — turn the k-eff button into an instrument.

Pick one model parameter and either:

* **Sweep** it over a range and watch k-effective respond, or
* **Criticality search** for the value that drives k to a target (default 1.0).

Each evaluation is a full OpenMC eigenvalue run, executed sequentially on a worker
thread so the dialog stays responsive and cancellable. The search *numerics* live in
:mod:`nbeast.core.sweep`; this module drives the runs and plots the result.
"""

from __future__ import annotations

from pathlib import Path

import pyqtgraph as pg
from PySide6.QtCore import QObject, Qt, QThread, Signal, Slot
from PySide6.QtWidgets import (
    QComboBox,
    QDoubleSpinBox,
    QFileDialog,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QPushButton,
    QSizePolicy,
    QSpinBox,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
)

from .analysis_panel import AnalysisPanel, PanelDialog

from nbeast.core.runner import Runner
from nbeast.core.sweep import CriticalitySearch, sweep_values
from . import theme


# ---- off-thread driver ----------------------------------------------------
class _SweepWorker(QObject):
    point = Signal(float, float, float)   # x, keff, keff_std
    progress = Signal(str)
    finished = Signal(object)             # summary dict
    failed = Signal(str)

    def __init__(self, plan, builder, run_root, cross_sections):
        super().__init__()
        self._plan = plan          # ("sweep", values) | ("search", CriticalitySearch)
        self._builder = builder
        self._run_root = Path(run_root)
        self._cross_sections = cross_sections
        self._runner: Runner | None = None
        self._stop = False

    @Slot()
    def run(self) -> None:
        try:
            mode, payload = self._plan
            if mode == "sweep":
                self._run_sweep(payload)
            else:
                self._run_search(payload)
        except Exception as exc:  # noqa: BLE001
            self.failed.emit(str(exc))

    def _evaluate(self, x: float, index: int, quality: int = 1) -> tuple[float, float] | None:
        """Evaluate k at one parameter value, or None if it couldn't be run (an
        invalid configuration builds/fails without killing the whole sweep).
        ``quality`` multiplies the per-run particle count (variance-aware search
        refinement); builders that don't take it are called plain."""
        try:
            self._runner = Runner(cross_sections=self._cross_sections)
            try:
                model = self._builder(x, quality) if quality > 1 else self._builder(x)
            except TypeError:
                model = self._builder(x)
            result = self._runner.run(model, self._run_root / f"pt{index:03d}")
        except Exception as exc:  # noqa: BLE001 — bad config for this point only
            self.progress.emit(f"Skipped {x:g}: {exc}")
            return None
        if result.error or result.cancelled or result.keff is None:
            return None
        return float(result.keff), float(result.keff_std or 0.0)

    def _run_sweep(self, values) -> None:
        points = []
        for i, x in enumerate(values):
            if self._stop:
                break
            self.progress.emit(f"Run {i + 1}/{len(values)}: {x:g}")
            ev = self._evaluate(x, i)
            if ev is None:
                if self._stop:
                    break
                continue  # skip a point that couldn't be evaluated, keep going
            k, std = ev
            points.append((x, k, std))
            self.point.emit(x, k, std)
        self.finished.emit({"mode": "sweep", "points": points, "stopped": self._stop})

    def _run_search(self, search: CriticalitySearch) -> None:
        i = 0
        failed = False
        while not self._stop:
            x = search.propose()
            if x is None:
                break
            quality = search.particles_factor()   # variance-aware: σ shrinks with bracket
            self.progress.emit(
                f"Search eval {i + 1}: {x:g}"
                + (f" (particles ×{quality})" if quality > 1 else "")
            )
            ev = self._evaluate(x, i, quality)
            if ev is None:
                failed = not self._stop  # an unevaluable point breaks the search
                break
            k, std = ev
            search.submit(x, k, std)               # σ travels with k — never discarded
            self.point.emit(x, k, std)
            i += 1
        summary = dict(search.solution)
        summary["mode"] = "search"
        summary["stopped"] = self._stop
        summary["failed"] = failed
        self.finished.emit(summary)

    def cancel(self) -> None:
        self._stop = True
        if self._runner is not None:
            self._runner.cancel()


class SweepController(QObject):
    point = Signal(float, float, float)
    progress = Signal(str)
    finished = Signal(object)
    failed = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._thread: QThread | None = None
        self._worker: _SweepWorker | None = None

    @property
    def running(self) -> bool:
        return self._thread is not None

    def start(self, plan, builder, run_root, cross_sections) -> None:
        if self.running:
            return
        self._thread = QThread()
        self._worker = _SweepWorker(plan, builder, run_root, cross_sections)
        self._worker.moveToThread(self._thread)
        self._thread.started.connect(self._worker.run)
        self._worker.point.connect(self.point)
        self._worker.progress.connect(self.progress)
        self._worker.finished.connect(self._finish)
        self._worker.failed.connect(self._fail)
        self._thread.start()

    @Slot(object)
    def _finish(self, summary) -> None:
        self._teardown()
        self.finished.emit(summary)

    @Slot(str)
    def _fail(self, message) -> None:
        self._teardown()
        self.failed.emit(message)

    def _teardown(self) -> None:
        if self._thread is not None:
            self._thread.quit()
            self._thread.wait()
        self._worker = None
        self._thread = None

    def cancel(self) -> None:
        if self._worker is not None:
            self._worker.cancel()

    def stop_and_wait(self) -> None:
        self.cancel()
        if self._thread is not None:
            self._thread.quit()
            self._thread.wait(10_000)
        self._worker = None
        self._thread = None


# ---- panel -----------------------------------------------------------------
class SweepPanel(AnalysisPanel):
    """Parameter sweep and criticality search. ``kind=None`` (the dialog) shows the
    Mode combo; ``kind="sweep"`` / ``"search"`` fixes the mode and hides it."""

    kinds = ("sweep", "search")

    def __init__(self, main, kind: str | None = None, parent=None):
        self._points: list[tuple[float, float, float]] = []
        self._critical_value: float | None = None
        self._target: float | None = None
        self._n_total = 0
        spec = main.spec
        self._params = list(spec.parameters) if spec is not None else []
        super().__init__(main, kind, parent)
        self.controller = SweepController(self)
        self.controller.point.connect(self._on_point)
        self.controller.progress.connect(self._on_progress)
        self.controller.finished.connect(self._on_finished)
        self.controller.failed.connect(self._on_failed)
        if kind in ("sweep", "search"):
            self.mode_combo.setCurrentIndex(1 if kind == "search" else 0)
            self.mode_combo.hide()
            self._mode_label.hide()
        self._on_param_changed()
        self._on_mode_changed()

    # ---- UI ---------------------------------------------------------------
    @staticmethod
    def _compact_form() -> QFormLayout:
        form = QFormLayout()
        form.setFieldGrowthPolicy(QFormLayout.FieldsStayAtSizeHint)  # don't stretch fields
        form.setLabelAlignment(Qt.AlignRight)
        form.setContentsMargins(10, 8, 10, 8)
        form.setHorizontalSpacing(10)
        form.setVerticalSpacing(6)
        return form

    @staticmethod
    def _hug(group: QGroupBox) -> QGroupBox:
        group.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Maximum)  # hug content
        return group

    def _build(self) -> None:
        layout = self._controls_layout

        # --- setup row: parameter + mode side by side ---
        top = QHBoxLayout()
        self.param_combo = QComboBox()
        for p in self._params:
            self.param_combo.addItem(f"{p.label} ({p.unit})" if p.unit else p.label, p.key)
        self.param_combo.currentIndexChanged.connect(self._on_param_changed)
        self.mode_combo = QComboBox()
        self.mode_combo.addItems(["Sweep", "Criticality search"])
        self.mode_combo.currentIndexChanged.connect(self._on_mode_changed)
        top.addWidget(QLabel("Parameter:"))
        top.addWidget(self.param_combo, 1)
        top.addSpacing(16)
        self._mode_label = QLabel("Mode:")
        top.addWidget(self._mode_label)
        top.addWidget(self.mode_combo, 1)
        layout.addLayout(top)

        # --- mode-specific inputs (only one visible at a time). Side by side in the
        # dialog; stacked in the guided column, which is too narrow for both. ---
        mode_row = QHBoxLayout() if self.kind is None else QVBoxLayout()
        mode_row.addWidget(self._build_sweep_group())
        mode_row.addWidget(self._build_search_group())
        mode_row.addWidget(self._build_quality_group())
        layout.addLayout(mode_row)

        # --- actions: Run / Stop (base) + Apply to model; Export goes on the preview ---
        self.apply_btn = QPushButton("Apply to model")
        self.apply_btn.setEnabled(False)
        self.apply_btn.clicked.connect(self._apply_critical)
        self._action_row.addWidget(self.apply_btn)
        self.export_btn = QPushButton("Export CSV")
        self.export_btn.setEnabled(False)
        self.export_btn.clicked.connect(self._export_csv)
        self._export_layout.addWidget(self.export_btn)

        # --- results: plot and table, the two views of the preview ---
        self.plot = pg.PlotWidget()
        theme.style_plot(self.plot)
        self.plot.setLabel("left", "k-effective")
        self.plot.showGrid(x=True, y=True, alpha=0.25)
        self._curve = self.plot.plot([], [], symbol="o", symbolSize=7)
        theme.bind_pen(self._curve, 0, width=2)
        theme.bind_symbols(self._curve, 0)

        self.table = QTableWidget(0, 3)
        self.table.setHorizontalHeaderLabels(["parameter", "k-effective", "± pcm"])
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.table.verticalHeader().setVisible(False)
        self._make_preview({"plot": self.plot, "table": self.table})

    def _build_sweep_group(self) -> QGroupBox:
        self.sweep_group = QGroupBox("Sweep range")
        form = self._compact_form()
        self.sweep_group.setLayout(form)
        self.lo_spin = QDoubleSpinBox()
        self.hi_spin = QDoubleSpinBox()
        for s in (self.lo_spin, self.hi_spin):
            s.setDecimals(4)
            s.setRange(-1e9, 1e9)
        self.n_spin = QSpinBox()
        self.n_spin.setRange(2, 50)
        self.n_spin.setValue(7)
        form.addRow("From:", self.lo_spin)
        form.addRow("To:", self.hi_spin)
        form.addRow("Points:", self.n_spin)
        return self._hug(self.sweep_group)

    def _build_search_group(self) -> QGroupBox:
        self.search_group = QGroupBox("Criticality search")
        form = self._compact_form()
        self.search_group.setLayout(form)
        self.target_spin = QDoubleSpinBox()
        self.target_spin.setDecimals(4)
        self.target_spin.setRange(0.1, 5.0)
        self.target_spin.setValue(1.0)
        self.blo_spin = QDoubleSpinBox()
        self.bhi_spin = QDoubleSpinBox()
        for s in (self.blo_spin, self.bhi_spin):
            s.setDecimals(4)
            s.setRange(-1e9, 1e9)
        self.maxeval_spin = QSpinBox()
        self.maxeval_spin.setRange(3, 30)
        self.maxeval_spin.setValue(12)
        form.addRow("Target k:", self.target_spin)
        form.addRow("Bracket from:", self.blo_spin)
        form.addRow("Bracket to:", self.bhi_spin)
        form.addRow("Max evaluations:", self.maxeval_spin)
        return self._hug(self.search_group)

    def _build_quality_group(self) -> QGroupBox:
        group = QGroupBox("Per-run quality")
        group.setToolTip("Each point is a full transport run — kept light for speed.")
        form = self._compact_form()
        group.setLayout(form)
        self.batches_spin = QSpinBox()
        self.batches_spin.setRange(10, 100_000)
        self.batches_spin.setValue(60)
        self.particles_spin = QSpinBox()
        self.particles_spin.setRange(100, 10_000_000)
        self.particles_spin.setSingleStep(500)
        self.particles_spin.setValue(1500)
        form.addRow("Batches:", self.batches_spin)
        form.addRow("Particles/batch:", self.particles_spin)
        return self._hug(group)

    # ---- settings ---------------------------------------------------------
    def _is_search(self) -> bool:
        return self.mode_combo.currentIndex() == 1

    def params(self) -> dict:
        p = self._current_param()
        search = self._is_search()
        return {
            "parameter": p.key if p is not None else None,
            "lo": (self.blo_spin if search else self.lo_spin).value(),
            "hi": (self.bhi_spin if search else self.hi_spin).value(),
            "points": self.n_spin.value(),
            "target": self.target_spin.value(),
            "max_evals": self.maxeval_spin.value(),
            "batches": self.batches_spin.value(),
            "particles": self.particles_spin.value(),
        }

    def _apply_params(self, params: dict) -> None:
        keys = [p.key for p in self._params]
        key = params.get("parameter")
        known = key in keys
        index = keys.index(key) if known else 0
        self.param_combo.blockSignals(True)
        self.param_combo.setCurrentIndex(index)
        self.param_combo.blockSignals(False)
        self._on_param_changed()                  # the defaults for this parameter
        search = self._is_search()
        if known:
            lo_spin, hi_spin = ((self.blo_spin, self.bhi_spin) if search
                                else (self.lo_spin, self.hi_spin))
            if params.get("lo") is not None:
                lo_spin.setValue(float(params["lo"]))
            if params.get("hi") is not None:
                hi_spin.setValue(float(params["hi"]))
        self.target_spin.setValue(float(params.get("target", 1.0)))
        self.maxeval_spin.setValue(int(params.get("max_evals", 12)))
        self.n_spin.setValue(int(params.get("points", 7)))
        self.batches_spin.setValue(int(params.get("batches", 60)))
        self.particles_spin.setValue(int(params.get("particles", 1500)))

    # ---- reactions --------------------------------------------------------
    def _current_param(self):
        index = self.param_combo.currentIndex()
        return self._params[index] if 0 <= index < len(self._params) else None

    def _on_param_changed(self) -> None:
        p = self._current_param()
        if p is None:
            return
        cur = self.main._param_values[self.main._template].get(p.key, p.default)
        lo = max(p.minimum, cur * 0.7)
        hi = min(p.maximum, cur * 1.3 if cur > 0 else cur + 1.0)
        if hi <= lo:
            lo, hi = p.minimum, p.maximum
        for s in (self.lo_spin, self.hi_spin, self.blo_spin, self.bhi_spin):
            s.setDecimals(p.decimals if p.kind == "float" else 0)
            s.setSingleStep(p.step)
        self.lo_spin.setValue(lo)
        self.hi_spin.setValue(hi)
        self.blo_spin.setValue(p.minimum)
        self.bhi_spin.setValue(p.maximum)
        # Put the unit in the label text — passing it as a pyqtgraph `units` triggers
        # SI-prefix rescaling (0.1 wt% -> "100 milli-wt%"), which is nonsense here.
        self.plot.setLabel("bottom", f"{p.label} ({p.unit})" if p.unit else p.label)

    def _on_mode_changed(self) -> None:
        is_search = self._is_search()
        self.search_group.setVisible(is_search)
        self.sweep_group.setVisible(not is_search)

    # ---- run --------------------------------------------------------------
    def _make_builder(self):
        from .main_window import _inactive_for

        main = self.main
        spec = main.spec
        p = self._current_param()
        base = dict(main._param_values[main._template])
        mats = dict(main._material_values[main._template])
        batches = self.batches_spin.value()
        particles = self.particles_spin.value()
        inactive = _inactive_for(batches)
        seed = main.seed_spin.value()

        def builder(x: float, quality: int = 1):
            params = dict(base)
            params[p.key] = int(round(x)) if p.kind == "int" else x
            return spec.build(batches=batches, particles=particles * int(quality),
                              inactive=inactive, seed=seed, **mats, **params)

        return builder

    def _can_run(self) -> bool:
        return self._current_param() is not None

    def _start(self) -> None:
        if self.controller.running:
            return
        p = self._current_param()
        if self._is_search():  # criticality search
            try:
                search = CriticalitySearch(
                    self.blo_spin.value(), self.bhi_spin.value(),
                    target=self.target_spin.value(),
                    max_evals=self.maxeval_spin.value(),
                    x_min=p.minimum, x_max=p.maximum,
                )
            except ValueError as exc:
                self.status.setText(f"Invalid bracket: {exc}")
                return
            plan = ("search", search)
            target = self.target_spin.value()
            n_total = 0
        else:
            values = sweep_values(self.lo_spin.value(), self.hi_spin.value(), self.n_spin.value())
            plan = ("sweep", values)
            target = None
            n_total = len(values)
        if not self._begin():
            return
        self._target = target
        self._n_total = n_total
        self._reset_results()
        self.status.setText("Starting…")
        self.controller.start(
            plan, self._make_builder(),
            self.main._run_root / "sweep", self.main._cross_sections,
        )

    def cancel(self) -> None:
        self.controller.cancel()

    def _stop_worker(self) -> None:
        self.controller.stop_and_wait()

    def _reset_results(self) -> None:
        self._points = []
        self._critical_value = None
        self.apply_btn.setEnabled(False)
        self.export_btn.setEnabled(False)
        self.table.setRowCount(0)
        self._curve.setData([], [])
        for item in list(self.plot.items()):
            if isinstance(item, pg.InfiniteLine):
                self.plot.removeItem(item)
        if self._target is not None:
            theme.bind_pen(self.plot.addLine(y=self._target), "muted", style=Qt.DashLine)

    def _add_row(self, x: float, k: float, std: float) -> None:
        row = self.table.rowCount()
        self.table.insertRow(row)
        self.table.setItem(row, 0, QTableWidgetItem(f"{x:g}"))
        self.table.setItem(row, 1, QTableWidgetItem(f"{k:.5f}"))
        self.table.setItem(row, 2, QTableWidgetItem(f"{std * 1e5:.0f}"))

    def _redraw_curve(self) -> None:
        ordered = sorted(self._points, key=lambda t: t[0])
        self._curve.setData([t[0] for t in ordered], [t[1] for t in ordered])

    def _on_progress(self, text: str) -> None:
        self.status.setText(text)
        self.progressed.emit(len(self._points), self._n_total, text)

    def _on_point(self, x: float, k: float, std: float) -> None:
        self._points.append((x, k, std))
        self._add_row(x, k, std)
        self._redraw_curve()
        self.progressed.emit(len(self._points), self._n_total, self.status.text())

    def _on_finished(self, summary) -> None:
        self._end()
        self.export_btn.setEnabled(bool(self._points))
        if summary.get("mode") == "search":
            x = summary.get("x")
            x_std = summary.get("x_std")
            self._critical_value = x
            p = self._current_param()
            # A Monte Carlo answer is an interval, not a number: quote x ± σₓ (the
            # bracket endpoints' k-noise propagated through the false-position slope).
            interval = f"{x:.4f} ± {x_std:.4f}" if (x is not None and x_std) else (
                f"{x:.4f}" if x is not None else None)
            if x is not None and summary.get("converged"):
                self.apply_btn.setEnabled(True)
                self.status.setText(
                    f"Critical {p.label} = {interval} {p.unit} for k = "
                    f"{summary.get('target'):.4f} ({summary.get('n_evals')} evaluations)"
                    + ("" if summary.get("bracketed") else " — root not bracketed")
                )
            elif x is not None:
                self.apply_btn.setEnabled(True)
                self.status.setText(
                    f"Did not fully converge — best estimate {p.label} ≈ {interval} {p.unit} "
                    f"after {summary.get('n_evals')} evaluations."
                )
            else:
                self.status.setText("Search did not produce an estimate.")
        else:
            n = len(summary.get("points", []))
            self.status.setText(
                f"Sweep {'stopped' if summary.get('stopped') else 'complete'} — {n} points."
            )
        if summary.get("failed"):
            self.status.setText(
                self.status.text()
                + "  (stopped early — a configuration in the bracket couldn't be evaluated; "
                "narrow the bracket or check the material.)"
            )
        self._emit_study_result(summary)

    def _emit_study_result(self, summary) -> None:
        p = self._current_param()
        points = [(x, k, std) for x, k, std in self._points]
        mode = "search" if summary.get("mode") == "search" else "sweep"
        if mode == "search":
            x, x_std = summary.get("x"), summary.get("x_std")
            text = (f"critical {p.label} = {x:.4f}"
                    + (f" ± {x_std:.4f}" if x_std else "") + f" {p.unit}") if x is not None \
                else "no estimate"
            scalars = {"x": x, "x_std": x_std}
        else:
            text = f"{len(points)} points swept over {p.label}"
            scalars = {}
        data = {"parameter": p.key, "mode": mode, "target": summary.get("target", self._target),
                "converged": summary.get("converged"), "n_evals": summary.get("n_evals"),
                "bracketed": summary.get("bracketed")}
        self._emit_result(ok=bool(points), summary=text, scalars=scalars, points=points,
                          data=data)

    def _on_failed(self, message: str) -> None:
        self._end()
        self.status.setText(f"Error: {message}")

    def load_result(self, result) -> bool:
        data = dict(result.data or {})
        self._points = [tuple(float(v) for v in pt[:3]) + (0.0,) * (3 - len(pt[:3]))
                        for pt in (result.points or [])]
        self._target = (float(data["target"]) if data.get("mode") == "search"
                        and data.get("target") is not None else None)
        self.table.setRowCount(0)
        for item in list(self.plot.items()):
            if isinstance(item, pg.InfiniteLine):
                self.plot.removeItem(item)
        if self._target is not None:
            theme.bind_pen(self.plot.addLine(y=self._target), "muted", style=Qt.DashLine)
        for x, k, std in self._points:
            self._add_row(x, k, std)
        self._redraw_curve()
        self.status.setText(result.summary)
        self.export_btn.setEnabled(bool(self._points))
        x = (result.scalars or {}).get("x")
        keys = {p.key for p in self._params}
        self._critical_value = x if (x is not None and data.get("parameter") in keys) else None
        self.apply_btn.setEnabled(self._critical_value is not None)
        self._result_shown = True
        return True

    def _apply_critical(self) -> None:
        if self._critical_value is None:
            return
        p = self._current_param()
        value = int(round(self._critical_value)) if p.kind == "int" else self._critical_value
        self.main.set_param(p.key, value)
        self.status.setText(f"Set {p.label} = {value:g} {p.unit} in the model.")

    def _export_csv(self) -> None:
        if not self._points:
            return
        path, _filter = QFileDialog.getSaveFileName(self.form, "Export sweep data", "sweep.csv",
                                                    "CSV (*.csv)")
        if not path:
            return
        import csv

        p = self._current_param()
        with open(path, "w", newline="") as handle:
            writer = csv.writer(handle)
            writer.writerow([p.key, "keff", "keff_std"])
            for x, k, std in self._points:
                writer.writerow([x, k, std])
        self.status.setText(f"Sweep data exported to {path}")


class SweepDialog(PanelDialog):
    panel_class = SweepPanel
    title = "Parameter sweep / criticality search"
    size = (760, 640)
