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
from PySide6.QtCore import Qt, QObject, QThread, Signal, Slot
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDoubleSpinBox,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QWidget,
)

from nbeast.core import data_uncertainty, decay
from . import theme
from .analysis_panel import AnalysisPanel, PanelDialog
from .uikit import make_selectable


class _BandWorker(QObject):
    """Compute SANDY fission-yield uncertainty bands off the GUI thread (~seconds)."""
    done = Signal(object)
    failed = Signal(str)

    def __init__(self, n_fissions, cooling_s, fissile, energy_ev=None):
        super().__init__()
        self._args = (n_fissions, cooling_s, fissile, energy_ev)

    @Slot()
    def run(self):
        try:
            n, cooling, fissile, energy_ev = self._args
            self.done.emit(data_uncertainty.uncertainty_bands(
                n, cooling, fissile=fissile, n_samples=24, energy_ev=energy_ev))
        except Exception as exc:  # noqa: BLE001
            self.failed.emit(str(exc))

_J_PER_FISSION = 200.0e6 * 1.602_176_634e-19


class DecayPanel(AnalysisPanel):
    """Computes instantly on every change (no transport): its result is always live."""

    kinds = ("activation",)
    live = True

    def __init__(self, main, kind: str | None = None, parent=None):
        self._band_thread = None
        self._band_worker = None
        self._last_res = None
        self._last_mode = None
        super().__init__(main, kind, parent)
        self.run_btn.hide()
        self.stop_btn.hide()
        if self.available:
            self._compute()

    def _build(self) -> None:
        if not decay.is_available():
            msg = QLabel(
                "This analysis needs the optional <b>radioactivedecay</b> package.<br>"
                "Install it into the app's environment (<tt>pip install radioactivedecay</tt>) "
                "and reopen — the rest of NBEAST is unaffected.")
            msg.setWordWrap(True)
            make_selectable(msg)
            self._controls_layout.addWidget(msg)
            self.available = False
            self._available = False
            self.status.setText("")
            return
        self.available = True
        self._available = True

        heading = QLabel(
            "What's left radioactive after shutdown, and for how long — decay heat, "
            "activity, and γ source vs cooling time.")
        heading.setWordWrap(True)
        self._form_layout.insertWidget(0, heading)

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
        self._controls_layout.addLayout(form)

        self._nd_check = QCheckBox("Nuclear-data uncertainty band")
        self._nd_check.setEnabled(data_uncertainty.is_available())
        if not data_uncertainty.is_available():
            self._nd_check.setToolTip("Needs the optional sandy package.")
        self._nd_check.toggled.connect(self._toggle_bands)
        self._controls_layout.addWidget(self._nd_check)
        nd_note = QLabel("SANDY fission-yield covariances — a ±1σ band on activity.")
        nd_note.setWordWrap(True)
        theme.set_role(nd_note, "small")
        self._controls_layout.addWidget(nd_note)

        plots = QWidget()
        plots_layout = QHBoxLayout(plots)
        plots_layout.setContentsMargins(0, 0, 0, 0)
        self.heat_plot = self._plot("decay heat (W)")
        self.act_plot = self._plot("activity (Bq)")
        plots_layout.addWidget(self.heat_plot)
        plots_layout.addWidget(self.act_plot)
        self._make_preview({"plot": plots})
        self.status.setText("")

    # ---- the panel contract ------------------------------------------------------
    def _inputs(self):
        return (self.mode, self.power, self.flux, self.irr, self._nd_check)

    def params(self) -> dict:
        if not self.available:
            return dict(self._study_config.params) if self._study_config else {}
        return {"mode": self.mode.currentText(), "power_mw": self.power.value(),
                "flux": self.flux.value(), "irradiation_days": self.irr.value(),
                "nd_band": bool(self._nd_check.isChecked())}

    def _apply_params(self, p: dict) -> None:
        if not self.available:
            return
        for w in self._inputs():
            w.blockSignals(True)
        self.mode.setCurrentText(p.get("mode", "Fission products"))
        self.power.setValue(float(p.get("power_mw", 100.0)))
        self.flux.setValue(float(p.get("flux", 1e14)))
        self.irr.setValue(float(p.get("irradiation_days", 365.0)))
        self._nd_check.setChecked(bool(p.get("nd_band", False))
                                  and self._nd_check.isEnabled())
        for w in self._inputs():
            w.blockSignals(False)
        self._compute()

    def load_result(self, result) -> bool:
        return True                       # the view is already live

    def phase(self) -> str:
        return "result"

    def _can_run(self) -> bool:
        return False                      # no Run: it computes on every change

    def cancel(self) -> None:
        pass

    def _stop_worker(self) -> None:
        self._teardown_band()

    def _plot(self, ylabel: str) -> pg.PlotWidget:
        p = pg.PlotWidget()
        theme.style_plot(p)
        p.setLabel("bottom", "cooling time (s)")
        p.setLabel("left", ylabel)
        p.setLogMode(x=True, y=True)
        p.getAxis("left").enableAutoSIPrefix(False)     # log axis shows 10ⁿ, not ×1eN
        p.showGrid(x=True, y=True, alpha=0.25)
        return p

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
        self._last_res = res
        self._last_mode = mode
        t = np.asarray(res["cooling_s"][1:])          # drop t=0 for log axis
        heat = np.asarray(res["decay_heat_w"][1:])
        act = np.asarray(res["activity_bq"][1:])
        self.heat_plot.clear(); self.act_plot.clear()
        if (heat > 0).any():
            theme.bind_pen(self.heat_plot.plot(t, np.clip(heat, 1e-30, None)), "danger", width=2)
        theme.bind_pen(self.act_plot.plot(t, np.clip(act, 1e-30, None)), 0, width=2)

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
        if getattr(self, "_nd_check", None) is not None and self._nd_check.isChecked() \
                and mode == "fission":
            self._compute_bands()

    # ---- nuclear-data uncertainty bands (SANDY, off-thread) -------------------
    def _fissile(self) -> str:
        try:
            return "Pu239" if self.main._detect_fissile_system() == "pu" else "U235"
        except Exception:  # noqa: BLE001
            return "U235"

    def _yield_energy(self) -> float | None:
        """Yield table for the template's spectrum: fast for bare metal, else thermal."""
        try:
            moderated = self.main._moderated()
        except Exception:  # noqa: BLE001
            moderated = True
        return data_uncertainty.yield_energy_for(moderated=moderated)

    def _toggle_bands(self, on: bool) -> None:
        if on and self.mode.currentText() == "Fission products":
            self._compute_bands()
        elif not on:
            self._render(self._last_res, self._last_mode)      # redraw without bands

    def _compute_bands(self) -> None:
        if self._band_thread is not None or not getattr(self, "_last_res", None):
            return
        self.status.setText(self.status.text() + "   ·   computing nuclear-data band (SANDY)…")
        res = self._last_res
        self._band_thread = QThread()
        self._band_worker = _BandWorker(
            self._n_fissions(), res["cooling_s"], self._fissile(), self._yield_energy())
        self._band_worker.moveToThread(self._band_thread)
        self._band_thread.started.connect(self._band_worker.run)
        self._band_worker.done.connect(self._on_bands)
        self._band_worker.failed.connect(self._on_bands_failed)
        self._band_thread.start()

    def _n_fissions(self) -> float:
        return self.power.value() * 1e6 / _J_PER_FISSION * self.irr.value() * 86400.0

    @Slot(object)
    def _on_bands(self, bands: dict) -> None:
        self._teardown_band()
        t = np.asarray(self._last_res["cooling_s"][1:])
        mean = np.asarray(bands["activity_mean"][1:])
        std = np.asarray(bands["activity_std"][1:])
        lo = np.clip(mean - std, 1e-30, None)
        hi = np.clip(mean + std, 1e-30, None)
        c_lo = self.act_plot.plot(t, lo, pen=None)
        c_hi = self.act_plot.plot(t, hi, pen=None)
        band = pg.FillBetweenItem(c_lo, c_hi)
        theme.bind_brush(band, 0, alpha=60)
        self.act_plot.addItem(band)
        base = self.status.text().split("   ·   computing")[0].split("   ·   nuclear-data")[0]
        self.status.setText(
            f"{base}   ·   nuclear-data (fission-yield) uncertainty on activity ≈ "
            f"±{bands['activity_rel_unc'] * 100:.1f}% ({bands['n_samples']} SANDY samples"
            f"{self._table_label(bands.get('yield_energy_ev'))})")

    @staticmethod
    def _table_label(energy_ev) -> str:
        if energy_ev is None:
            return ""
        if energy_ev < 1.0:
            return ", thermal yields"
        return f", {energy_ev / 1e6:g} MeV yields"

    @Slot(str)
    def _on_bands_failed(self, message: str) -> None:
        self._teardown_band()
        self.status.setText(self.status.text().split("   ·   computing")[0]
                            + f"   ·   uncertainty band failed: {message[:80]}")

    def _teardown_band(self) -> None:
        if self._band_thread is not None:
            self._band_thread.quit()
            self._band_thread.wait()
        self._band_thread = self._band_worker = None

    def _emit(self, res: dict, summary: str) -> None:
        points = [(float(t), float(h), float(a)) for t, h, a in
                  zip(res["cooling_s"], res["decay_heat_w"], res["activity_bq"])]
        self._emit_result(ok=True, summary=summary, points=points,
                          scalars={"shutdown_decay_heat_w": res["decay_heat_w"][1],
                                   "n_species": res["n_species"]})


class DecayDialog(PanelDialog):
    panel_class = DecayPanel
    title = "Activation & decay heat"
    size = (820, 640)

    def __init__(self, main_window, parent=None):
        super().__init__(main_window, parent)
        # Launched from an activation study: start from its saved settings.
        sid = getattr(main_window, "_active_study", None)
        config = main_window.studies.get(sid) if sid else None
        if config is not None and config.kind == "activation":
            self.panel.load_config(config)
