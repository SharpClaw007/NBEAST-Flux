"""The guided shell — the default way to use NBEAST.

A step bar across the top (Template → Materials → Geometry → Run settings → Run →
Results → Analyze), one form per step in a column on the left, and a large preview
on the right. The preview is the window's one ``tabs`` widget (moved here from the
expert shell by ``MainWindow.set_mode``) with its tab bar hidden, so every view and
every ``tabs.setCurrentWidget`` call keeps working in both modes.

The shell owns no model state. Step states are derived from ``main.step_snapshot()``
and pages read and write the window, so switching mode never loses anything.
Steps are a guide, not a gate: only an ``unavailable`` step refuses to open.
"""

from __future__ import annotations

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QSplitter,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from . import steps, theme
from .step_bar import StepBar
from .step_pages import GeometryPage, MaterialsPage, StepPage, TemplatePage
from .analyze_page import AnalyzePage
from .step_pages_run import ResultsPage, RunPage, SettingsPage

_PAGES = (TemplatePage, MaterialsPage, GeometryPage, SettingsPage, RunPage, ResultsPage,
          AnalyzePage)
_MODEL_STEPS = ("template", "materials", "geometry")
_COLUMN_WIDTH = 420   # fits the widest template card without clipping
_REFRESH_MS = 150


