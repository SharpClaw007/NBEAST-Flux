"""Moderation curve — k-eff, reactivity, and source-driven power across the full
range from fully-flooded to voided moderator (or lattice pitch).

Each point is a full OpenMC eigenvalue run (reusing the sweep engine). The result is
the classic under/over-moderation story: k rises out of the voided (undermoderated)
regime, and — for the subcritical branch — the source multiplication M = 1/(1−k)
climbs toward the critical crossing, a genuine relative power proxy.
"""

from __future__ import annotations

import pyqtgraph as pg
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QComboBox,
    QDoubleSpinBox,
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from .analysis_panel import AnalysisPanel, PanelDialog

from nbeast.core import reactivity
from nbeast.core.sweep import sweep_values

from .sweep_dialog import SweepController
from . import theme


class ModerationPanel(AnalysisPanel):
    """Applicable to templates with a moderator (pin cell, assembly)."""

    kinds = ("moderation",)

    def __init__(self, main, kind: str | None = None, parent=None):
        self._points: list[tuple[float, float, float]] = []
        super().__init__(main, kind, parent)
        self.controller = SweepController(self)
        self.controller.point.connect(self._on_point)
        self.controller.progress.connect(self._on_progress)
        self.controller.finished.connect(self._on_finished)
        self.controller.failed.connect(self._on_failed)
        self._n_total = 0
        self._on_knob_changed()

    # ---- UI ---------------------------------------------------------------
    def _build(self) -> None:
        intro = QLabel(
            "Sweep the moderation from voided to flooded and watch criticality respond. "
            "k-effective and reactivity are what the geometry sets; the lower plot shows "
            "the source-driven power proxy M = 1/(1−k), which diverges at the critical "
            "crossing (above it the reactor is self-sustaining — power is operational)."
        )
        intro.setWordWrap(True)
        theme.set_role(intro, "muted")
        self._form_layout.insertWidget(0, intro)
        layout = self._controls_layout

        top = QHBoxLayout()
        self.knob_combo = QComboBox()
        self.knob_combo.addItem("Moderator density (% of nominal)", "density")
        spec = self.main.spec
        if spec is not None and any(p.key == "pitch" for p in spec.parameters):
            self.knob_combo.addItem("Lattice pitch (moderator-to-fuel ratio)", "pitch")
        self.knob_combo.currentIndexChanged.connect(self._on_knob_changed)
        top.addWidget(QLabel("Moderation knob:"))
        top.addWidget(self.knob_combo, 1)
        layout.addLayout(top)

        form = QFormLayout()
        form.setLabelAlignment(Qt.AlignRight)
        self.lo_spin = QDoubleSpinBox()
        self.hi_spin = QDoubleSpinBox()
        for s in (self.lo_spin, self.hi_spin):
            s.setDecimals(2)
            s.setRange(0.0, 1e6)
        self.n_spin = QSpinBox()
        self.n_spin.setRange(3, 50)
        self.n_spin.setValue(9)
        self.batches_spin = QSpinBox()
        self.batches_spin.setRange(10, 100_000)
        self.batches_spin.setValue(60)
        self.particles_spin = QSpinBox()
        self.particles_spin.setRange(100, 10_000_000)
        self.particles_spin.setSingleStep(500)
        self.particles_spin.setValue(1500)
        form.addRow("From:", self.lo_spin)
        form.addRow("To:", self.hi_spin)
        form.addRow("Points:", self.n_spin)
        form.addRow("Batches / point:", self.batches_spin)
        form.addRow("Particles / batch:", self.particles_spin)
        layout.addLayout(form)

        self.export_btn = QPushButton("Export CSV")
        self.export_btn.setEnabled(False)
        self.export_btn.clicked.connect(self._export_csv)
        self._export_layout.addWidget(self.export_btn)

        self.k_plot = self._make_plot("k-effective")
        theme.bind_pen(self.k_plot.addLine(y=1.0), "danger", style=Qt.DashLine)  # critical
        self.k_curve = self.k_plot.plot([], [], symbol="o", symbolSize=6)
        theme.bind_pen(self.k_curve, 0, width=2)
        theme.bind_symbols(self.k_curve, 0)

        self.m_plot = self._make_plot("source power ∝ M = 1/(1−k)")
        self.m_plot.setLogMode(y=True)
        self.m_plot.setXLink(self.k_plot)
        self.m_curve = self.m_plot.plot([], [], symbol="o", symbolSize=6)
        theme.bind_pen(self.m_curve, 1, width=2)
        theme.bind_symbols(self.m_curve, 1)

        plots = QWidget()
        plots_layout = QVBoxLayout(plots)
        plots_layout.setContentsMargins(0, 0, 0, 0)
        plots_layout.addWidget(self.k_plot, 1)
        plots_layout.addWidget(self.m_plot, 1)
        self._make_preview({"plot": plots})

    def _make_plot(self, ylabel: str) -> pg.PlotWidget:
        plot = pg.PlotWidget()
        theme.style_plot(plot)
        plot.setLabel("left", ylabel)
        plot.showGrid(x=True, y=True, alpha=0.25)
        return plot

    # ---- settings ---------------------------------------------------------
    def params(self) -> dict:
        return {"knob": self._knob(), "lo": self.lo_spin.value(), "hi": self.hi_spin.value(),
                "points": self.n_spin.value(), "batches": self.batches_spin.value(),
                "particles": self.particles_spin.value()}

    def _apply_params(self, params: dict) -> None:
        index = self.knob_combo.findData(params.get("knob", "density"))
        self.knob_combo.blockSignals(True)
        self.knob_combo.setCurrentIndex(index if index >= 0 else 0)
        self.knob_combo.blockSignals(False)
        self._on_knob_changed()
        if params.get("lo") is not None:
            self.lo_spin.setValue(float(params["lo"]))
        if params.get("hi") is not None:
            self.hi_spin.setValue(float(params["hi"]))
        self.n_spin.setValue(int(params.get("points", 9)))
        self.batches_spin.setValue(int(params.get("batches", 60)))
        self.particles_spin.setValue(int(params.get("particles", 1500)))

    # ---- reactions --------------------------------------------------------
    def _knob(self) -> str:
        return self.knob_combo.currentData()

    def _on_knob_changed(self) -> None:
        if self._knob() == "density":
            self.lo_spin.setValue(0.0)
            self.hi_spin.setValue(100.0)
            xlabel = "moderator density (% of nominal)"
        else:
            p = next(p for p in self.main.spec.parameters if p.key == "pitch")
            cur = self.main._param_values[self.main._template].get("pitch", p.default)
            self.lo_spin.setValue(max(p.minimum, cur * 0.6))
            self.hi_spin.setValue(min(p.maximum, cur * 2.2))
            xlabel = "lattice pitch (cm)"
        self.k_plot.setLabel("bottom", xlabel)
        self.m_plot.setLabel("bottom", xlabel)

    def _make_builder(self):
        from .main_window import _inactive_for

        main = self.main
        spec = main.spec
        knob = self._knob()
        base = dict(main._param_values[main._template])
        mats = dict(main._material_values[main._template])
        batches = self.batches_spin.value()
        particles = self.particles_spin.value()
        inactive = _inactive_for(batches)
        seed = main.seed_spin.value()

        def builder(x: float):
            params = dict(base)
            extra = {}
            if knob == "density":
                extra["moderator_density"] = x / 100.0    # % -> fraction
            else:
                params["pitch"] = x
            return spec.build(batches=batches, particles=particles, inactive=inactive,
                              seed=seed, **mats, **params, **extra)

        return builder

    def _can_run(self) -> bool:
        return self.main.spec is not None

    def _start(self) -> None:
        if self.controller.running:
            return
        values = sweep_values(self.lo_spin.value(), self.hi_spin.value(), self.n_spin.value())
        if not self._begin():
            return
        self._n_total = len(values)
        self._reset()
        self.status.setText("Starting…")
        self.controller.start(("sweep", values), self._make_builder(),
                              self.main._run_root / "moderation", self.main._cross_sections)

    def cancel(self) -> None:
        self.controller.cancel()

    def _stop_worker(self) -> None:
        self.controller.stop_and_wait()

    def _reset(self) -> None:
        self._points = []
        self.export_btn.setEnabled(False)
        self.k_curve.setData([], [])
        self.m_curve.setData([], [])

    def _redraw(self) -> None:
        ordered = sorted(self._points, key=lambda t: t[0])
        xs = [t[0] for t in ordered]
        self.k_curve.setData(xs, [t[1] for t in ordered])
        m_pts = [(t[0], reactivity.subcritical_multiplication(t[1])) for t in ordered]
        m_pts = [(px, m) for px, m in m_pts if m is not None]
        self.m_curve.setData([p[0] for p in m_pts], [p[1] for p in m_pts])

    def _on_progress(self, text: str) -> None:
        self.status.setText(text)
        self.progressed.emit(len(self._points), self._n_total, text)

    def _on_point(self, x: float, k: float, std: float) -> None:
        self._points.append((x, k, std))
        self._redraw()
        self.progressed.emit(len(self._points), self._n_total, self.status.text())

    def _on_finished(self, summary) -> None:
        self._end()
        self.export_btn.setEnabled(bool(self._points))
        n = len(self._points)
        crossings = self._critical_crossings()
        msg = f"{'Stopped' if summary.get('stopped') else 'Complete'} — {n} points."
        if crossings:
            where = ", ".join(f"{c:g}" for c in crossings)
            msg += f"  Critical (k=1) near: {where}."
        else:
            ks = [k for _x, k, _s in self._points]
            if ks and max(ks) < 1:
                msg += "  Stays subcritical over this range."
            elif ks and min(ks) > 1:
                msg += "  Stays supercritical over this range."
        self.status.setText(msg)
        self._emit_result(ok=bool(self._points), summary=msg.rstrip("."),
                          points=list(self._points),
                          scalars={"critical_at": crossings[0]} if crossings else {},
                          data={"knob": self._knob()})

    def load_result(self, result) -> bool:
        self._points = [(float(pt[0]), float(pt[1]), float(pt[2]) if len(pt) > 2 else 0.0)
                        for pt in (result.points or [])]
        self._redraw()
        self.status.setText(result.summary)
        self.export_btn.setEnabled(bool(self._points))
        self._result_shown = True
        return True

    def _critical_crossings(self) -> list[float]:
        """Linear-interpolated x where k crosses 1 between adjacent points."""
        pts = sorted(self._points, key=lambda t: t[0])
        out = []
        for (x0, k0, _), (x1, k1, _) in zip(pts, pts[1:]):
            if (k0 - 1.0) * (k1 - 1.0) < 0 and k1 != k0:
                out.append(x0 + (1.0 - k0) * (x1 - x0) / (k1 - k0))
        return out

    def _on_failed(self, message: str) -> None:
        self._end()
        self.status.setText(f"Error: {message}")

    def _export_csv(self) -> None:
        if not self._points:
            return
        path, _ = QFileDialog.getSaveFileName(self.form, "Export moderation data",
                                              "moderation.csv", "CSV (*.csv)")
        if not path:
            return
        import csv

        with open(path, "w", newline="") as handle:
            writer = csv.writer(handle)
            writer.writerow([self._knob(), "keff", "keff_std", "reactivity_pcm", "subcrit_mult"])
            for x, k, std in sorted(self._points, key=lambda t: t[0]):
                writer.writerow([x, k, std, reactivity.reactivity_pcm(k),
                                 reactivity.subcritical_multiplication(k)])
        self.status.setText(f"Exported to {path}")


class ModerationDialog(PanelDialog):
    """Applicable to templates with a moderator (pin cell, assembly)."""

    panel_class = ModerationPanel
    title = "Moderation curve (reactivity + source-driven power)"
    size = (780, 720)
