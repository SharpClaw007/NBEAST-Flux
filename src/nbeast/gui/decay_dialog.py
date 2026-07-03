"""Activation & decay-heat tool — launched from its Study.

Decay heat (Way–Wigner), total activity, γ source, and the dominant radionuclides vs
cooling time after shutdown, from a spent-fuel fission-product mix or neutron activation
of the model's material. Computes instantly (no transport) and persists a StudyResult.

Optional add-on: needs ``radioactivedecay``; the dialog degrades to a clear message if
it isn't installed.
"""

from __future__ import annotations

import numpy as np
import pyqtgraph as pg
from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QDoubleSpinBox,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QVBoxLayout,
)

from nbeast.core import decay
from .uikit import make_selectable

_J_PER_FISSION = 200.0e6 * 1.602_176_634e-19


class DecayDialog(QDialog):
    studyResult = Signal(object)

    def __init__(self, main_window, parent=None):
        super().__init__(parent)
        self.main = main_window
        self.setWindowTitle("Activation & decay heat")
        self.resize(820, 640)
        layout = QVBoxLayout(self)

        if not decay.is_available():
            msg = QLabel(
                "This analysis needs the optional <b>radioactivedecay</b> package.<br>"
                "Install it into the app's environment (<tt>pip install radioactivedecay</tt>) "
                "and reopen — the rest of NBEAST is unaffected.")
            msg.setWordWrap(True)
            make_selectable(msg)
            layout.addWidget(msg)
            self._available = False
            return
        self._available = True

        layout.addWidget(QLabel(
            "What's left radioactive after shutdown, and for how long — decay heat, "
            "activity, and γ source vs cooling time."))

        form = QFormLayout()
        self.mode = QComboBox()
        self.mode.addItems(["Fission products", "Material activation"])
        self.power = QDoubleSpinBox(); self.power.setRange(0.0, 1e6); self.power.setValue(100.0)
        self.power.setSuffix(" MW")
        self.flux = QDoubleSpinBox(); self.flux.setRange(0.0, 1e18); self.flux.setDecimals(2)
        self.flux.setValue(1e14); self.flux.setSuffix(" n/cm²·s")
        self.irr = QDoubleSpinBox(); self.irr.setRange(0.001, 1e5); self.irr.setValue(365.0)
        self.irr.setSuffix(" days")
        for w in (self.mode, self.power, self.flux, self.irr):
            (w.currentTextChanged if isinstance(w, QComboBox) else w.valueChanged).connect(
                lambda *_: self._compute())
        form.addRow("Source:", self.mode)
        form.addRow("Operating power:", self.power)
        form.addRow("Flux (activation):", self.flux)
        form.addRow("Irradiation time:", self.irr)
        layout.addLayout(form)

        plots = QHBoxLayout()
        self.heat_plot = self._plot("decay heat (W)")
        self.act_plot = self._plot("activity (Bq)")
        plots.addWidget(self.heat_plot)
        plots.addWidget(self.act_plot)
        layout.addLayout(plots, 1)

        self.status = QLabel("")
        self.status.setWordWrap(True)
        make_selectable(self.status)
        layout.addWidget(self.status)

        for w in (self.mode, self.power, self.flux, self.irr):
            w.blockSignals(True)
        self._seed_from_config()
        for w in (self.mode, self.power, self.flux, self.irr):
            w.blockSignals(False)
        self._compute()

    def _plot(self, ylabel: str) -> pg.PlotWidget:
        p = pg.PlotWidget()
        p.setLabel("bottom", "cooling time (s)")
        p.setLabel("left", ylabel)
        p.setLogMode(x=True, y=True)
        p.showGrid(x=True, y=True, alpha=0.25)
        return p

    def _seed_from_config(self) -> None:
        """Apply the active study's saved config to the controls."""
        study = self.main.studies.get(self.main._active_study) if getattr(
            self.main, "_active_study", None) else None
        if study is None:
            return
        p = study.params
        self.mode.setCurrentText(p.get("mode", "Fission products"))
        self.power.setValue(float(p.get("power_mw", 100.0)))
        self.flux.setValue(float(p.get("flux", 1e14)))
        self.irr.setValue(float(p.get("irradiation_days", 365.0)))

    def _compute(self) -> None:
        if not getattr(self, "_available", False):
            return
        mode = "fission" if self.mode.currentText() == "Fission products" else "activation"
        irr_s = self.irr.value() * 86400.0
        power_w = self.power.value() * 1e6
        try:
            if mode == "fission":
                n_fis = power_w / _J_PER_FISSION * irr_s
                res = decay.analyze(mode="fission", n_fissions=n_fis, operating_power_w=power_w,
                                    irradiation_s=irr_s)
            else:
                res = decay.analyze(mode="activation", target_atoms=self._target_atoms(),
                                    flux=self.flux.value(), irradiation_s=irr_s)
        except Exception as exc:  # noqa: BLE001
            self.status.setText(f"Could not compute decay: {exc}")
            return
        self._render(res, mode)

    def _target_atoms(self) -> dict:
        """Nuclide atom counts in the model's material (atoms/b-cm × volume)."""
        import math

        atoms: dict[str, float] = {}
        try:
            model = self.main._build_model()
            radius = self.main._param_values.get(self.main._template, {}).get("radius")
            volume = 4.0 / 3.0 * math.pi * radius ** 3 if radius else 1000.0
            for mat in model.materials:
                for nuc, dens in mat.get_nuclide_atom_densities().items():
                    atoms[nuc] = atoms.get(nuc, 0.0) + float(dens) * 1e24 * volume
        except Exception:  # noqa: BLE001
            pass
        return atoms

    def _render(self, res: dict, mode: str) -> None:
        t = np.asarray(res["cooling_s"][1:])          # drop t=0 for log axis
        heat = np.asarray(res["decay_heat_w"][1:])
        act = np.asarray(res["activity_bq"][1:])
        self.heat_plot.clear(); self.act_plot.clear()
        if (heat > 0).any():
            self.heat_plot.plot(t, np.clip(heat, 1e-30, None), pen=pg.mkPen("#c0392b", width=2))
        self.act_plot.plot(t, np.clip(act, 1e-30, None), pen=pg.mkPen("#1a6dd1", width=2))

        # headline: decay heat at shutdown + a few cooling milestones' top nuclides
        top0 = res["top_nuclides"][1][0][0] if res["top_nuclides"][1] else "—"
        shutdown_heat = res["decay_heat_w"][1]
        parts = [f"{res['n_species']} species · {res['heat_label']}"]
        if mode == "fission":
            parts.append(f"decay heat at shutdown ≈ {shutdown_heat/1e6:.2g} MW "
                         f"({shutdown_heat/max(self.power.value()*1e6, 1)*100:.1f}% of power)")
        parts.append(f"dominant early: {top0}")
        # long-cooling dominant (~1 year in)
        idx = min(range(len(res['cooling_s'])), key=lambda i: abs(res['cooling_s'][i] - 3.15e7))
        if res["top_nuclides"][idx]:
            parts.append(f"after ~1 yr: {res['top_nuclides'][idx][0][0]}")
        summary = "  ·  ".join(parts)
        self.status.setText(summary)
        self._emit(res, summary)

    def _emit(self, res: dict, summary: str) -> None:
        from datetime import datetime, timezone

        from nbeast.core.studies import StudyResult

        points = [(float(t), float(h), float(a)) for t, h, a in
                  zip(res["cooling_s"], res["decay_heat_w"], res["activity_bq"])]
        self.studyResult.emit(StudyResult(
            ok=True, summary=summary, points=points,
            scalars={"shutdown_decay_heat_w": res["decay_heat_w"][1],
                     "n_species": res["n_species"]},
            created_utc=datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")))
