"""Reactor poisoning — equilibrium Xe-135 & Sm-149 reactivity worth.

Two-pass, spectrum-consistent: it first runs the clean model, folds that run's flux
spectrum with the Xe/Sm/U-235 pointwise data to get spectrum-averaged one-group cross
sections, then computes the equilibrium poison concentrations from those (rather than
2200 m/s constants) and re-runs with equilibrium Sm-149, then Xe-135 + Sm-149. Reports
each poison's reactivity worth (Δρ in pcm). Needs Xe-135/Sm-149 cross sections (not in
the bundled H/O/U/Zr library), so it offers a download when they're missing.
"""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QObject, Qt, QThread, Signal, Slot
from PySide6.QtWidgets import (
    QComboBox,
    QFormLayout,
    QLabel,
    QPushButton,
    QSpinBox,
)

from .analysis_panel import AnalysisPanel, PanelDialog
from .uikit import make_selectable

from nbeast.core import poisons, reactivity
from . import theme

# The 3 evaluations, in run order.
_CASES = ("clean", "+ Sm-149", "+ Xe-135 & Sm-149")
# The study's saved "level" (STUDY_KINDS choices) ↔ the level combo's flux data.
_LEVELS = {"saturation": None, "1e13": 1e13, "1e14": 1e14}


class _PoisonWorker(QObject):
    """Runs clean → (spectrum-averaged σ) → +Sm → +Xe+Sm off the UI thread."""

    case = Signal(int, float)     # case index, k-effective
    progress = Signal(str)
    finished = Signal(object)     # {"sigma": {...}, "xe": r, "sm": r} or None
    failed = Signal(str)

    def __init__(self, spec, base, mats, batches, particles, inactive, seed,
                 flux, run_root, cross_sections):
        super().__init__()
        self._spec = spec
        self._base, self._mats = base, mats
        self._batches, self._particles = batches, particles
        self._inactive, self._seed = inactive, seed
        self._flux = flux
        self._run_root = Path(run_root)
        self._xs = cross_sections
        self._runner = None
        self._stop = False

    def _build(self, poison):
        return self._spec.build(batches=self._batches, particles=self._particles,
                                inactive=self._inactive, seed=self._seed,
                                poison=poison, **self._mats, **self._base)

    def _run_case(self, index, poison, subdir, add_spectrum=False):
        from nbeast.core import tallies
        from nbeast.core.runner import Runner

        model = self._build(poison)
        if add_spectrum:
            tallies.add_flux_spectrum(model)
        self._runner = Runner(cross_sections=self._xs)
        result = self._runner.run(model, self._run_root / subdir)
        if result.cancelled or self._stop:
            return None
        if result.error or result.keff is None:
            raise RuntimeError(result.error or f"{_CASES[index]} run produced no k")
        self.case.emit(index, float(result.keff))
        return result

    @Slot()
    def run(self):
        try:
            # Pass 1 — clean run, carrying a flux-spectrum tally.
            self.progress.emit("Clean run (for the flux spectrum)…")
            clean = self._run_case(0, None, "clean", add_spectrum=True)
            if clean is None:
                return self.finished.emit(None)

            # Spectrum-averaged one-group cross sections from the clean spectrum.
            sigma = {}
            try:
                from nbeast.core import results

                with results.Results(clean.statepoint) as res:
                    spec = res.flux_spectrum()
                sigma = poisons.spectrum_averaged_xs(spec.energy_edges, spec.flux, self._xs)
            except Exception:  # noqa: BLE001 — fall back to 2200 m/s constants
                sigma = {}
            xe, sm = poisons.equilibrium_ratios(self._flux, **sigma)

            self.progress.emit("Equilibrium Sm-149…")
            if self._run_case(1, (0.0, sm), "sm") is None:
                return self.finished.emit(None)
            self.progress.emit("Equilibrium Xe-135 + Sm-149…")
            if self._run_case(2, (xe, sm), "both") is None:
                return self.finished.emit(None)

            self.finished.emit({"sigma": sigma, "xe": xe, "sm": sm})
        except Exception as exc:  # noqa: BLE001
            self.failed.emit(str(exc))

    def cancel(self):
        self._stop = True
        if self._runner is not None:
            self._runner.cancel()


