"""The run arbiter: the single owner of "something is running".

The baseline run, the excursion and every analysis panel acquire it before they
start and release it when they end. Its ``changed`` signal drives Run / Stop
enablement and the model edit lock; ``cancel`` stops whoever holds it. No widgets.
"""

from __future__ import annotations

from typing import Callable

from PySide6.QtCore import QObject, Signal


class RunArbiter(QObject):
    changed = Signal(bool)          # busy

    def __init__(self, parent=None):
        super().__init__(parent)
        self._owner: str | None = None
        self._cancel: Callable[[], None] | None = None

    @property
    def busy(self) -> bool:
        return self._owner is not None

    @property
    def owner(self) -> str | None:
        return self._owner

    def acquire(self, owner: str, cancel: Callable[[], None]) -> bool:
        """Take the arbiter. ``False``, and nothing changes, when it is already held."""
        if self._owner is not None:
            return False
        self._owner = owner
        self._cancel = cancel
        self.changed.emit(True)
        return True

    def release(self, owner: str) -> None:
        """Give the arbiter back. A no-op unless ``owner`` holds it."""
        if self._owner is None or self._owner != owner:
            return
        self._owner = None
        self._cancel = None
        self.changed.emit(False)

    def cancel(self) -> None:
        """Ask the holder to stop. A no-op when idle."""
        if self._cancel is not None:
            self._cancel()
