"""CAD geometry import dialog (Phase 6, Stage E).

Import a STEP file, assign a material to each solid, mesh it to a DAGMC `.h5m`
(cad env) and run it to k-eff (dagmc-OpenMC env) — all off the UI thread via
nbeast.core.cad, which orchestrates the two native-arm64 envs. Gated on
cad.is_available(); only shown when the DAGMC envs are present.
"""

from __future__ import annotations

import os
import tempfile

from PySide6.QtCore import Qt, QObject, QThread, Signal, Slot
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QDoubleSpinBox,
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QSpinBox,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
)

from .uikit import make_selectable

from nbeast.core import cad, materials
from . import theme



class _Worker(QObject):
    done = Signal(object)
    failed = Signal(str)

    def __init__(self, fn):
        super().__init__()
        self._fn = fn

    @Slot()
    def run(self):
        try:
            self.done.emit(self._fn())
        except Exception as exc:  # noqa: BLE001
            self.failed.emit(str(exc))


class CadImportDialog(QDialog):
    completed = Signal(dict)              # {keff, keff_std, h5m}

    def __init__(self, cross_sections: str | None = None, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Import CAD geometry (DAGMC)")
        self.resize(980, 640)
        self._cross_sections = cross_sections
        self._thread = None
        self._worker = None
        self._on_done_cb = None
        self._stls = None            # per-solid tessellated STLs, for the live preview
        theme.on_change(self, lambda dialog: dialog._render_preview())   # preview bakes in colours
        self._inspected_path = None
        self._watertight = []        # per-solid watertightness from the last inspect

        # Data-library materials runnable with the active cross sections, in one place
        # so the combos + colour/label resolvers all agree.
        available = materials.available_names(cross_sections)
        self._lib_materials = sorted(
            (m for m in materials.LIBRARY.values() if m.is_available(available)),
            key=lambda m: m.label)
        self._lib_colors = {m.key: theme.CAD_LIBRARY_COLORS[i % len(theme.CAD_LIBRARY_COLORS)]
                            for i, m in enumerate(self._lib_materials)}

        layout = QVBoxLayout(self)
        layout.addWidget(QLabel(
            "Import a STEP or STL file and assign a material to each solid. The 3-D "
            "preview colours each solid by its material, so you can see exactly what "
            "you're assigning to which part. (STL is already faceted, so it runs "
            "as-is; STEP is meshed to the sizes below.)"
        ))

        # Geometry picker — inspection + preview are automatic once a file is chosen.
        picker = QHBoxLayout()
        self.step_edit = QLineEdit()
        self.step_edit.setPlaceholderText("path to a .step / .stp / .stl file")
        self.step_edit.editingFinished.connect(self._inspect)
        picker.addWidget(self.step_edit, 1)
        browse = QPushButton("Browse…")
        browse.clicked.connect(self._browse)
        picker.addWidget(browse)
        self.inspect_btn = QPushButton("Inspect")  # kept for _set_busy; auto-triggered
        self.inspect_btn.clicked.connect(self._inspect)
        self.inspect_btn.hide()
        picker.addWidget(self.inspect_btn)
        layout.addLayout(picker)

        # Split: material assignments (left) | live colour-coded 3-D preview (right).
        split = QHBoxLayout()
        left = QVBoxLayout()
        self.table = QTableWidget(0, 2)
        self.table.setHorizontalHeaderLabels(["Solid", "Material"])
        self.table.horizontalHeader().setStretchLastSection(True)
        left.addWidget(self.table, 1)

        form = QFormLayout()
        self.max_mesh = QDoubleSpinBox(); self.max_mesh.setRange(0.1, 1000); self.max_mesh.setValue(10.0)
        self.min_mesh = QDoubleSpinBox(); self.min_mesh.setRange(0.01, 1000); self.min_mesh.setValue(1.0)
        self.batches = QSpinBox(); self.batches.setRange(2, 100000); self.batches.setValue(50)
        self.particles = QSpinBox(); self.particles.setRange(100, 100000000); self.particles.setValue(2000)
        form.addRow("Max mesh size:", self.max_mesh)
        form.addRow("Min mesh size:", self.min_mesh)
        form.addRow("Batches:", self.batches)
        form.addRow("Particles/batch:", self.particles)
        left.addLayout(form)

        self.status = QLabel("Pick a STEP or STL file to preview it.")
        make_selectable(self.status)
        self.status.setWordWrap(True)
        theme.set_role(self.status, "muted")
        left.addWidget(self.status)

        # Non-watertight STL warning (hidden until an inspect finds a leaky solid).
        self.mesh_warning = QLabel("")
        make_selectable(self.mesh_warning)
        self.mesh_warning.setWordWrap(True)
        theme.set_role(self.mesh_warning, "warning")
        self.mesh_warning.hide()
        left.addWidget(self.mesh_warning)

        split.addLayout(left, 2)

        # The preview is rendered OFF-SCREEN to an image rather than a live VTK widget:
        # a live Cocoa GL view segfaults on teardown under Rosetta when the dialog closes.
        self.preview_label = QLabel("Pick a STEP or STL file to see the colour-coded preview.")
        self.preview_label.setAlignment(Qt.AlignCenter)
        self.preview_label.setMinimumSize(440, 380)
        theme.set_role(self.preview_label, "card")
        split.addWidget(self.preview_label, 3)
        layout.addLayout(split, 1)

        buttons = QHBoxLayout()
        buttons.addStretch(1)
        self.repair_btn = QPushButton("Repair mesh")
        self.repair_btn.setToolTip("Weld coincident vertices, fill holes, and fix normals "
                                   "to make non-watertight STL solids watertight.")
        self.repair_btn.clicked.connect(self._repair)
        self.repair_btn.hide()
        buttons.addWidget(self.repair_btn)
        self.run_btn = QPushButton("Generate && run")
        self.run_btn.setEnabled(False)
        self.run_btn.clicked.connect(self._run)
        buttons.addWidget(self.run_btn)
        close = QPushButton("Close")
        close.clicked.connect(self.reject)
        buttons.addWidget(close)
        layout.addLayout(buttons)

    # ---- helpers ---------------------------------------------------------
    def _browse(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self, "Select geometry file", "",
            "CAD geometry (*.step *.stp *.stl);;STEP (*.step *.stp);;STL mesh (*.stl)")
        if path:
            self.step_edit.setText(path)
            self._inspect()   # auto-inspect: go straight to material selection

    def _material_combo(self) -> QComboBox:
        combo = QComboBox()
        for tag, preset in cad.MATERIAL_PRESETS.items():
            combo.addItem(f"★ {preset['label']}", tag)     # curated presets first
        if self._lib_materials:
            combo.insertSeparator(combo.count())
            for m in self._lib_materials:                  # then the data-library
                combo.addItem(m.label, f"{cad.LIB_TAG_PREFIX}{m.key}")
        return combo

    def _tag_color(self, tag: str) -> str:
        if tag and tag.startswith(cad.LIB_TAG_PREFIX):
            return self._lib_colors.get(tag[len(cad.LIB_TAG_PREFIX):], theme.MATERIAL_UNKNOWN)
        return cad.MATERIAL_PRESETS.get(tag, {}).get("color", theme.MATERIAL_UNKNOWN)

    def _tag_label(self, tag: str) -> str:
        if tag and tag.startswith(cad.LIB_TAG_PREFIX):
            spec = materials.LIBRARY.get(tag[len(cad.LIB_TAG_PREFIX):])
            return spec.label if spec else tag
        return cad.MATERIAL_PRESETS.get(tag, {}).get("label", tag)

    def _set_busy(self, busy: bool, message: str) -> None:
        has_solids = self.table.rowCount() > 0
        self.inspect_btn.setEnabled(not busy)
        self.run_btn.setEnabled(not busy and has_solids)
        if self.repair_btn.isVisible():
            self.repair_btn.setEnabled(not busy)
        self.status.setText(message)

    def _start(self, fn, on_done) -> None:
        # The worker's `done`/`failed` signals MUST land on a bound method of this
        # dialog (a main-thread QObject) so PySide delivers them QUEUED to the GUI
        # thread. Connecting a bare lambda/free function instead makes a DIRECT
        # connection that runs the callback — and its _teardown() — *on the worker
        # thread*, which then destroys the still-running QThread and aborts the app.
        self._on_done_cb = on_done
        self._thread = QThread()
        self._worker = _Worker(fn)
        self._worker.moveToThread(self._thread)
        self._thread.started.connect(self._worker.run)
        self._worker.done.connect(self._dispatch_done)
        self._worker.failed.connect(self._on_failed)
        self._thread.start()

    @Slot(object)
    def _dispatch_done(self, result) -> None:
        cb, self._on_done_cb = self._on_done_cb, None
        if cb is not None:
            cb(result)

    def _teardown(self) -> None:
        if self._thread is not None:
            self._thread.quit()
            self._thread.wait()
        self._thread = self._worker = None
        self._on_done_cb = None

    # ---- inspect ---------------------------------------------------------
    def _inspect(self) -> None:
        if self._thread is not None:   # already busy (inspecting or running)
            return
        path = self.step_edit.text().strip()
        if not path:
            return
        if not os.path.exists(path):
            self.status.setText("That geometry file does not exist.")
            return
        if not cad.is_supported_geometry(path):
            self.status.setText("Unsupported file — pick a .step, .stp, or .stl file.")
            return
        if path == self._inspected_path and self.table.rowCount() > 0:
            return   # already inspected this file
        kind = "STL" if cad.is_stl(path) else "STEP"
        self._set_busy(True, f"Inspecting {kind} file…")
        self._start(lambda: cad.inspect_step(path), self._on_inspected)

    @Slot(object)
    def _on_inspected(self, info) -> None:
        self._teardown()
        self._inspected_path = self.step_edit.text().strip()
        self._stls = None
        # inspect_step returns a dict; the UI unit test passes a bare count.
        n_solids = info["n_solids"] if isinstance(info, dict) else int(info)
        extent = info.get("extent") if isinstance(info, dict) else None
        presets = list(cad.MATERIAL_PRESETS.keys())
        self.table.setRowCount(n_solids)
        for i in range(n_solids):
            self.table.setItem(i, 0, QTableWidgetItem(f"Solid {i}"))
            combo = self._material_combo()
            combo.setCurrentIndex(i % len(presets))   # distinct default colours per solid
            combo.currentIndexChanged.connect(lambda _idx, r=i: self._on_material_changed(r))
            self.table.setCellWidget(i, 1, combo)
            self._recolor_row(i)

        # STL is already faceted, so the mesh-size controls don't apply — disable them.
        is_stl = cad.is_stl(self._inspected_path)
        for widget in (self.max_mesh, self.min_mesh):
            widget.setEnabled(not is_stl)
            widget.setToolTip("STL keeps its own facets — no remeshing." if is_stl else "")

        # Warn about (and offer to repair) a non-watertight STL — DAGMC leaks neutrons
        # through gaps, so a leaky mesh gives a physically wrong answer.
        self._watertight = info.get("watertight") if isinstance(info, dict) else None
        if is_stl and self._watertight is False:
            self.mesh_warning.setText(
                "⚠ This mesh is not watertight — DAGMC can leak neutrons through the gaps, "
                "giving a wrong result. Click “Repair mesh” to weld vertices, fill holes, "
                "and fix normals.")
            self.mesh_warning.show()
            self.repair_btn.show()
            self.repair_btn.setEnabled(True)
        else:
            self.mesh_warning.hide()
            self.repair_btn.hide()

        note = f"{n_solids} solid(s) found — assign materials, then Generate & run."
        if is_stl:
            note = (f"{n_solids} solid(s) from STL facets — assign materials, then "
                    "Generate & run.")
        elif extent:
            # Scale mesh sizes to the geometry so faceting is fine enough to stay
            # watertight (coarse meshing on small parts loses particles at run time).
            mx = min(max(extent / 10.0, self.max_mesh.minimum()), self.max_mesh.maximum())
            mn = min(max(extent / 40.0, self.min_mesh.minimum()), self.min_mesh.maximum())
            self.max_mesh.setValue(mx)
            self.min_mesh.setValue(mn)
            note = f"{n_solids} solid(s), size ≈ {extent:g} — mesh sized to fit."
        self._set_busy(False, note)   # solids present → enable Generate & run
        self._start_tessellate()      # then auto-build the colour-coded 3-D preview

    # ---- mesh repair -----------------------------------------------------
    def _repair(self) -> None:
        if self._thread is not None:
            return
        path = self.step_edit.text().strip()
        if not path or not cad.is_stl(path):
            return
        out = os.path.join(tempfile.mkdtemp(prefix="nbeast_cad_fix_"), "repaired.stl")
        self._set_busy(True, "Repairing mesh…")
        self._start(lambda: cad.repair_stl(path, out), self._on_repaired)

    @Slot(object)
    def _on_repaired(self, result) -> None:
        self._teardown()
        new_path = result["path"] if isinstance(result, dict) else str(result)
        still_leaky = isinstance(result, dict) and result.get("watertight") is False
        # Point at the repaired file and re-inspect (which refreshes the warning).
        self._inspected_path = None
        self.step_edit.setText(new_path)
        self._inspect()
        if still_leaky:
            self.status.setText(
                "Repaired — but the mesh is still not watertight. It may need manual "
                "cleanup in a CAD/mesh tool.")

    # ---- live colour-coded 3D preview ------------------------------------
    def _start_tessellate(self) -> None:
        if self._thread is not None:
            return
        path = self.step_edit.text().strip()
        if not path or not os.path.exists(path):
            return
        out_dir = tempfile.mkdtemp(prefix="nbeast_cad_prev_")
        self._set_busy(True, "Building the 3-D preview…")
        self._start(lambda: cad.tessellate(path, out_dir), self._on_tessellated)

    @Slot(object)
    def _on_tessellated(self, stls) -> None:
        self._teardown()
        self._stls = list(stls)
        self._render_preview()
        self._set_busy(
            False,
            f"{len(stls)} solid(s), colour-coded by material — assign, then Generate & run."
        )

    def _colors_labels(self) -> tuple[list, list]:
        tags = [self.table.cellWidget(i, 1).currentData() for i in range(self.table.rowCount())]
        colors = [self._tag_color(t) for t in tags]
        labels = [self._tag_label(t) for t in tags]
        return colors, labels

    def _render_preview(self) -> None:
        if not self._stls:
            return
        if os.environ.get("QT_QPA_PLATFORM") == "offscreen":   # headless tests
            self.preview_label.setText(f"Preview: {len(self._stls)} solid(s).")
            return
        try:
            self.preview_label.setPixmap(self._offscreen_pixmap())
        except Exception as exc:  # noqa: BLE001 — a preview must never take the app down
            self.preview_label.setText(f"Preview unavailable: {exc}")

    def _offscreen_pixmap(self):
        """Render the coloured solids + legend to an image (no live GL widget = no
        Cocoa-teardown segfault). Returns a QPixmap."""
        import numpy as np
        import pyvista as pv
        from PySide6.QtGui import QImage, QPixmap

        from ._vtkquiet import quiet
        from .viewport3d import FluxViewport

        quiet()
        colors, labels = self._colors_labels()
        w = max(self.preview_label.width(), 440)
        h = max(self.preview_label.height(), 380)
        plotter = pv.Plotter(off_screen=True, window_size=[w, h])
        plotter.background_color = theme.current().canvas
        try:
            plotter.theme.font.color = theme.current().text
        except Exception:  # noqa: BLE001 — cosmetic only
            pass
        try:
            for i, path in enumerate(self._stls):
                color = colors[i] if i < len(colors) else "lightgray"
                plotter.add_mesh(pv.read(path), color=color, show_edges=True, opacity=0.85)
            entries = FluxViewport._material_legend_entries(colors, labels)
            if entries:
                plotter.add_legend(
                    [[text, col] for text, col in entries], bcolor=theme.current().panel,
                    border=True,
                    face="rectangle", size=(0.30, 0.04 + 0.05 * len(entries)), loc="upper left",
                )
            plotter.view_isometric()
            img = np.ascontiguousarray(plotter.screenshot(return_img=True))
        finally:
            plotter.close()
        hh, ww = img.shape[:2]
        qimg = QImage(img.data, ww, hh, 3 * ww, QImage.Format_RGB888)
        return QPixmap.fromImage(qimg.copy())

    def _recolor_row(self, row: int) -> None:
        """Tint the Solid cell with its material colour so the table maps to the 3-D view."""
        from PySide6.QtGui import QColor

        combo = self.table.cellWidget(row, 1)
        item = self.table.item(row, 0)
        if combo is None or item is None:
            return
        color = self._tag_color(combo.currentData())
        if color:
            item.setBackground(QColor(color))
            # keep the solid's name readable on any material colour
            black, white = QColor(0, 0, 0), QColor(255, 255, 255)
            item.setForeground(black if theme.contrast(black.name(), color)
                               >= theme.contrast(white.name(), color) else white)

    def _on_material_changed(self, row: int) -> None:
        self._recolor_row(row)
        self._render_preview()

    # ---- generate + run --------------------------------------------------
    def _run(self) -> None:
        path = self.step_edit.text().strip()
        tags = [self.table.cellWidget(i, 1).currentData() for i in range(self.table.rowCount())]
        out = os.path.join(tempfile.mkdtemp(prefix="nbeast_cad_"), "model.h5m")
        max_m, min_m = self.max_mesh.value(), self.min_mesh.value()
        batches, particles = self.batches.value(), self.particles.value()
        xs = self._cross_sections

        def job():
            h5m = cad.generate_h5m(path, tags, out, max_mesh_size=max_m, min_mesh_size=min_m)
            specs = cad.material_specs(tags, cross_sections=xs)
            res = cad.run_model(h5m, specs, batches=batches,
                                particles=particles, cross_sections=xs)
            return {**res, "h5m": h5m, "step": path, "material_tags": tags}

        self._set_busy(True, "Meshing geometry and running… (this can take a while)")
        self._start(job, self._on_done)

    @Slot(object)
    def _on_done(self, res: dict) -> None:
        self._teardown()
        if self._stls:  # overlay the coloured geometry in the result volume render
            colors, labels = self._colors_labels()
            res["stls"], res["colors"], res["labels"] = self._stls, colors, labels
        self._set_busy(False, f"Done.  k-eff = {res['keff']:.4f} ± {res['keff_std']:.4f}")
        self.completed.emit(res)

    @Slot(str)
    def _on_failed(self, message: str) -> None:
        self._teardown()
        # Show the last meaningful line (the actual error), not the whole traceback dump.
        lines = [ln for ln in message.strip().splitlines() if ln.strip()]
        concise = lines[-1] if lines else "unknown error"
        self._set_busy(False, f"Failed: {concise[:400]}")

    def closeEvent(self, event) -> None:
        self._teardown()             # stop any worker thread before we're destroyed
        super().closeEvent(event)    # no live GL widget to finalize — preview is off-screen