class PoisoningPanel(AnalysisPanel):
    kinds = ("poisoning",)

    def __init__(self, main, kind: str | None = None, parent=None):
        self._k: dict[int, float] = {}
        self._thread = None
        self._worker = None
        super().__init__(main, kind, parent)
        self._refresh_availability()

    def _build(self) -> None:
        intro = QLabel(
            "Xe-135 and Sm-149 are the reactor 'poisons' — fission products with huge "
            "thermal absorption that build to an equilibrium and cost reactivity. This "
            "runs the model clean vs. poisoned and reports each one's worth (Δρ), using "
            "cross sections spectrum-averaged over the clean run's own flux."
        )
        intro.setWordWrap(True)
        theme.set_role(intro, "muted")
        self._form_layout.insertWidget(0, intro)

        form = QFormLayout()
        form.setLabelAlignment(Qt.AlignRight)
        self.level_combo = QComboBox()
        # Default = saturation: an operating reactor is Xe-saturated within hours, so this
        # is the representative worth. With spectrum-averaged σ it is flux-independent and
        # sidesteps the thermal-vs-total flux ambiguity. The finite options are total flux
        # (for sub-saturation / startup states), paired with the full-spectrum σ.
        self.level_combo.addItem("Operating equilibrium — saturated (recommended)", None)
        self.level_combo.addItem("Sub-saturation at total φ = 1×10¹³ n/cm²·s", 1e13)
        self.level_combo.addItem("Sub-saturation at total φ = 1×10¹⁴ n/cm²·s", 1e14)
        self.batches_spin = QSpinBox()
        self.batches_spin.setRange(20, 100_000)
        self.batches_spin.setValue(80)
        self.particles_spin = QSpinBox()
        self.particles_spin.setRange(100, 10_000_000)
        self.particles_spin.setSingleStep(500)
        self.particles_spin.setValue(2000)
        form.addRow("Xe-135 level:", self.level_combo)
        form.addRow("Batches / run:", self.batches_spin)
        form.addRow("Particles / batch:", self.particles_spin)
        self._controls_layout.addLayout(form)

        self.download_btn = QPushButton("Download Xe/Sm data…")
        self.download_btn.clicked.connect(self._download)
        self._action_row.addWidget(self.download_btn)

        self.result = QLabel("")
        make_selectable(self.result)
        self.result.setWordWrap(True)
        self.result.setTextFormat(Qt.RichText)
        self.result.setAlignment(Qt.AlignLeft | Qt.AlignTop)
        self._make_preview({"table": self.result})

    # ---- settings ---------------------------------------------------------
    def params(self) -> dict:
        flux = self.level_combo.currentData()
        level = next((k for k, v in _LEVELS.items() if v == flux), "saturation")
        return {"level": level, "batches": self.batches_spin.value(),
                "particles": self.particles_spin.value()}

    def _apply_params(self, params: dict) -> None:
        flux = _LEVELS.get(str(params.get("level", "saturation")))
        for i in range(self.level_combo.count()):
            if self.level_combo.itemData(i) == flux:
                self.level_combo.setCurrentIndex(i)
                break
        self.batches_spin.setValue(int(params.get("batches", 80)))
        self.particles_spin.setValue(int(params.get("particles", 2000)))

    # ---- availability -----------------------------------------------------
    def _available(self) -> bool:
        try:
            return bool(poisons.is_available(self.main._cross_sections))
        except Exception:  # noqa: BLE001
            return False

    def _can_run(self) -> bool:
        return self._available()

    def _refresh_availability(self) -> None:
        available = self._available()
        self._update_run_enabled()
        self.download_btn.setVisible(not available)
        if not available:
            self.status.setText(
                "Xe-135 / Sm-149 cross sections aren't in the active library — "
                "download them to enable poisoning."
            )

    def _download(self) -> None:
        self.main._open_data_library(focus_category="Poisons")
        self._refresh_availability()

    # ---- run --------------------------------------------------------------
    def _start(self) -> None:
        if self._thread is not None:
            return
        from .main_window import _inactive_for

        main = self.main
        batches = self.batches_spin.value()
        worker = _PoisonWorker(
            spec=main.spec,
            base=dict(main._param_values[main._template]),
            mats=dict(main._material_values[main._template]),
            batches=batches,
            particles=self.particles_spin.value(),
            inactive=_inactive_for(batches),
            seed=main.seed_spin.value(),
            flux=self.level_combo.currentData(),
            run_root=main._run_root / "poison",
            cross_sections=main._cross_sections,
        )
        if not self._begin():
            return
        self._k = {}
        self.result.setText("")
        self.status.setText("Starting…")
        self.progressed.emit(0, 3, "Starting…")

        self._thread = QThread()
        self._worker = worker
        worker.moveToThread(self._thread)
        self._thread.started.connect(worker.run)
        worker.case.connect(self._on_case)
        worker.progress.connect(self._on_progress)
        worker.finished.connect(self._on_finished)
        worker.failed.connect(self._on_failed)
        self._thread.start()

    def _on_progress(self, text: str) -> None:
        self.status.setText(text)
        self.progressed.emit(len(self._k), 3, text)

    def cancel(self) -> None:
        if self._worker is not None:
            self._worker.cancel()

    def _cancel(self) -> None:
        self.cancel()

    def _stop_worker(self) -> None:
        self.cancel()
        self._teardown()

    def _teardown(self) -> None:
        if self._thread is not None:
            self._thread.quit()
            self._thread.wait(10_000)
        self._thread = self._worker = None

    @Slot(int, float)
    def _on_case(self, index: int, k: float) -> None:
        self._k[index] = k
        text = f"{_CASES[index]}: k = {k:.5f}"
        self.status.setText(text)
        self.progressed.emit(index + 1, 3, text)

    @staticmethod
    def _worths(k: list[float]) -> tuple[float, float, float]:
        rho = [reactivity.reactivity_pcm(v) for v in k]
        return rho[1] - rho[0], rho[2] - rho[1], rho[2] - rho[0]   # Sm, Xe, total

    def _render(self, k: list[float], sigma: dict) -> None:
        """The worth table and its cross-section note (finish path and reload)."""
        sm_worth, xe_worth, total = self._worths(k)
        if sigma:
            note = (f"Spectrum-averaged σ: σ_f(U235) = {sigma.get('sigma_f_u235', 0):.1f} b, "
                    f"σ_a(Xe135) = {sigma.get('sigma_a_xe', 0):.3g} b, "
                    f"σ_a(Sm149) = {sigma.get('sigma_a_sm', 0):.3g} b.")
        else:
            note = "Used 2200 m/s cross sections (spectrum averaging unavailable)."
        self.result.setText(
            "<table cellpadding=4>"
            f"<tr><td><b>Clean k</b></td><td>{k[0]:.5f}</td><td></td></tr>"
            f"<tr><td>Sm-149 worth</td><td>{sm_worth:+.0f} pcm</td>"
            f"<td>(k → {k[1]:.5f})</td></tr>"
            f"<tr><td>Xe-135 worth</td><td>{xe_worth:+.0f} pcm</td>"
            f"<td>(k → {k[2]:.5f})</td></tr>"
            f"<tr><td><b>Total poison worth</b></td><td><b>{total:+.0f} pcm</b></td>"
            f"<td></td></tr>"
            "</table>"
            f"<p style='color:{theme.current().muted}'>{note} Typical reference: Xe-135 ≈ −2600 to −3000 pcm, "
            "Sm-149 ≈ −900 to −1300 pcm.</p>"
        )

    @Slot(object)
    def _on_finished(self, info) -> None:
        self._teardown()
        self._end()
        if not ({0, 1, 2} <= self._k.keys()):
            self.status.setText("Stopped before all cases completed.")
            return
        k = [self._k[0], self._k[1], self._k[2]]
        sigma = dict((info or {}).get("sigma", {}) or {})
        self._render(k, sigma)
        sm_worth, xe_worth, total = self._worths(k)
        self.status.setText("Done.")
        self._emit_result(
            ok=True, summary=f"Xe-135 {xe_worth:+.0f} pcm, Sm-149 {sm_worth:+.0f} pcm "
            f"(total {total:+.0f})",
            scalars={"xe_worth": xe_worth, "sm_worth": sm_worth, "total": total,
                     "clean_k": k[0]},
            data={"k": k, "sigma": sigma})

    def load_result(self, result) -> bool:
        data = dict(result.data or {})
        k = data.get("k")
        if not k or len(k) < 3:
            self.result.setText("")
            return False
        self._k = {i: float(v) for i, v in enumerate(k[:3])}
        self._render([float(v) for v in k[:3]], dict(data.get("sigma") or {}))
        self.status.setText(result.summary)
        self._result_shown = True
        return True

    @Slot(str)
    def _on_failed(self, message: str) -> None:
        self._teardown()
        self._end()
        self.status.setText(f"Error: {message}")


class PoisoningDialog(PanelDialog):
    panel_class = PoisoningPanel
    title = "Reactor poisoning — Xe-135 / Sm-149 worth"
    size = (560, 480)
