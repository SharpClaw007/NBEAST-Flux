"""Guided step pages for the model: Template, Materials and Geometry.

Each page is a view over ``MainWindow``: it reads everything from the window in
``refresh()`` and writes through the window's existing entry points (``set_template``,
``load_example``, ``set_param``, ``_on_material_selected``), so every edit lands on
the document's undo stack exactly as an expert-mode edit does. ``refresh()`` is
idempotent and never rebuilds an editor whose fields have not changed, so a refresh
during an undo or a live edit does not steal focus or push a new command.
"""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QButtonGroup,
    QComboBox,
    QFormLayout,
    QLabel,
    QListWidget,
    QPushButton,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from nbeast.core import cad, materials, specs

from . import theme
from .document import CAD_TEMPLATE
from .parameter_form import ParameterForm


def _label(text: str = "", role: str | None = None, wrap: bool = True) -> QLabel:
    label = QLabel(text)
    label.setWordWrap(wrap)
    label.setTextInteractionFlags(Qt.TextSelectableByMouse)
    if role:
        theme.set_role(label, role)
    return label


def _section(text: str) -> QLabel:
    label = _label(text, "muted", wrap=False)
    font = label.font()
    font.setBold(True)
    label.setFont(font)
    return label


class StepPage(QWidget):
    """One guided step: a title and a one-sentence intro (shown by the shell) and the
    page body. Subclasses build their widgets in ``__init__`` and fill them in
    ``refresh``."""

    key: str = ""
    title: str = ""
    intro: str = ""

    def __init__(self, main, parent=None):
        super().__init__(parent)
        self.main = main
        self._layout = QVBoxLayout(self)
        self._layout.setContentsMargins(0, 0, 0, 0)
        self._layout.setSpacing(10)

    def refresh(self) -> None:  # pragma: no cover — every page overrides it
        pass


class CadSummary(QWidget):
    """What the guided Materials / Geometry steps show for the CAD template: the
    imported file, the material of each solid, and a way back to the import panel."""

    def __init__(self, main, parent=None):
        super().__init__(parent)
        self.main = main
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(8)
        self.file_label = _label()
        self.solids = QListWidget()
        self.solids.setSelectionMode(QListWidget.NoSelection)
        self.solids.setMaximumHeight(180)
        self.open_button = QPushButton("Open CAD import…")
        self.open_button.clicked.connect(lambda: self.main._open_cad_import())
        layout.addWidget(self.file_label)
        layout.addWidget(self.solids)
        layout.addWidget(self.open_button, 0, Qt.AlignLeft)

    @staticmethod
    def _material_label(tag: str) -> str:
        if tag in cad.MATERIAL_PRESETS:
            return cad.MATERIAL_PRESETS[tag]["label"]
        if tag.startswith(cad.LIB_TAG_PREFIX):
            mspec = materials.LIBRARY.get(tag[len(cad.LIB_TAG_PREFIX):])
            if mspec is not None:
                return mspec.label
        return tag

    def refresh(self) -> None:
        step = self.main._cad.get("step")
        self.file_label.setText(f"CAD file: {Path(step).name}" if step
                                else "No CAD file imported yet.")
        tags = list(self.main._cad.get("materials") or [])
        texts = [f"Solid {i}: {self._material_label(t)}" for i, t in enumerate(tags)]
        current = [self.solids.item(i).text() for i in range(self.solids.count())]
        if texts != current:
            self.solids.clear()
            self.solids.addItems(texts)
        self.solids.setVisible(bool(texts))


class TemplatePage(StepPage):
    key = "template"
    title = "Template"
    intro = "Choose the system to simulate, or start from one of the worked examples."

    def __init__(self, main, parent=None):
        super().__init__(main, parent)
        self.cards: dict[str, QPushButton] = {}
        self.example_buttons: dict[str, QPushButton] = {}
        self._group = QButtonGroup(self)
        self._group.setExclusive(True)

        self._layout.addWidget(_section("Templates"))
        for name, spec in specs.SPECS.items():
            text = f"{spec.label}\n{spec.geometry}"
            if spec.run_mode == "fixed source":
                text += "\nFixed source"
            self._add_card(name, text)
        self._add_card(CAD_TEMPLATE, f"{CAD_TEMPLATE}\nImport CAD…")

        self._layout.addSpacing(6)
        self._layout.addWidget(_section("Examples"))
        for label, key in main.EXAMPLES:
            button = QPushButton(label)
            button.setCursor(Qt.PointingHandCursor)
            button.setToolTip("Load this example's template, parameters and run quality.")
            button.clicked.connect(lambda _c=False, k=key: self._load_example(k))
            self.example_buttons[key] = button
            self._layout.addWidget(button)
        self._layout.addStretch(1)

    def _add_card(self, name: str, text: str) -> None:
        card = QPushButton(text)
        card.setCheckable(True)
        card.setCursor(Qt.PointingHandCursor)
        card.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        theme.set_role(card, "card")
        card.clicked.connect(lambda _c=False, n=name: self._choose(n))
        self._group.addButton(card)
        self.cards[name] = card
        self._layout.addWidget(card)

    def _choose(self, name: str) -> None:
        if name != self.main._template:
            self.main.set_template(name)
        self.refresh()      # re-check the active card (CAD reverts when unavailable)

    def _load_example(self, key: str) -> None:
        self.main.load_example(key)
        self.refresh()

    def refresh(self) -> None:
        card = self.cards.get(self.main._template)
        if card is not None and not card.isChecked():
            card.setChecked(True)


