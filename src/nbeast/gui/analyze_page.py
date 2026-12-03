"""The guided Analyze step: a gallery of the analyses, each opening in-pane.

``AnalyzeGallery`` shows one card per analysis kind (state from
``analysis_state.card_states``) and the project's saved studies as chips. Opening
one shows it as a study: ``StudyHost`` (breadcrumb, Configure · Run · Result, the
panel's form) in the left column and the panel's preview on the right.
``AnalyzePage`` keeps one panel per study for the session, so a study keeps running
when it is left, and stores every result in the project.
"""

from __future__ import annotations

from PySide6.QtCore import QPoint, QRect, QSize, Qt, Signal
from PySide6.QtWidgets import (
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLayout,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from . import theme
from .analysis_state import ANALYSIS_KINDS, CardState, card_states, none_apply
from .step_pages import StepPage

INSTALL_TITLE = "Activation add-on"
INSTALL_TEXT = ("Activation and decay heat need the optional radioactivedecay package.\n\n"
                "Install it into NBEAST's environment:\n\n"
                "    pip install radioactivedecay\n\n"
                "then restart NBEAST.")
_DATA_CATEGORY = {"depletion": "Depletion", "poisoning": "Poisons"}
_COLUMNS = 4


class FlowLayout(QLayout):
    """Lays its items out left to right, wrapping onto new lines (for the chips)."""

    def __init__(self, parent=None, spacing: int = 6):
        super().__init__(parent)
        self._items = []
        self._spacing = spacing
        self.setContentsMargins(0, 0, 0, 0)

    def addItem(self, item) -> None:  # noqa: N802 — Qt API
        self._items.append(item)

    def count(self) -> int:
        return len(self._items)

    def itemAt(self, index):  # noqa: N802
        return self._items[index] if 0 <= index < len(self._items) else None

    def takeAt(self, index):  # noqa: N802
        return self._items.pop(index) if 0 <= index < len(self._items) else None

    def expandingDirections(self):  # noqa: N802
        return Qt.Orientations(0)

    def hasHeightForWidth(self) -> bool:  # noqa: N802
        return True

    def heightForWidth(self, width: int) -> int:  # noqa: N802
        return self._layout(QRect(0, 0, width, 0), dry=True)

    def setGeometry(self, rect) -> None:  # noqa: N802
        super().setGeometry(rect)
        self._layout(rect, dry=False)

    def sizeHint(self) -> QSize:  # noqa: N802
        return self.minimumSize()

    def minimumSize(self) -> QSize:  # noqa: N802
        size = QSize()
        for item in self._items:
            size = size.expandedTo(item.minimumSize())
        return size

    def _layout(self, rect, dry: bool) -> int:
        x, y, line = rect.x(), rect.y(), 0
        for item in self._items:
            hint = item.sizeHint()
            if x + hint.width() > rect.right() and line > 0:
                x = rect.x()
                y += line + self._spacing
                line = 0
            if not dry:
                item.setGeometry(QRect(QPoint(x, y), hint))
            x += hint.width() + self._spacing
            line = max(line, hint.height())
        return y + line - rect.y()


class AnalysisCard(QFrame):
    """One analysis: icon, name, the question it answers, its state and one action."""

    actionRequested = Signal(str, str)      # kind, action

    def __init__(self, kind: str, parent=None):
        super().__init__(parent)
        self.kind = kind
        self._state: CardState | None = None
        self.setAttribute(Qt.WA_StyledBackground, True)
        theme.set_role(self, "card")
        theme.set_prop(self, "state", "")
        self.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Preferred)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 12, 14, 12)
        layout.setSpacing(6)

        self.icon_label = QLabel()
        self.title = QLabel()
        theme.set_role(self.title, "card-title")
        self.title.setWordWrap(True)
        self.question = QLabel()
        self.question.setWordWrap(True)
        theme.set_role(self.question, "muted")
        self.status = QLabel()
        theme.set_role(self.status, "card-status")
        self.reason = QLabel()
        self.reason.setWordWrap(True)
        theme.set_role(self.reason, "small")
        self.reason.hide()
        self.action_button = QPushButton()
        self.action_button.setCursor(Qt.PointingHandCursor)
        self.action_button.clicked.connect(self._on_action)

        layout.addWidget(self.icon_label)
        layout.addWidget(self.title)
        layout.addWidget(self.question, 1)
        layout.addWidget(self.reason)
        footer = QHBoxLayout()
        footer.setContentsMargins(0, 0, 0, 0)
        footer.addWidget(self.status, 1)
        footer.addWidget(self.action_button)
        layout.addLayout(footer)
        theme.on_change(self, lambda card: card._paint_icon())

    def _paint_icon(self) -> None:
        if self._state is None:
            return
        key = "muted" if self._state.status == "not_applicable" else "accent"
        self.icon_label.setPixmap(theme.icon(self._state.icon, key, 24).pixmap(24, 24))

    def set_state(self, state: CardState) -> None:
        changed_icon = self._state is None or (self._state.icon, self._state.status) != (
            state.icon, state.status)
        self._state = state
        self.title.setText(state.label)
        self.question.setText(state.question)
        self.status.setText(state.status_text)
        self.reason.setText(state.reason)
        if state.action != "why":
            self.reason.hide()
        self.action_button.setText(state.action_text)
        self.action_button.setToolTip(state.reason)
        prop = {"not_applicable": "dimmed", "needs_data": "attention",
                "needs_addon": "attention"}.get(state.status, "")
        if self.property("state") != prop:
            theme.set_prop(self, "state", prop)
            for label in self.findChildren(QLabel):
                theme.set_prop(label, "role", label.property("role"))   # re-polish children
        if changed_icon:
            self._paint_icon()

    def _on_action(self) -> None:
        if self._state is None:
            return
        if self._state.action == "why":
            self.reason.setVisible(self.reason.isHidden())
        self.actionRequested.emit(self.kind, self._state.action)


