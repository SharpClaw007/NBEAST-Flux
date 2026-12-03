"""The analysis panel: one analysis's form and preview, hostable anywhere.

Each analysis (sweep, moderation, poisoning, …) is an :class:`AnalysisPanel` — a
``QObject`` that owns a ``form`` widget (notes, controls, Run / Stop, status) and a
``preview`` widget (plot and / or table). The guided Analyze step puts the form in
its left column and the preview on the right; the legacy dialogs are thin
:class:`PanelDialog` wrappers that stack the two, so ``MainWindow._open_*`` and the
dialog tests keep working.

A panel runs through ``main.arbiter``: one computation at a time.
"""

from __future__ import annotations

from datetime import datetime, timezone

from PySide6.QtCore import QObject, Qt, Signal
from PySide6.QtWidgets import (
    QButtonGroup,
    QDialog,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from . import theme
from .uikit import make_selectable

BUSY_MESSAGE = "Another computation is running. Stop it or wait for it to finish."
VIEW_LABELS = {"plot": "Plot", "table": "Table"}


def jsonable(value):
    """Numpy scalars and arrays, tuples and nested containers → plain JSON types."""
    try:
        import numpy as np
    except Exception:  # noqa: BLE001 — numpy is always present in practice
        np = None
    if np is not None:
        if isinstance(value, np.ndarray):
            return [jsonable(v) for v in value.tolist()]
        if isinstance(value, np.generic):
            return value.item()
    if isinstance(value, dict):
        return {str(k): jsonable(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [jsonable(v) for v in value]
    return value


def _now_utc() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


class AnalysisPanel(QObject):
    """Base class. Subclasses build their widgets in ``_build`` and implement
    ``params``, ``_apply_params``, ``load_result``, ``_start`` and ``cancel``."""

    kinds: tuple[str, ...] = ()
    live: bool = False

    studyResult = Signal(object)          # core.studies.StudyResult
    runningChanged = Signal(bool)
    progressed = Signal(int, int, str)    # done, total (0 = unknown), text

    def __init__(self, main, kind: str | None = None, parent=None):
        super().__init__(parent)
        self.main = main
        self.kind = kind
        self.owner_id = f"panel-{id(self)}"
        self._running = False
        self._result_shown = False
        self._study_config = None

        self.form = QWidget()
        self._form_layout = QVBoxLayout(self.form)
        self._form_layout.setContentsMargins(0, 0, 0, 0)
        self._form_layout.setSpacing(8)
        self.controls = QWidget()
        self._controls_layout = QVBoxLayout(self.controls)
        self._controls_layout.setContentsMargins(0, 0, 0, 0)
        self._controls_layout.setSpacing(8)
        self.preview: QWidget | None = None
        self.export_row = QWidget()
        self._export_layout = QHBoxLayout(self.export_row)
        self._export_layout.setContentsMargins(0, 0, 0, 0)
        self._export_layout.setSpacing(6)
        self._view_pages: dict[str, QWidget] = {}

        self.run_btn = QPushButton("Run")
        self.run_btn.setCursor(Qt.PointingHandCursor)
        theme.set_role(self.run_btn, "primary")
        self.run_btn.clicked.connect(self.start)
        self.stop_btn = QPushButton("Stop")
        self.stop_btn.setEnabled(False)
        self.stop_btn.clicked.connect(self.cancel)
        self._action_row = QHBoxLayout()
        self._action_row.setContentsMargins(0, 0, 0, 0)
        self._action_row.addWidget(self.run_btn)
        self._action_row.addWidget(self.stop_btn)
        self._action_row.addStretch(1)
        self.status = QLabel("Ready.")
        make_selectable(self.status)
        self.status.setWordWrap(True)
        theme.set_role(self.status, "muted")

        self._form_layout.addWidget(self.controls)
        self._build()
        self._form_layout.addLayout(self._action_row)
        self._form_layout.addWidget(self.status)
        self._form_layout.addStretch(1)
        if not self._export_layout.count():
            self.export_row.hide()

        main.arbiter.changed.connect(self._update_run_enabled)
        self._update_run_enabled()

    # ---- for subclasses ----------------------------------------------------------
    def _build(self) -> None:  # pragma: no cover — every panel overrides it
        pass

    def _make_preview(self, pages: dict[str, QWidget]) -> None:
        """Make ``preview`` a stack of the given views (in ``views()`` order)."""
        stack = QStackedWidget()
        for name, widget in pages.items():
            stack.addWidget(widget)
        self._view_pages = dict(pages)
        self.preview = stack

    def _can_run(self) -> bool:
        return True

    def _start(self) -> None:  # pragma: no cover
        pass

    def _apply_params(self, params: dict) -> None:  # pragma: no cover
        pass

    def _stop_worker(self) -> None:
        """Stop and join the worker thread, if any (``stop_and_wait``)."""

    def _begin(self) -> bool:
        if not self.main.arbiter.acquire(self.owner_id, self.cancel):
            self.status.setText(BUSY_MESSAGE)
            return False
        self._running = True
        self.controls.setEnabled(False)
        self.run_btn.setEnabled(False)
        self.stop_btn.setEnabled(True)
        self.runningChanged.emit(True)
        return True

    def _end(self) -> None:
        if not self._running:
            return
        self._running = False
        self.controls.setEnabled(True)
        self.stop_btn.setEnabled(False)
        self.main.arbiter.release(self.owner_id)
        self._update_run_enabled()
        self.runningChanged.emit(False)

    def _emit_result(self, *, ok, summary, scalars=None, points=None, data=None,
                     warnings=None) -> None:
        from nbeast.core.studies import StudyResult

        pts = [tuple(float(v) for v in p) for p in (points or [])]
        result = StudyResult(ok=bool(ok), summary=summary,
                             scalars=jsonable(dict(scalars or {})), points=pts,
                             data=jsonable(dict(data or {})),
                             warnings=list(warnings or []), created_utc=_now_utc())
        self._result_shown = True
        self.studyResult.emit(result)

    def _update_run_enabled(self, _busy=None) -> None:
        self.run_btn.setEnabled(not self._running and self._can_run()
                                and not self.main.arbiter.busy)

    # ---- public --------------------------------------------------------------------
    def views(self) -> tuple[str, ...]:
        return tuple(self._view_pages)

    def set_view(self, name: str) -> None:
        page = self._view_pages.get(name)
        if page is not None and isinstance(self.preview, QStackedWidget):
            self.preview.setCurrentWidget(page)

    def current_view(self) -> str | None:
        if isinstance(self.preview, QStackedWidget):
            for name, page in self._view_pages.items():
                if page is self.preview.currentWidget():
                    return name
        return None

    def load_config(self, config) -> None:
        self._study_config = config
        self._apply_params(dict(config.params or {}))
        self._update_run_enabled()

    def params(self) -> dict:  # pragma: no cover — every panel overrides it
        return {}

    def load_result(self, result) -> bool:  # pragma: no cover
        return False

    def start(self) -> None:
        if self._running or not self._can_run():
            self._update_run_enabled()
            return
        self._start()

    def cancel(self) -> None:  # pragma: no cover
        pass

    def stop_and_wait(self) -> None:
        self._stop_worker()
        self._end()

    @property
    def running(self) -> bool:
        return self._running

    def phase(self) -> str:
        if self.running:
            return "run"
        return "result" if self._result_shown else "configure"


class PreviewFrame(QWidget):
    """A panel's preview with a header: Plot / Table on the left, exports on the right."""

    def __init__(self, panel: AnalysisPanel, parent=None):
        super().__init__(parent)
        self.panel = panel
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(6)
        header = QHBoxLayout()
        header.setContentsMargins(0, 0, 0, 0)
        header.setSpacing(0)
        self.view_buttons: dict[str, QPushButton] = {}
        self._group = QButtonGroup(self)
        self._group.setExclusive(True)
        views = panel.views()
        for name in views:
            button = QPushButton(VIEW_LABELS.get(name, name.title()))
            button.setCheckable(True)
            button.setCursor(Qt.PointingHandCursor)
            theme.set_role(button, "segment")
            button.clicked.connect(lambda _c=False, n=name: self._choose(n))
            self._group.addButton(button)
            self.view_buttons[name] = button
            header.addWidget(button)
            button.setVisible(len(views) >= 2)
        header.addStretch(1)
        header.addWidget(panel.export_row)
        self._header = header
        layout.addLayout(header)
        if panel.preview is not None:
            layout.addWidget(panel.preview, 1)
        current = panel.current_view() or (views[0] if views else None)
        if current in self.view_buttons:
            self.view_buttons[current].setChecked(True)

    def _choose(self, name: str) -> None:
        self.panel.set_view(name)
        self.view_buttons[name].setChecked(True)


class PanelDialog(QDialog):
    """A dialog around one panel: the form over the preview. Attribute access the
    dialog does not own is forwarded to the panel, so the old dialog surface
    (``d.run_btn``, ``d._points``, …) keeps working."""

    panel_class: type[AnalysisPanel] = AnalysisPanel
    title: str = ""
    size: tuple[int, int] = (760, 640)

    def __init__(self, main_window, parent=None):
        super().__init__(parent)
        self.main = main_window
        self.setWindowTitle(self.title)
        self.resize(*self.size)
        self.panel = self.panel_class(main_window, None, self)
        layout = QVBoxLayout(self)
        layout.setSpacing(8)
        layout.addWidget(self.panel.form)
        if self.panel.preview is not None or not self.panel.export_row.isHidden():
            self._preview_frame = PreviewFrame(self.panel)
            layout.addWidget(self._preview_frame, 1)

    def __getattr__(self, name):
        # Only called when normal lookup fails: forward to the panel.
        panel = self.__dict__.get("panel")
        if panel is None:
            raise AttributeError(name)
        return getattr(panel, name)

    def __setattr__(self, name, value):
        panel = self.__dict__.get("panel")
        if (panel is not None and name not in self.__dict__
                and not hasattr(type(self), name) and hasattr(panel, name)):
            setattr(panel, name, value)
        else:
            super().__setattr__(name, value)

    def closeEvent(self, event) -> None:
        self.panel.stop_and_wait()
        super().closeEvent(event)
