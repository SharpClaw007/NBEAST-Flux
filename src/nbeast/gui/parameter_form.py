"""ParameterForm — labelled, unit-aware editors for a list of template parameters.

Values come in and go out in stored units (cm for lengths); in the US system lengths
are shown and edited in inches. Only user edits emit ``edited``: ``set_value`` and a
same-fields ``set_fields`` update the editors with their signals blocked, so an undo
that refreshes the form never pushes a new undo command.
"""

from __future__ import annotations

import math

from PySide6.QtCore import Signal
from PySide6.QtWidgets import QDoubleSpinBox, QFormLayout, QLabel, QSpinBox, QWidget

from nbeast.core import specs, units


def _decimals(editor) -> int:
    return 0 if isinstance(editor, QSpinBox) else editor.decimals()


class ParameterForm(QWidget):
    # (key, value in stored units). The value is an ``int`` for ``kind == "int"``
    # parameters and a ``float`` otherwise — what MainWindow.set_param stores.
    edited = Signal(str, object)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._layout = QFormLayout(self)
        self._layout.setContentsMargins(0, 0, 0, 0)
        self._layout.setFieldGrowthPolicy(QFormLayout.AllNonFixedFieldsGrow)
        self._signature: tuple | None = None
        self._editors: dict[str, QSpinBox | QDoubleSpinBox] = {}
        self._labels: dict[str, QLabel] = {}
        self._factors: dict[str, float] = {}     # stored value / displayed value

    # ---- public -----------------------------------------------------------------
    def set_fields(self, params: list[specs.Parameter], values: dict,
                   unit_system: str) -> None:
        # The whole Parameter (not only its key): two templates can share a key with
        # different ranges, and those editors must be rebuilt.
        signature = (tuple(params), unit_system)
        if signature != self._signature:
            self._rebuild(params, values, unit_system)
            self._signature = signature
            return
        for p in params:
            if p.key in values:
                self.set_value(p.key, values[p.key])

    def set_value(self, key: str, value: float) -> None:
        editor = self._editors[key]
        shown = value / self._factors[key]
        shown = int(round(shown)) if isinstance(editor, QSpinBox) else shown
        # Already showing it: leave the text alone. Rewriting it would reformat what the
        # user is in the middle of typing ("1" -> "1.000 cm") and reject the next key.
        if math.isclose(editor.value(), shown, rel_tol=0.0, abs_tol=10.0 ** -(_decimals(editor) + 1)):
            return
        editor.blockSignals(True)
        try:
            editor.setValue(shown)
        finally:
            editor.blockSignals(False)

    def editor(self, key: str) -> QSpinBox | QDoubleSpinBox:
        return self._editors[key]

    def keys(self) -> list[str]:
        return list(self._editors)

    def label_text(self, key: str) -> str:
        return self._labels[key].text()

    # ---- rows -------------------------------------------------------------------
    def _rebuild(self, params, values: dict, unit_system: str) -> None:
        while self._layout.rowCount():
            self._layout.removeRow(0)            # deletes the row's widgets
        self._editors.clear()
        self._labels.clear()
        self._factors.clear()
        for p in params:
            editor, factor = self._make_editor(p, unit_system)
            self._factors[p.key] = factor
            self._editors[p.key] = editor
            label = QLabel(p.label)
            label.setBuddy(editor)
            self._labels[p.key] = label
            self._layout.addRow(label, editor)
            self.set_value(p.key, values.get(p.key, p.default))
            if p.kind == "int":
                editor.valueChanged.connect(
                    lambda v, key=p.key: self.edited.emit(key, int(v)))
            else:
                editor.valueChanged.connect(
                    lambda v, key=p.key, f=factor: self.edited.emit(key, float(v) * f))

    @staticmethod
    def _make_editor(p: specs.Parameter, unit_system: str):
        is_us_length = units.is_length(p.unit) and unit_system == units.US
        unit = units.length_unit(unit_system) if units.is_length(p.unit) else p.unit
        suffix = f" {unit}" if unit else ""
        if p.kind == "int":
            editor = QSpinBox()
            editor.setRange(int(p.minimum), int(p.maximum))
            editor.setSingleStep(max(int(p.step), 1))
            editor.setSuffix(suffix)
            return editor, 1.0
        f = units.CM_PER_INCH if is_us_length else 1.0
        editor = QDoubleSpinBox()
        editor.setDecimals(p.decimals + (1 if is_us_length else 0))
        editor.setRange(p.minimum / f, p.maximum / f)
        editor.setSingleStep(p.step / f)
        editor.setSuffix(suffix)
        return editor, f
