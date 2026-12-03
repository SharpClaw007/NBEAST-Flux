"""The step bar — the guided shell's seven numbered steps, each showing its state.

A step is a guide, not a gate: every button is clickable except an ``unavailable``
step, whose reason is the tooltip. The bar only requests a step (``stepRequested``);
the shell decides and calls ``set_current``."""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QHBoxLayout, QPushButton, QWidget

from . import steps, theme

_ICONS = {"done": ("check", "good"), "attention": ("triangle-alert", "warning")}


class StepBar(QWidget):
    stepRequested = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._buttons: dict[str, QPushButton] = {}
        self._status: dict[str, str] = {}
        self._current = steps.STEPS[0][0]
        layout = QHBoxLayout(self)
        layout.setContentsMargins(8, 0, 8, 0)
        layout.setSpacing(2)
        for number, (key, label) in enumerate(steps.STEPS, start=1):
            button = QPushButton(f"{number}  {label}")
            button.setCursor(Qt.PointingHandCursor)
            button.setFocusPolicy(Qt.TabFocus)
            theme.set_role(button, "step")
            button.clicked.connect(lambda _checked=False, k=key: self.stepRequested.emit(k))
            self._buttons[key] = button
            layout.addWidget(button)
        layout.addStretch(1)
        self.set_current(self._current)
        theme.on_change(self, lambda bar: bar._apply_icons())

    # ---- public -----------------------------------------------------------------
    def set_states(self, states: dict[str, steps.StepState]) -> None:
        for key, state in states.items():
            button = self._buttons[key]
            self._status[key] = state.status
            button.setEnabled(state.status != "unavailable")
            button.setToolTip(state.reason)
            theme.set_prop(button, "state", state.status)
        self._apply_icons()

    def set_current(self, key: str) -> None:
        self._current = key
        for k, button in self._buttons.items():
            theme.set_prop(button, "current", "true" if k == key else "false")

    def current(self) -> str:
        return self._current

    def button(self, key: str) -> QPushButton:
        return self._buttons[key]

    # ---- icons ------------------------------------------------------------------
    def _apply_icons(self) -> None:
        """Icons are tinted at build time, so they are rebuilt on a theme change."""
        from PySide6.QtGui import QIcon

        for key, button in self._buttons.items():
            spec = _ICONS.get(self._status.get(key, ""))
            button.setIcon(theme.icon(*spec) if spec else QIcon())
