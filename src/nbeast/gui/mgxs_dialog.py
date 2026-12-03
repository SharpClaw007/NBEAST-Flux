"""Generate few-group cross sections from a Monte Carlo run.

Pick a group structure (e.g. CASMO-2 for fast/thermal) and a domain (per material
or per cell); NBEAST runs the current eigenvalue model with the collapsing tallies
attached, then reads back the group constants — total, absorption, fission,
ν-fission, χ — into a table that can be exported to CSV/HDF5 for a diffusion code.

The transport runs on a worker thread via :class:`RunController`; the
:class:`openmc.mgxs.Library` object is held across the run so its results can be
loaded from the statepoint when the run finishes.
"""

from __future__ import annotations

from PySide6.QtWidgets import (
    QComboBox,
    QFileDialog,
    QFormLayout,
    QHeaderView,
    QPushButton,
    QSpinBox,
    QTableWidget,
    QTableWidgetItem,
)

from .analysis_panel import AnalysisPanel, PanelDialog, jsonable

from nbeast.core import mgxs_gen

from .run_controller import RunController


class MgxsPanel(AnalysisPanel):
    kinds = ("mgxs",)

    def __init__(self, main, kind: str | None = None, parent=None):
        self._library = None
        self._table = None
        self._matrix_note = ""
        super().__init__(main, kind, parent)
        self.run_btn.setText("Generate")
        self.status.setText("Ready")
        self.controller = RunController(cross_sections=main._cross_sections)
        self.controller.finished.connect(self._on_finished)
        self.controller.failed.connect(self._on_failed)
        if self.main._is_fixed_source:
            self.status.setText(
                "Multigroup generation needs an eigenvalue model — pick a reactor "
                "template (not the shield slab)."
            )

    def _build(self) -> None:
        form = QFormLayout()

        self.structure_combo = QComboBox()
        self.structure_combo.addItems(mgxs_gen.GROUP_STRUCTURES)
        form.addRow("Group structure:", self.structure_combo)

        self.domain_combo = QComboBox()
        self.domain_combo.addItems(["material", "cell"])
        form.addRow("Domain:", self.domain_combo)

        self.batches_spin = QSpinBox()
        self.batches_spin.setRange(20, 100_000)
        self.batches_spin.setValue(100)
        form.addRow("Batches:", self.batches_spin)

        self.particles_spin = QSpinBox()
        self.particles_spin.setRange(100, 10_000_000)
        self.particles_spin.setSingleStep(500)
        self.particles_spin.setValue(2000)
        form.addRow("Particles/batch:", self.particles_spin)
        self._controls_layout.addLayout(form)

        self.export_csv_btn = QPushButton("Export CSV")
        self.export_csv_btn.setEnabled(False)
        self.export_csv_btn.clicked.connect(lambda: self._export("csv"))
        self.export_h5_btn = QPushButton("Export HDF5")
        self.export_h5_btn.setEnabled(False)
        self.export_h5_btn.clicked.connect(lambda: self._export("h5"))
        self._export_layout.addWidget(self.export_csv_btn)
        self._export_layout.addWidget(self.export_h5_btn)

        self.table = QTableWidget(0, 0)
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.table.verticalHeader().setVisible(False)
        self._make_preview({"table": self.table})

    # ---- settings ---------------------------------------------------------
    def params(self) -> dict:
        return {"structure": self.structure_combo.currentText(),
                "domain": self.domain_combo.currentText(),
                "batches": self.batches_spin.value(),
                "particles": self.particles_spin.value()}

    def _apply_params(self, params: dict) -> None:
        for combo, key in ((self.structure_combo, "structure"), (self.domain_combo, "domain")):
            value = params.get(key)
            if value is not None and combo.findText(str(value)) >= 0:
                combo.setCurrentText(str(value))
        self.batches_spin.setValue(int(params.get("batches", 100)))
        self.particles_spin.setValue(int(params.get("particles", 2000)))

    # ---- run --------------------------------------------------------------
    def _can_run(self) -> bool:
        return not self.main._is_fixed_source

    def _start(self) -> None:
        if self.controller.running:
            return
        from .main_window import _inactive_for

        batches = self.batches_spin.value()
        model = self.main._build_base_model(
            batches, self.particles_spin.value(), _inactive_for(batches),
            seed=self.main.seed_spin.value(),
        )
        try:
            self._library = mgxs_gen.build_library(
                model,
                structure=self.structure_combo.currentText(),
                domain_type=self.domain_combo.currentText(),
            )
        except Exception as exc:  # noqa: BLE001
            self.status.setText(f"Could not build library: {exc}")
            return
        if not self._begin():
            return
        self.export_csv_btn.setEnabled(False)
        self.export_h5_btn.setEnabled(False)
        self.status.setText("Running transport…")
        self.progressed.emit(0, 0, "Running transport…")
        self.controller.start(model, self.main._run_root / "mgxs")

    def cancel(self) -> None:
        self.controller.cancel()

    def _stop_worker(self) -> None:
        self.controller.stop_and_wait()

    def _on_finished(self, result) -> None:
        self._end()
        if result.cancelled or not result.statepoint or self._library is None:
            self.status.setText("Generation cancelled.")
            return
        try:
            self._table = mgxs_gen.load_constants(self._library, result.statepoint)
        except Exception as exc:  # noqa: BLE001
            self.status.setText(f"Could not read constants: {exc}")
            return
        self._populate(self._table)
        self.export_csv_btn.setEnabled(True)
        self.export_h5_btn.setEnabled(True)
        n = self._table["n_groups"]
        summary = f"{n}-group constants for {len(self._table['domains'])} domains"
        self.status.setText(summary + "." + self._matrix_note)
        self._emit_result(
            ok=True, summary=summary,
            scalars={"n_groups": n, "domains": len(self._table["domains"])},
            data={"table": jsonable(self._table)})

    def load_result(self, result) -> bool:
        table = (result.data or {}).get("table")
        if not table:
            return False
        self._table = table
        self._populate(table)
        self.export_csv_btn.setEnabled(True)
        self.export_h5_btn.setEnabled(True)
        self.status.setText(result.summary + "." + self._matrix_note)
        self._result_shown = True
        return True

    def _on_failed(self, message: str) -> None:
        self._end()
        self.status.setText(f"Error: {message}")

    def _populate(self, table: dict) -> None:
        # The grid shows scalar (per-group) constants + the derived diffusion
        # coefficient; group-to-group matrices (e.g. the ν-scatter matrix) are
        # square, so they don't fit a per-group row — they go to the export.
        first = next(iter(table["domains"].values()), {})
        scalar_types = [mt for mt in table["mgxs_types"] if not first.get(mt, {}).get("matrix")]
        if "diffusion" in first:
            scalar_types = scalar_types + ["diffusion"]
        matrix_types = [mt for mt in table["mgxs_types"] if first.get(mt, {}).get("matrix")]
        bounds = table["group_bounds_eV"]
        columns = ["domain", "group", "E_low (eV)", "E_high (eV)"] + list(scalar_types)
        rows = []
        for domain, per_type in table["domains"].items():
            for g in range(table["n_groups"]):
                lo, hi = bounds[g]
                row = [domain, str(g + 1), f"{lo:.3g}", f"{hi:.3g}"]
                row += [f"{per_type[mt]['mean'][g]:.5g}" for mt in scalar_types]
                rows.append(row)
        self.table.setColumnCount(len(columns))
        self.table.setHorizontalHeaderLabels(columns)
        self.table.setRowCount(len(rows))
        for r, row in enumerate(rows):
            for c, value in enumerate(row):
                self.table.setItem(r, c, QTableWidgetItem(value))
        self._matrix_note = (
            f"  + {', '.join(matrix_types)} (group-to-group) in the export"
            if matrix_types else ""
        )

    def _export(self, fmt: str) -> None:
        if not self._table:
            return
        default = f"mgxs.{fmt}"
        flt = "CSV (*.csv)" if fmt == "csv" else "HDF5 (*.h5)"
        path, _ = QFileDialog.getSaveFileName(self.form, "Export multigroup constants",
                                              default, flt)
        if not path:
            return
        try:
            out = mgxs_gen.export_constants(self._table, path, fmt=fmt)
            self.status.setText(f"Exported to {out}")
        except Exception as exc:  # noqa: BLE001
            self.status.setText(f"Export failed: {exc}")


class MgxsDialog(PanelDialog):
    panel_class = MgxsPanel
    title = "Generate multigroup cross sections"
    size = (720, 560)
