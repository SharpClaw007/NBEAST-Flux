"""The criticality-excursion study as an analysis panel.

The excursion runs through ``MainWindow`` (its controller, its arbiter hold, its
result storage and the Excursion view), so this panel is only the study's form:
a one-line summary, the kind's fields, Run / Stop and a status line. Its preview
is the window's existing ``ExcursionView`` (``preview`` is None).
"""

from __future__ import annotations

from PySide6.QtWidgets import QLabel

from nbeast.core.studies import STUDY_KINDS

from . import theme
from .analysis_panel import BUSY_MESSAGE, AnalysisPanel
from .studies import StudyFieldsForm


class ExcursionPanel(AnalysisPanel):
    kinds = ("excursion",)

    def __init__(self, main, kind: str | None = None, parent=None):
        super().__init__(main, kind, parent)
        controller = main.excursion_controller
        controller.progress.connect(self._on_progress)
        self._start_stamp = None
        main.arbiter.changed.connect(self._on_arbiter_changed)

    def _build(self) -> None:
        spec = STUDY_KINDS["excursion"]
        summary = QLabel(spec.summary)
        summary.setWordWrap(True)
        theme.set_role(summary, "muted")
        self._form_layout.insertWidget(0, summary)
        self.fields = StudyFieldsForm()
        self.fields.set_fields(spec.fields, {}, [])
        self._controls_layout.addWidget(self.fields)

    # ---- settings -----------------------------------------------------------------
    def params(self) -> dict:
        return self.fields.values()

    def _apply_params(self, params: dict) -> None:
        self.fields.set_fields(STUDY_KINDS["excursion"].fields, params, [])

    # ---- run ------------------------------------------------------------------------
    @property
    def running(self) -> bool:
        return self.main.arbiter.owner == self.owner_id

    def _start(self) -> None:
        main = self.main
        if main.arbiter.busy:
            self.status.setText(BUSY_MESSAGE)
            return
        config = main.studies.get(self.owner_id)
        if config is None:
            self.status.setText("This study is not in the project.")
            return
        config.params = self.params()
        main.studies.update(config)
        main._active_study = self.owner_id
        main._run_excursion_study(config)
        if not self.running:          # refused (e.g. a moderated lattice): say why
            self.status.setText(main.statusBar().currentMessage())

    def cancel(self) -> None:
        self.main.excursion_controller.cancel()

    def _stop_worker(self) -> None:
        if self.running:
            self.main.excursion_controller.stop_and_wait()
            self.main._release_excursion()

    def _on_arbiter_changed(self, _busy: bool) -> None:
        """Follow the window's excursion run: it holds the arbiter as this study.
        ``MainWindow`` releases it only after storing the result (or logging the
        failure), so the stored result tells a finished run from a failed one."""
        if self.running and not self._running:
            self._running = True
            result = self.main.studies.get_result(self.owner_id)
            self._start_stamp = result.created_utc if result is not None else None
            self.controls.setEnabled(False)
            self.run_btn.setEnabled(False)
            self.stop_btn.setEnabled(True)
            self.status.setText("Running 3 transport passes…")
            self.runningChanged.emit(True)
        elif not self.running and self._running:
            self._running = False
            result = self.main.studies.get_result(self.owner_id)
            if (result is not None and result.created_utc != self._start_stamp
                    and "keff" in (result.scalars or {})):
                self._result_shown = True
                self.status.setText(result.summary)
            else:
                self.status.setText(self.main.statusBar().currentMessage()
                                    or "The excursion did not finish.")
            self.controls.setEnabled(True)
            self.stop_btn.setEnabled(False)
            self._update_run_enabled()
            self.runningChanged.emit(False)

    def _on_progress(self, message: str) -> None:
        if self._running:
            self.status.setText(message)
            self.progressed.emit(0, 3, message)

    def load_result(self, result) -> bool:
        self.main._reload_excursion(self.owner_id)
        ok = "keff" in (result.scalars or {})
        if ok:
            self._result_shown = True
            self.status.setText(result.summary)
        return ok
