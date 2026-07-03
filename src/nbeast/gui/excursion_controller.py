"""Run a criticality-excursion study off the GUI thread.

Orchestrates the three transport passes the excursion needs (k, prompt-k for β_eff,
perturbed-density for the feedback), then solves the point-kinetics burst/ramp — all on
a worker QThread, surfacing progress + the final :class:`nbeast.core.kinetics.Excursion`
as Qt signals so the window stays responsive and cancellable.
"""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QObject, QThread, Signal, Slot

from nbeast.core import kinetics as K
from nbeast.core import kinetics_measure as KM
from nbeast.core.runner import Runner


class _Worker(QObject):
    progress = Signal(str)
    finished = Signal(object)      # (Excursion, MeasuredKinetics)
    failed = Signal(str)

    def __init__(self, base_model, system_key, mass_kg, generation_time, sphere_radius,
                 run_root, cross_sections):
        super().__init__()
        self._base_model = base_model
        self._system_key = system_key
        self._mass_kg = mass_kg
        self._generation_time = generation_time
        self._sphere_radius = sphere_radius
        self._run_root = Path(run_root)
        self._cross_sections = cross_sections
        self._runner: Runner | None = None
        self._cancelled = False

    @Slot()
    def run(self) -> None:
        try:
            n = {"i": 0}

            def run(model):
                if self._cancelled:
                    raise RuntimeError("cancelled")
                n["i"] += 1
                labels = {1: "k + Λ (generation time)", 2: "prompt-k (β_eff)",
                          3: "perturbed density (feedback)"}
                self.progress.emit(f"Transport pass {n['i']}/3 — {labels.get(n['i'], '')}…")
                self._runner = Runner(cross_sections=self._cross_sections)
                res = self._runner.run(model, self._run_root / f"pass{n['i']}")
                if res.error:
                    raise RuntimeError(res.error)
                if res.cancelled or res.keff is None:
                    raise RuntimeError("cancelled")
                return res

            mk = KM.measure(self._base_model, run, generation_time=self._generation_time,
                            sphere_radius=self._sphere_radius)
            self.progress.emit("Solving kinetics…")
            system = K.SYSTEMS[self._system_key]
            ex = K.analyze(mk.keff, system, mass_kg=self._mass_kg, beta_eff=mk.beta_eff,
                           generation_time=mk.generation_time,
                           density_reactivity=mk.density_reactivity,
                           shape_factor=mk.shape_factor)
            self.finished.emit((ex, mk))
        except Exception as exc:  # noqa: BLE001
            self.failed.emit(str(exc))

    def cancel(self) -> None:
        self._cancelled = True
        if self._runner is not None:
            self._runner.cancel()


class ExcursionController(QObject):
    progress = Signal(str)
    finished = Signal(object)      # (Excursion, MeasuredKinetics)
    failed = Signal(str)

    def __init__(self, cross_sections: str | None = None, parent=None):
        super().__init__(parent)
        self._cross_sections = cross_sections
        self._thread: QThread | None = None
        self._worker: _Worker | None = None

    @property
    def running(self) -> bool:
        return self._thread is not None

    def start(self, base_model, *, system_key: str, mass_kg: float, generation_time: float,
              sphere_radius: float | None = None, run_root: str | Path) -> None:
        if self.running:
            return
        self._thread = QThread()
        self._worker = _Worker(base_model, system_key, mass_kg, generation_time,
                               sphere_radius, run_root, self._cross_sections)
        self._worker.moveToThread(self._thread)
        self._thread.started.connect(self._worker.run)
        self._worker.progress.connect(self.progress)
        self._worker.finished.connect(self._finish)
        self._worker.failed.connect(self._fail)
        self._thread.start()

    @Slot(object)
    def _finish(self, payload) -> None:
        self._teardown()
        self.finished.emit(payload)

    @Slot(str)
    def _fail(self, message: str) -> None:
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

    def stop_and_wait(self, timeout_ms: int = 20_000) -> None:
        if self._worker is not None:
            self._worker.cancel()
        thread = self._thread
        if thread is not None:
            thread.quit()
            thread.wait(timeout_ms)
        self._worker = None
        self._thread = None
