"""Run a depletion / burnup calculation and plot k-effective vs burnup.

Configures a burnup history (steps × length, power or source rate, integrator) for
the current eigenvalue fuel model, runs it in an isolated subprocess off the UI
thread, and plots how k-effective evolves as the fuel burns. Available only when a
depletion chain is configured (see :class:`DepletionSetupDialog`).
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
    QHeaderView,
    QLabel,
    QPushButton,
    QSpinBox,
    QTableWidget,
    QTableWidgetItem,
)

from . import theme
from .analysis_panel import AnalysisPanel, PanelDialog

from nbeast.core import depletion
from nbeast.core.depletion import DepletionConfig, DepletionRunner


class _DepletionWorker(QObject):
    started = Signal(int)
    finished = Signal(object)
    failed = Signal(str)

    def __init__(self, runner, model, config, run_dir, fuel_id, fuel_vol):
        super().__init__()
        self._runner = runner
        self._args = (model, config, run_dir, fuel_id, fuel_vol)

    @Slot()
    def run(self):
        try:
            model, config, run_dir, fuel_id, fuel_vol = self._args
            result = self._runner.run(
                model, config, run_dir, fuel_id=fuel_id, fuel_vol=fuel_vol,
                on_start=lambda n: self.started.emit(n),
            )
            self.finished.emit(result)
        except Exception as exc:  # noqa: BLE001
            self.failed.emit(str(exc))


class DepletionPanel(AnalysisPanel):
    kinds = ("depletion",)

    def __init__(self, main, kind: str | None = None, parent=None):
        self._thread = None
        self._worker = None
        self._result = None
        self._runner = None
        self._points: list[tuple[float, float, float]] = []
        super().__init__(main, kind, parent)
        self.run_btn.setText("Run burnup")
        reason = self._refusal()
        if reason:
            self.status.setText(reason)

    def _build(self) -> None:
        banner = QLabel(
            "⚠ <b>Workflow validated; burnup numbers are not benchmarked.</b> The depletion "
            "pipeline is verified end-to-end, but NBEAST has not validated its k-vs-burnup "
            "or inventory <i>values</i> against a depletion benchmark (e.g. VERA). Treat "
            "results as exploratory, and check against a validated depletion code before use."
        )
        banner.setWordWrap(True)
        banner.setTextFormat(Qt.RichText)
        theme.set_role(banner, "banner-warning")
        self._form_layout.insertWidget(0, banner)     # the first widget of the form

        form = QFormLayout()

        self.steps_spin = QSpinBox()
        self.steps_spin.setRange(1, 200)
        self.steps_spin.setValue(5)
        form.addRow("Burnup steps:", self.steps_spin)

        self.step_days_spin = QDoubleSpinBox()
        self.step_days_spin.setRange(0.1, 3650.0)
        self.step_days_spin.setValue(30.0)
        self.step_days_spin.setSuffix(" days/step")
        form.addRow("Step length:", self.step_days_spin)

        self.norm_combo = QComboBox()
        self.norm_combo.addItems(["Power (MW)", "Source rate (n/s)"])
        self.norm_combo.currentIndexChanged.connect(self._on_norm_changed)
        form.addRow("Normalization:", self.norm_combo)

        self.value_spin = QDoubleSpinBox()
        self.value_spin.setRange(1e-6, 1e30)
        self.value_spin.setDecimals(4)
        self.value_spin.setValue(1.0)  # MW
        form.addRow("Value:", self.value_spin)

        self.integrator_combo = QComboBox()
        self.integrator_combo.addItems(list(depletion.INTEGRATORS))
        form.addRow("Integrator:", self.integrator_combo)

        self.batches_spin = QSpinBox()
        self.batches_spin.setRange(10, 100_000)
        self.batches_spin.setValue(40)
        form.addRow("Batches/step:", self.batches_spin)

        self.particles_spin = QSpinBox()
        self.particles_spin.setRange(100, 10_000_000)
        self.particles_spin.setSingleStep(500)
        self.particles_spin.setValue(1000)
        form.addRow("Particles/batch:", self.particles_spin)
        self._controls_layout.addLayout(form)

        self.export_btn = QPushButton("Export CSV")
        self.export_btn.setEnabled(False)
        self.export_btn.clicked.connect(self._export)
        self._export_layout.addWidget(self.export_btn)

        self.status.setText(f"Chain: {depletion.chain_path()}")

        self.plot = pg.PlotWidget()
        theme.style_plot(self.plot)
        self.plot.setLabel("left", "k-effective")
        self.plot.setLabel("bottom", "burnup time", units="days")
        theme.bind_pen(self.plot.addLine(y=1.0), "muted", style=pg.QtCore.Qt.DashLine)
        self._curve = self.plot.plot([], [], symbol="o", symbolSize=6)
        theme.bind_pen(self._curve, 0, width=2)
        theme.bind_symbols(self._curve, 0)

        self.table = QTableWidget(0, 2)
        self.table.setHorizontalHeaderLabels(["days", "k-effective"])
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.table.verticalHeader().setVisible(False)
        self._make_preview({"plot": self.plot, "table": self.table})

    def _on_norm_changed(self) -> None:
        if self.norm_combo.currentIndex() == 0:
            self.value_spin.setValue(1.0)       # MW
        else:
            self.value_spin.setValue(1.0e16)    # n/s

    # ---- settings ---------------------------------------------------------
    def params(self) -> dict:
        return {"steps": self.steps_spin.value(), "step_days": self.step_days_spin.value(),
                "normalization": "power" if self.norm_combo.currentIndex() == 0
                else "source-rate",
                "value": self.value_spin.value(),
                "integrator": self.integrator_combo.currentText(),
                "batches": self.batches_spin.value(),
                "particles": self.particles_spin.value()}

    def _apply_params(self, params: dict) -> None:
        self.steps_spin.setValue(int(params.get("steps", 5)))
        self.step_days_spin.setValue(float(params.get("step_days", 30.0)))
        self.norm_combo.setCurrentIndex(
            1 if params.get("normalization") == "source-rate" else 0)
        self._on_norm_changed()
        if params.get("value") is not None:
            self.value_spin.setValue(float(params["value"]))
        integrator = params.get("integrator")
        if integrator is not None and self.integrator_combo.findText(str(integrator)) >= 0:
            self.integrator_combo.setCurrentText(str(integrator))
        self.batches_spin.setValue(int(params.get("batches", 40)))
        self.particles_spin.setValue(int(params.get("particles", 1000)))

    # ---- run --------------------------------------------------------------
    def _refusal(self) -> str | None:
        """Why Run is off (fixed source), else the missing-chain note, else None.
        A missing chain does not disable Run (as before this phase); the run fails
        with the runner's message and the gallery card already says "Needs chain data"."""
        if self.main._is_fixed_source:
            return ("Depletion needs a fuel (eigenvalue) model — pick a reactor "
                    "template, not the shield slab.")
        try:
            ready = depletion.is_available()
        except Exception:  # noqa: BLE001
            ready = False
        if not ready:
            return ("Depletion needs a depletion chain file — download one in the "
                    "Data Library.")
        return None

    def _can_run(self) -> bool:
        return not self.main._is_fixed_source

    def _config(self) -> DepletionConfig:
        steps = [self.step_days_spin.value()] * self.steps_spin.value()
        if self.norm_combo.currentIndex() == 0:
            return DepletionConfig(steps, normalization="power",
                                   power_watts=self.value_spin.value() * 1.0e6,
                                   integrator=self.integrator_combo.currentText())
        return DepletionConfig(steps, normalization="source-rate",
                               source_rate=self.value_spin.value(),
                               integrator=self.integrator_combo.currentText())

    def _start(self) -> None:
        if self._thread is not None:
            return
        from .main_window import _inactive_for

        batches = self.batches_spin.value()
        model = self.main._build_base_model(
            batches, self.particles_spin.value(), _inactive_for(batches),
            seed=self.main.seed_spin.value(),
        )
        fuel = depletion.fuel_material(model)
        try:
            vol = depletion.fuel_volume(self.main.spec.key,
                                        self.main._param_values[self.main._template])
        except ValueError as exc:
            self.status.setText(str(exc))
            return
        if fuel is None:
            self.status.setText("No depletable (fuel) material in this model.")
            return
        if not self._begin():
            return

        self._runner = DepletionRunner(cross_sections=self.main._cross_sections)
        self._worker = _DepletionWorker(
            self._runner, model, self._config(), self.main._run_root / "depletion",
            fuel.id, vol,
        )
        self._thread = QThread()
        self._worker.moveToThread(self._thread)
        self._thread.started.connect(self._worker.run)
        self._worker.started.connect(self._on_started)
        self._worker.finished.connect(self._on_finished)
        self._worker.failed.connect(self._on_failed)

        self.export_btn.setEnabled(False)
        self.status.setText("Depleting — this can take several minutes…")
        self.progressed.emit(0, 0, self.status.text())
        self._thread.start()

    def _on_started(self, steps: int) -> None:
        self.status.setText(f"Depleting {steps} steps — this can take several minutes…")
        self.progressed.emit(0, 0, self.status.text())

    def _show_points(self) -> None:
        self._curve.setData([p[0] for p in self._points], [p[1] for p in self._points])
        self.table.setRowCount(len(self._points))
        for r, (d, k, _s) in enumerate(self._points):
            self.table.setItem(r, 0, QTableWidgetItem(f"{d:g}"))
            self.table.setItem(r, 1, QTableWidgetItem(f"{k:.5f}"))
        self.export_btn.setEnabled(bool(self._points))

    @Slot(object)
    def _on_finished(self, result) -> None:
        self._teardown()
        self._end()
        self._result = result
        if result.error:
            self.status.setText(f"Depletion failed: {result.error}")
            return
        if not result.keff:
            self.status.setText("Depletion produced no results (cancelled?).")
            return
        stds = list(getattr(result, "keff_std", None) or [0.0] * len(result.keff))
        self._points = [(float(d), float(k), float(s))
                        for d, k, s in zip(result.days, result.keff, stds)]
        self._show_points()
        self.status.setText(f"Done — {len(result.days)} burnup points.")
        self._emit_result(
            ok=True, summary=f"k vs burnup over {len(self._points)} points "
            f"(k {result.keff[0]:.4f} → {result.keff[-1]:.4f})", points=self._points,
            warnings=["Burnup numbers are not benchmarked (workflow-only validation)."])

    def load_result(self, result) -> bool:
        self._points = [(float(pt[0]), float(pt[1]), float(pt[2]) if len(pt) > 2 else 0.0)
                        for pt in (result.points or [])]
        self._show_points()
        self.status.setText(result.summary)
        self._result_shown = True
        return True

    @Slot(str)
    def _on_failed(self, message: str) -> None:
        self._teardown()
        self._end()
        self.status.setText(f"Error: {message}")

    def cancel(self) -> None:
        if self._runner is not None:
            self._runner.cancel()
        self.status.setText("Stopping…")

    def _cancel(self) -> None:
        self.cancel()

    def _stop_worker(self) -> None:
        if self._runner is not None:
            self._runner.cancel()
        self._teardown()

    def _teardown(self) -> None:
        if self._thread is not None:
            self._thread.quit()
            self._thread.wait()
        self._thread = self._worker = None

    def _export(self) -> None:
        if not self._points:
            return
        path, _ = QFileDialog.getSaveFileName(self.form, "Export burnup data", "burnup.csv",
                                              "CSV (*.csv)")
        if not path:
            return
        import csv

        with open(path, "w", newline="") as handle:
            writer = csv.writer(handle)
            writer.writerow(["days", "keff", "keff_std"])
            for d, k, s in self._points:
                writer.writerow([d, k, s])
        self.status.setText(f"Exported to {path}")


class DepletionDialog(PanelDialog):
    panel_class = DepletionPanel
    title = "Depletion / burnup"
    size = (720, 620)