class MaterialsPage(StepPage):
    key = "materials"
    title = "Materials"
    intro = "Pick the material for each part of the model and set its composition."

    def __init__(self, main, parent=None):
        super().__init__(main, parent)
        self.pickers: dict[str, QComboBox] = {}
        self._picker_signature: tuple | None = None

        self.banner = _label(role="banner-warning")
        self.data_button = QPushButton("Open Data Library…")
        self.data_button.clicked.connect(self._open_library)
        self._picker_box = QWidget()
        self._picker_form = QFormLayout(self._picker_box)
        self._picker_form.setContentsMargins(0, 0, 0, 0)
        self._picker_form.setFieldGrowthPolicy(QFormLayout.AllNonFixedFieldsGrow)
        self.form = ParameterForm()
        self.form.edited.connect(self.main.set_param)
        self.cad = CadSummary(main)

        self._layout.addWidget(self.banner)
        self._layout.addWidget(self.data_button, 0, Qt.AlignLeft)
        self._layout.addWidget(self._picker_box)
        self._layout.addWidget(self.form)
        self._layout.addWidget(self.cad)
        self._layout.addStretch(1)

    def _missing(self) -> list:
        return [] if self.main._is_cad else self.main._unavailable_materials()

    def _open_library(self) -> None:
        missing = self._missing()
        mspec = missing[0][1] if missing else None
        focus = self.main._data_category_for(mspec) if mspec is not None else None
        self.main._open_data_library(focus_category=focus)

    def refresh(self) -> None:
        main = self.main
        is_cad = main._is_cad
        self.cad.setVisible(is_cad)
        self._picker_box.setVisible(not is_cad)
        self.form.setVisible(not is_cad)
        if is_cad:
            self.cad.refresh()
            self._set_pickers([], set())
        else:
            available = materials.available_names(main._cross_sections)
            self._set_pickers(list(main.spec.material_roles), available)
            self.form.set_fields(main.spec.params_in("Materials"),
                                 main._param_values[main._template], main._unit_system)

        missing = self._missing()
        if missing:
            labels = ", ".join((m.label if m else r.label) for r, m in missing)
            self.banner.setText(f"Needs cross-section data: {labels}")
        self.banner.setVisible(bool(missing))
        self.data_button.setVisible(bool(missing))
        self._align_labels()

    def _align_labels(self) -> None:
        """The pickers and the composition fields are two forms; give them one label
        column so their fields line up."""
        labels = [self._picker_form.labelForField(c) for c in self.pickers.values()]
        labels += [self.form._labels[k] for k in self.form.keys()]
        labels = [label for label in labels if label is not None]
        for label in labels:
            label.setMinimumWidth(0)
        width = max((label.sizeHint().width() for label in labels), default=0)
        for label in labels:
            label.setMinimumWidth(width)

    def _set_pickers(self, roles: list, available: set) -> None:
        main = self.main
        signature = (main._template, frozenset(available))
        current = main._material_values.get(main._template, {})
        if signature == self._picker_signature and all(
                self.pickers.get(r.key) is not None
                and self.pickers[r.key].findData(current.get(r.key)) >= 0 for r in roles):
            for role in roles:                   # same choices: just follow the value
                combo = self.pickers[role.key]
                index = combo.findData(current.get(role.key))
                if combo.currentIndex() != index:
                    combo.blockSignals(True)
                    combo.setCurrentIndex(index)
                    combo.blockSignals(False)
            return
        while self._picker_form.rowCount():
            self._picker_form.removeRow(0)
        self.pickers.clear()
        for role in roles:
            combo = main._make_material_combo(role, available)
            self.pickers[role.key] = combo
            self._picker_form.addRow(role.label, combo)
        self._picker_signature = signature


class GeometryPage(StepPage):
    key = "geometry"
    title = "Geometry"
    intro = "Set the dimensions of the model; the preview on the right follows every edit."

    def __init__(self, main, parent=None):
        super().__init__(main, parent)
        self.form = ParameterForm()
        self.form.edited.connect(self.main.set_param)
        self.fixed_note = _label(role="muted")
        self.error = _label(role="banner-warning")
        self.cad = CadSummary(main)
        self._layout.addWidget(self.form)
        self._layout.addWidget(self.fixed_note)
        self._layout.addWidget(self.error)
        self._layout.addWidget(self.cad)
        self._layout.addStretch(1)

    def refresh(self) -> None:
        main = self.main
        is_cad = main._is_cad
        self.cad.setVisible(is_cad)
        self.form.setVisible(not is_cad)
        if is_cad:
            self.cad.refresh()
            self.fixed_note.setVisible(False)
            self.error.setVisible(False)        # the summary says what is missing
            return
        params = main.spec.params_in("Geometry")
        self.form.set_fields(params, main._param_values[main._template], main._unit_system)
        self.fixed_note.setText(f"{main.spec.geometry} — this template's geometry is fixed.")
        self.fixed_note.setVisible(not params)
        error = main._build_error()
        self.error.setText(error or "")
        self.error.setVisible(bool(error))