class AnalyzeGallery(QWidget):
    """Every analysis as a card, with the project's saved studies above as chips."""

    studyRequested = Signal(str)        # study id
    newStudyRequested = Signal(str)     # kind

    def __init__(self, main, parent=None):
        super().__init__(parent)
        self.main = main
        self._chip_key: tuple = ()
        self.chips: list[QPushButton] = []

        content = QWidget()
        layout = QVBoxLayout(content)
        layout.setContentsMargins(24, 18, 24, 18)
        layout.setSpacing(10)
        self.heading = QLabel("What else do you want to know?")
        theme.set_role(self.heading, "heading")
        self.subheading = QLabel("Each analysis is saved in the project with its results.")
        theme.set_role(self.subheading, "muted")
        self.banner = QLabel()
        self.banner.setWordWrap(True)
        theme.set_role(self.banner, "banner-warning")
        self.banner.hide()
        layout.addWidget(self.heading)
        layout.addWidget(self.subheading)
        layout.addWidget(self.banner)

        self.studies_label = QLabel("Your studies")
        theme.set_role(self.studies_label, "card-title")
        self._chip_row = QWidget()
        self._chip_layout = FlowLayout(self._chip_row)
        layout.addSpacing(4)
        layout.addWidget(self.studies_label)
        layout.addWidget(self._chip_row)
        self.studies_label.hide()
        self._chip_row.hide()
        layout.addSpacing(6)

        grid = QGridLayout()
        grid.setHorizontalSpacing(12)
        grid.setVerticalSpacing(12)
        self.cards: dict[str, AnalysisCard] = {}
        for i, kind in enumerate(ANALYSIS_KINDS):
            card = AnalysisCard(kind)
            card.actionRequested.connect(self._on_card_action)
            self.cards[kind] = card
            grid.addWidget(card, i // _COLUMNS, i % _COLUMNS)
        for column in range(_COLUMNS):
            grid.setColumnStretch(column, 1)
        layout.addLayout(grid)
        layout.addStretch(1)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QScrollArea.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        scroll.setWidget(content)
        theme.set_role(scroll, "plain")
        scroll.viewport().setAutoFillBackground(False)
        content.setAutoFillBackground(False)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.addWidget(scroll)

    # ---- public --------------------------------------------------------------------
    def refresh(self) -> None:
        """Update the cards in place; rebuild the chips only when they changed."""
        ctx = self.main.analysis_context()
        for kind, state in card_states(ctx).items():
            self.cards[kind].set_state(state)
        sentence = none_apply(ctx)
        self.banner.setText(sentence or "")
        self.banner.setVisible(bool(sentence))
        self._refresh_chips()

    # ---- internals -----------------------------------------------------------------
    def _chip_entries(self) -> list[tuple[str, str]]:
        entries = []
        for config in self.main.studies.configs():
            if config.kind == "keff":
                continue
            result = self.main.studies.get_result(config.study_id)
            summary = result.summary if result is not None and result.summary else "not run yet"
            entries.append((config.study_id, f"{config.name} · {summary}"))
        return entries

    def _refresh_chips(self) -> None:
        entries = self._chip_entries()
        key = tuple(entries)
        if key != self._chip_key:
            self._chip_key = key
            for chip in self.chips:
                self._chip_layout.removeWidget(chip)
                chip.deleteLater()
            self.chips = []
            for study_id, text in entries:
                chip = QPushButton(text)
                chip.setCursor(Qt.PointingHandCursor)
                theme.set_role(chip, "chip")
                chip.clicked.connect(lambda _c=False, sid=study_id: self.studyRequested.emit(sid))
                self._chip_layout.addWidget(chip)
                self.chips.append(chip)
        has = bool(entries)
        self.studies_label.setVisible(has)
        self._chip_row.setVisible(has)

    def _on_card_action(self, kind: str, action: str) -> None:
        if action in ("setup", "new"):
            self.newStudyRequested.emit(kind)
        elif action == "download":
            self.main._open_data_library(focus_category=_DATA_CATEGORY.get(kind))
            self.refresh()
        elif action == "install":
            self.main._warn_selectable(INSTALL_TITLE, INSTALL_TEXT)
        # "why" is handled by the card itself (it toggles its reason)


# ---- the open study -------------------------------------------------------------------
RUN_AGAIN_NOTE = "Run again to see the full result."
MODEL_CHANGED_NOTE = "The model changed since this result was computed."
_SUBSTEPS = (("configure", "Configure"), ("run", "Run"), ("result", "Result"))


def panel_class(kind: str):
    """The panel class that hosts a study of ``kind`` (imported lazily)."""
    if kind in ("sweep", "search"):
        from .sweep_dialog import SweepPanel
        return SweepPanel
    if kind == "moderation":
        from .moderation_dialog import ModerationPanel
        return ModerationPanel
    if kind == "poisoning":
        from .poisoning_dialog import PoisoningPanel
        return PoisoningPanel
    if kind == "mgxs":
        from .mgxs_dialog import MgxsPanel
        return MgxsPanel
    if kind == "depletion":
        from .depletion_dialog import DepletionPanel
        return DepletionPanel
    if kind == "activation":
        from .decay_dialog import DecayPanel
        return DecayPanel
    if kind == "excursion":
        from .excursion_panel import ExcursionPanel
        return ExcursionPanel
    raise KeyError(f"no analysis panel for {kind!r}")


class StudyHost(QWidget):
    """The left column of an open study: ← All analyses, the breadcrumb, the
    Configure · Run · Result strip, the panel's form and a note."""

    def __init__(self, parent=None):
        super().__init__(parent)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(8)
        self.back_button = QPushButton("← All analyses")
        self.back_button.setCursor(Qt.PointingHandCursor)
        self.crumb = QLabel("Analyze")
        theme.set_role(self.crumb, "crumb")
        head = QHBoxLayout()
        head.setContentsMargins(0, 0, 0, 0)
        head.addWidget(self.back_button)
        head.addStretch(1)
        layout.addLayout(head)
        layout.addWidget(self.crumb)

        strip = QHBoxLayout()
        strip.setContentsMargins(0, 0, 0, 0)
        strip.setSpacing(2)
        self.substeps: dict[str, QLabel] = {}
        for i, (key, text) in enumerate(_SUBSTEPS):
            if i:
                dot = QLabel("·")
                theme.set_role(dot, "muted")
                strip.addWidget(dot)
            label = QLabel(text)
            theme.set_role(label, "substep")
            label.setProperty("current", "false")
            self.substeps[key] = label
            strip.addWidget(label)
        strip.addStretch(1)
        layout.addLayout(strip)

        self.note = QLabel("")
        self.note.setWordWrap(True)
        theme.set_role(self.note, "warning")
        self.note.hide()
        layout.addWidget(self.note)

        self.forms = QStackedWidget()
        layout.addWidget(self.forms, 1)

    def set_title(self, name: str) -> None:
        self.crumb.setText(f"Analyze › {name}")

    def set_phase(self, phase: str) -> None:
        for key, label in self.substeps.items():
            value = "true" if key == phase else "false"
            if label.property("current") != value:
                theme.set_prop(label, "current", value)

    def set_note(self, text: str) -> None:
        self.note.setText(text)
        self.note.setVisible(bool(text))

    def show_form(self, form: QWidget) -> None:
        if self.forms.indexOf(form) < 0:
            self._fit_column(form)
            self.forms.addWidget(form)
        self.forms.setCurrentWidget(form)

    @staticmethod
    def _fit_column(form: QWidget) -> None:
        """Let a dialog-sized form fit the guided column: long combo items and
        wide-range spin boxes would otherwise set a minimum wider than the column and
        clip the wrapped notes beside them."""
        from PySide6.QtWidgets import QAbstractSpinBox, QComboBox

        for combo in form.findChildren(QComboBox):
            combo.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
            combo.setMinimumContentsLength(12)
        for spin in form.findChildren(QAbstractSpinBox):
            policy = spin.sizePolicy()
            policy.setHorizontalPolicy(QSizePolicy.Ignored)
            spin.setSizePolicy(policy)
            spin.setMinimumWidth(90)

    def drop_form(self, form: QWidget) -> None:
        if self.forms.indexOf(form) >= 0:
            self.forms.removeWidget(form)


class AnalyzePage(StepPage):
    key = "analyze"
    title = "Analyze"
    intro = ""

    layoutChanged = Signal()      # the shell re-reads open_id and panel.preview

    def __init__(self, main, parent=None):
        super().__init__(main, parent)
        self.gallery = AnalyzeGallery(main)
        self.gallery.studyRequested.connect(self.open_study)
        self.gallery.newStudyRequested.connect(self.new_study)
        self.host = StudyHost()
        self.host.back_button.clicked.connect(self.close_study)
        self.host.hide()
        self._layout.addWidget(self.host, 1)

        self.preview_slot = QWidget()
        slot_layout = QVBoxLayout(self.preview_slot)
        slot_layout.setContentsMargins(8, 8, 8, 8)
        self._frames_stack = QStackedWidget()
        slot_layout.addWidget(self._frames_stack)

        self.open_id: str | None = None
        self.panel = None
        self._panels: dict = {}         # study id -> panel (kept for the session)
        self._frames: dict = {}         # study id -> PreviewFrame
        self._run_again: set[str] = set()

    # ---- public --------------------------------------------------------------------
    def open_study(self, study_id: str) -> bool:
        main = self.main
        config = main.studies.get(study_id)
        if config is None or config.kind == "keff":
            return False
        try:
            cls = panel_class(config.kind)
        except KeyError:
            return False
        if self.open_id is not None and self.open_id != study_id:
            self.flush()
        panel = self._panels.get(study_id)
        if panel is None:
            panel = self._make_panel(cls, config)
        self.open_id = study_id
        self.panel = panel
        self.host.set_title(config.name)
        self.host.show_form(panel.form)
        if panel.preview is not None:
            self._frames_stack.setCurrentWidget(self._frames[study_id])
        self.host.show()
        self.refresh()
        self.layoutChanged.emit()
        return True

    def new_study(self, kind: str) -> None:
        main = self.main
        before = {c.study_id for c in main.studies.configs()}
        main._add_study(kind)
        new = [c.study_id for c in main.studies.configs() if c.study_id not in before]
        if new:
            self.open_study(new[-1])

    def close_study(self) -> None:
        if self.open_id is None:
            return
        self.flush()
        self.open_id = None
        self.panel = None
        self.host.hide()
        self.host.set_note("")
        self.refresh()
        self.layoutChanged.emit()

    def flush(self) -> None:
        """Save the open study's settings to the project."""
        if self.open_id is not None:
            self._save_params(self.open_id)

    def reset(self) -> None:
        """Stop and drop every cached panel and close the open study."""
        panels, self._panels = self._panels, {}
        frames, self._frames = self._frames, {}
        self.open_id = None
        self.panel = None
        self._run_again.clear()
        for study_id, panel in panels.items():
            panel.stop_and_wait()
            self.host.drop_form(panel.form)
            frame = frames.get(study_id)
            if frame is not None:
                self._frames_stack.removeWidget(frame)
                frame.deleteLater()
            panel.form.deleteLater()
            panel.deleteLater()
        self.host.hide()
        self.host.set_note("")
        self.layoutChanged.emit()

    def refresh(self) -> None:
        if self.open_id is None or self.panel is None:
            self.gallery.refresh()
            return
        self.host.set_phase(self.panel.phase())
        self.host.set_note(self._note_for(self.open_id))

    # ---- internals -----------------------------------------------------------------
    def _make_panel(self, cls, config):
        from .analysis_panel import PreviewFrame

        main = self.main
        study_id = config.study_id
        panel = cls(main, config.kind, self)
        panel.owner_id = study_id
        panel.load_config(config)
        result = main.studies.get_result(study_id)
        if result is not None and not panel.load_result(result):
            self._run_again.add(study_id)
            panel.status.setText(result.summary)
        panel.studyResult.connect(lambda r, sid=study_id: self._on_result(sid, r))
        panel.runningChanged.connect(lambda on, sid=study_id: self._on_running(sid, on))
        panel.progressed.connect(self._on_progress)
        self._panels[study_id] = panel
        if panel.preview is not None:
            frame = PreviewFrame(panel)
            self._frames[study_id] = frame
            self._frames_stack.addWidget(frame)
        return panel

    def _save_params(self, study_id: str) -> None:
        panel = self._panels.get(study_id)
        config = self.main.studies.get(study_id)
        if panel is None or config is None:
            return
        config.params = panel.params()
        self.main.studies.update(config)

    def _note_for(self, study_id: str) -> str:
        if study_id in self._run_again:
            return RUN_AGAIN_NOTE
        result = self.main.studies.get_result(study_id)
        signature = (result.data or {}).get("model_signature") if result is not None else None
        if signature and signature != self.main._current_signature():
            return MODEL_CHANGED_NOTE
        return ""

    def _on_result(self, study_id: str, result) -> None:
        result.data["model_signature"] = self.main._current_signature()
        self._run_again.discard(study_id)
        self.main._store_study_result(study_id, result)
        self.refresh()

    def _on_running(self, study_id: str, running: bool) -> None:
        run_bar = self.main.run_bar
        if running:
            self._save_params(study_id)
            config = self.main.studies.get(study_id)
            run_bar.start_task(config.name if config is not None else "Analysis")
        else:
            run_bar.finish()
        self.refresh()

    def _on_progress(self, done: int, total: int, text: str) -> None:
        self.main.run_bar.set_task(done, total, text)
