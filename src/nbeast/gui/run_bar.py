"""The run bar — one strip under every view: Run / Stop, progress, the batch counter,
the live k-eff readout (or the fixed-source note), the freshness badge and the
Messages button that opens the collapsed message log."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QProgressBar,
    QPushButton,
    QWidget,
)

from . import theme

_EIGEN_IDLE = "—"
_FIXED_SOURCE_TEXT = "flux / dose maps"


class RunBar(QWidget):
    def __init__(self, run_button, stop_button, badge: QLabel, messages, parent=None):
        super().__init__(parent)
        self.setAttribute(Qt.WA_StyledBackground, True)
        theme.set_role(self, "run-bar")
        self._messages = messages
        self._fixed_source = False
        self._unread = 0

        layout = QHBoxLayout(self)
        layout.setContentsMargins(10, 6, 10, 6)
        layout.setSpacing(8)
        layout.addWidget(run_button)
        layout.addWidget(stop_button)

        self.progress = QProgressBar()
        self.progress.setMaximumWidth(220)
        self.progress.setTextVisible(False)
        self.progress.hide()
        layout.addWidget(self.progress)
        self.batch_label = QLabel("")
        theme.set_role(self.batch_label, "muted")
        layout.addWidget(self.batch_label)

        layout.addSpacing(12)
        self.readout_caption = QLabel("k-eff")
        theme.set_role(self.readout_caption, "muted")
        layout.addWidget(self.readout_caption)
        self.readout_value = QLabel(_EIGEN_IDLE)
        self.readout_value.setFont(theme.numeric_font())
        self.readout_value.setTextInteractionFlags(Qt.TextSelectableByMouse)
        layout.addWidget(self.readout_value)

        layout.addStretch(1)
        layout.addWidget(badge)
        self.messages_button = QPushButton("Messages")
        self.messages_button.setCheckable(True)
        self.messages_button.setToolTip("Show or hide the message log (⌘L).")
        self.messages_button.toggled.connect(self._on_messages_toggled)
        layout.addWidget(self.messages_button)

        messages.logged.connect(self._on_logged)

    # ---- readout --------------------------------------------------------------
    def _idle_text(self) -> str:
        return _FIXED_SOURCE_TEXT if self._fixed_source else _EIGEN_IDLE

    def set_fixed_source(self, fixed: bool) -> None:
        self._fixed_source = bool(fixed)
        self.readout_caption.setText("Fixed source" if self._fixed_source else "k-eff")
        self.readout_value.setText(self._idle_text())

    def start(self, total: int) -> None:
        self.progress.setRange(0, max(int(total), 1))
        self.progress.setValue(0)
        self.progress.show()
        self.batch_label.setText(f"batch 0 / {total}")
        self.readout_value.setText(self._idle_text())

    def set_batch(self, batch: int, total: int) -> None:
        self.progress.setValue(int(batch))
        self.batch_label.setText(f"batch {batch} / {total}")

    def set_keff(self, k: float | None, std: float | None) -> None:
        if k is None:
            return                     # fixed source: keep its text
        text = f"{k:.5f}" if std is None else f"{k:.5f} ± {std:.5f}"
        self.readout_value.setText(text)

    def start_task(self, label: str) -> None:
        """A study started: an indeterminate bar and its name (the k-eff readout stays)."""
        self.progress.setRange(0, 0)
        self.progress.show()
        self.batch_label.setText(label)

    def set_task(self, done: int, total: int, text: str) -> None:
        total = max(int(total), 0)
        self.progress.setRange(0, total)        # (0, 0) = indeterminate
        if total:
            self.progress.setValue(min(int(done), total))
        self.batch_label.setText(text)

    def finish(self) -> None:
        self.progress.hide()

    # ---- messages --------------------------------------------------------------
    def _on_logged(self, level: str) -> None:
        if not self._messages.isHidden():
            return
        if level == "error":
            self.messages_button.setChecked(True)     # opens the strip, clears the count
            return
        self._unread += 1
        self.messages_button.setText(f"Messages ({self._unread})")
        if level == "warning":
            theme.set_role(self.messages_button, "warning")

    def _on_messages_toggled(self, shown: bool) -> None:
        self._messages.setVisible(shown)
        if shown:
            self._unread = 0
            self.messages_button.setText("Messages")
            theme.set_role(self.messages_button, None)