class GuidedShell(QWidget):
    def __init__(self, main, parent=None):
        super().__init__(parent)
        self.main = main
        self._current = steps.STEPS[0][0]
        self._states: dict[str, steps.StepState] = {}

        # -- step bar ----------------------------------------------------------------
        self.step_bar = StepBar()
        self.step_bar.stepRequested.connect(self.go_to)
        bar_holder = QWidget()
        bar_holder.setAttribute(Qt.WA_StyledBackground, True)
        theme.set_role(bar_holder, "step-bar")
        bar_layout = QHBoxLayout(bar_holder)
        bar_layout.setContentsMargins(8, 2, 8, 0)
        bar_layout.addWidget(self.step_bar)

        # -- left column: title, intro, the page, Back / Next ---------------------------
        self.pages: dict[str, StepPage] = {}
        self._page_stack = QStackedWidget()
        for cls in _PAGES:
            page = cls(main)
            self.pages[page.key] = page
            self._page_stack.addWidget(page)

        self.title = QLabel()
        theme.set_role(self.title, "heading")
        self.intro = QLabel()
        self.intro.setWordWrap(True)
        theme.set_role(self.intro, "muted")

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QScrollArea.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        scroll.setWidget(self._page_stack)
        theme.set_role(scroll, "plain")
        # setWidget turns the page's background fill on; the column paints it instead.
        scroll.viewport().setAutoFillBackground(False)
        self._page_stack.setAutoFillBackground(False)
        self._scroll = scroll

        self.back_button = QPushButton()
        self.back_button.setCursor(Qt.PointingHandCursor)
        self.back_button.clicked.connect(lambda: self._step_by(-1))
        self.next_button = QPushButton()
        self.next_button.setCursor(Qt.PointingHandCursor)
        theme.set_role(self.next_button, "primary")
        self.next_button.clicked.connect(lambda: self._step_by(+1))
        footer = QHBoxLayout()
        footer.setContentsMargins(0, 0, 0, 0)
        footer.addWidget(self.back_button)
        footer.addStretch(1)
        footer.addWidget(self.next_button)

        column = QWidget()
        column.setAttribute(Qt.WA_StyledBackground, True)
        theme.set_role(column, "guided-column")
        column.setMinimumWidth(360)
        column_layout = QVBoxLayout(column)
        column_layout.setContentsMargins(18, 16, 14, 12)
        column_layout.setSpacing(6)
        column_layout.addWidget(self.title)
        column_layout.addWidget(self.intro)
        column_layout.addSpacing(8)
        column_layout.addWidget(scroll, 1)
        column_layout.addLayout(footer)
        self._column = column

        # -- right: the preview (the views, or the Run-settings preview) ----------------
        self.viewport_slot = QWidget()
        slot_layout = QVBoxLayout(self.viewport_slot)
        slot_layout.setContentsMargins(8, 8, 8, 8)
        self.preview_stack = QStackedWidget()
        self.preview_stack.addWidget(self.viewport_slot)              # 0: the views
        self.preview_stack.addWidget(self.pages["settings"].preview)  # 1: settings
        analyze = self.pages["analyze"]
        self.preview_stack.addWidget(analyze.preview_slot)            # 2: an open study

        self._splitter = QSplitter(Qt.Horizontal)
        self._splitter.setChildrenCollapsible(False)
        self._splitter.addWidget(column)
        self._splitter.addWidget(self.preview_stack)
        self._splitter.setStretchFactor(0, 0)
        self._splitter.setStretchFactor(1, 1)
        self._splitter.setSizes([_COLUMN_WIDTH, 1000])

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        # The body: the form + preview splitter, or (Analyze with no study open) the
        # analysis gallery across the full width.
        self._body = QStackedWidget()
        self._body.addWidget(self._splitter)          # 0: form | preview
        self._body.addWidget(analyze.gallery)         # 1: the gallery
        layout.addWidget(bar_holder)
        layout.addWidget(self._body, 1)

        # -- wiring ---------------------------------------------------------------------
        self._refresh_timer = QTimer(self)
        self._refresh_timer.setSingleShot(True)
        self._refresh_timer.setInterval(_REFRESH_MS)
        self._refresh_timer.timeout.connect(self.refresh)
        self._stopped = False
        main.stateChanged.connect(self._schedule_refresh)
        main.tabs.currentChanged.connect(self._on_tab_changed)
        analyze.layoutChanged.connect(self._apply_analyze_layout)

        self._show_page(self._current)

    # ---- public -----------------------------------------------------------------
    def current(self) -> str:
        return self._current

    def go_to(self, key: str) -> bool:
        """Open a step. False, and nothing changes, when the step is unavailable."""
        self._states = self._derive()
        self.step_bar.set_states(self._states)
        if key not in self._states or self._states[key].status == "unavailable":
            return False
        if self._current == "analyze" and key != "analyze":
            self.pages["analyze"].flush()      # leaving the step saves the study's settings
        self._current = key
        self.step_bar.set_current(key)
        self._show_page(key)
        self.pages[key].refresh()
        self._update_nav()
        self._apply_body()
        if self._active():
            self._show_view(key)
        return True

    def refresh(self) -> None:
        """Recompute step states; update the step bar, the open page and Back / Next.
        When the open step has become unavailable (results cleared), go to Run."""
        self._refresh_timer.stop()
        self._states = self._derive()
        self.step_bar.set_states(self._states)
        if self._states[self._current].status == "unavailable":
            self.go_to("run")
            return
        self.pages[self._current].refresh()
        self._update_nav()

    def stop(self) -> None:
        """Stop refreshing for good (the window is closing)."""
        self._stopped = True
        self._refresh_timer.stop()

    def _schedule_refresh(self) -> None:
        """Debounced refresh, only while this shell is the one on screen: every refresh
        builds the model to check it, which expert mode has no use for. Switching back
        to guided refreshes explicitly."""
        if self._stopped or not self._active():
            return
        self._refresh_timer.start()

    # ---- internals --------------------------------------------------------------
    def _active(self) -> bool:
        return getattr(self.main, "mode", None) == "guided"

    def _derive(self) -> dict[str, steps.StepState]:
        return steps.derive_states(self.main.step_snapshot())

    def _show_page(self, key: str) -> None:
        page = self.pages[key]
        # Only the open page counts towards the stack's size, so a short page does
        # not scroll because a long one exists.
        for other in self.pages.values():
            policy = QSizePolicy.Preferred if other is page else QSizePolicy.Ignored
            other.setSizePolicy(policy, policy)
        self._page_stack.setCurrentWidget(page)
        self._page_stack.adjustSize()
        self.title.setText(page.title)
        self.intro.setText(page.intro)
        studying = key == "analyze" and getattr(page, "open_id", None) is not None
        self.title.setVisible(not studying)       # the breadcrumb replaces them
        self.intro.setVisible(bool(page.intro) and not studying)

    def _apply_body(self) -> None:
        """Full-width gallery on Analyze with no study open; form | preview otherwise."""
        page = self.pages["analyze"]
        gallery = self._current == "analyze" and page.open_id is None
        self._body.setCurrentIndex(1 if gallery else 0)

    def _apply_analyze_layout(self) -> None:
        """The Analyze page opened or closed a study: re-read its layout."""
        if self._current != "analyze":
            return
        self._show_page("analyze")
        self._apply_body()
        if self._active():
            self._show_view("analyze")

    def _show_view(self, key: str) -> None:
        main = self.main
        if key == "settings":
            self.preview_stack.setCurrentIndex(1)
            return
        if key == "analyze":
            page = self.pages["analyze"]
            if page.open_id is not None and page.panel is not None:
                if page.panel.preview is not None:
                    self.preview_stack.setCurrentIndex(2)
                else:                   # the excursion: its preview is the Excursion view
                    self.preview_stack.setCurrentIndex(0)
                    main.tabs.setCurrentWidget(main.excursion_view)
                return
        self.preview_stack.setCurrentIndex(0)
        if key in _MODEL_STEPS:
            main.tabs.setCurrentWidget(main.geometry_view)
        elif key == "run":
            main.tabs.setCurrentWidget(main.monitor)
        elif key == "results":
            if main.tabs.currentWidget() not in (main.flux_view, main.spectrum_view):
                main.tabs.setCurrentWidget(main.flux_view)
        # analyze: the view stays as it is

    def _update_nav(self) -> None:
        back, nxt = steps.neighbours(self._current)
        for button, key, text in ((self.back_button, back, "← {}"),
                                  (self.next_button, nxt, "{} →")):
            button.setVisible(key is not None)
            if key is None:
                continue
            state = self._states.get(key)
            button.setText(text.format(state.label if state else key))
            available = state is None or state.status != "unavailable"
            button.setEnabled(available)
            button.setToolTip("" if available else state.reason)

    def _step_by(self, delta: int) -> None:
        back, nxt = steps.neighbours(self._current)
        target = back if delta < 0 else nxt
        if target is not None:
            self.go_to(target)

    def _on_tab_changed(self, _index: int) -> None:
        """A view was shown by something other than the step bar (a run starting, a
        result being picked, a View-menu shortcut): follow it with the step."""
        if not self._active():
            return
        main = self.main
        view = main.tabs.currentWidget()
        current = self._current
        if view is main.geometry_view:
            if current == "run":
                main.tabs.setCurrentWidget(main.monitor)
            elif current in ("results", "analyze"):
                self.go_to("run")
        elif view is main.monitor:
            if current != "run":
                self.go_to("run")
        elif view in (main.flux_view, main.spectrum_view):
            if current != "results":
                self.go_to("results")
        elif view is main.excursion_view:
            if current != "analyze":
                self.go_to("analyze")
