"""The app-wide theme — the one place colours are defined.

Two palettes with identical keys (``dark`` is the default, ``light`` the variant). Every
other GUI module asks this module for a colour, a widget role, a plot style or an icon
instead of naming a colour itself; ``tests/test_theme_lint.py`` enforces that.

Importing this module needs no ``QApplication``, and a window built without
:func:`apply` (as the tests do) still works — :func:`current` is dark by default.
"""

from __future__ import annotations

from dataclasses import dataclass

from PySide6.QtCore import QObject, Signal
from PySide6.QtGui import QColor


@dataclass(frozen=True)
class Palette:
    name: str
    bg: str               # window background
    bar: str              # menu / tool / status bars
    panel: str            # side panes, cards, buttons
    field: str            # editable fields, list backgrounds
    line: str             # borders and dividers
    text: str
    muted: str            # secondary text
    disabled: str
    accent: str
    on_accent: str        # text on an accent fill
    selection: str
    selection_text: str
    canvas: str           # plot + geometry backgrounds
    good: str
    good_bg: str
    warning: str
    warning_bg: str
    danger: str
    danger_bg: str
    neutral_bg: str
    void: str             # empty space in the geometry preview
    run: str
    stop: str
    series: tuple[str, ...]   # plot series cycle (6)


DARK = Palette(
    name="dark",
    bg="#0d1626", bar="#0a1220", panel="#111d31", field="#16243b", line="#22324c",
    text="#e3eaf4", muted="#8fa0b8", disabled="#607088",
    accent="#35d0ff", on_accent="#04121f",
    selection="#12344d", selection_text="#7fe0ff",
    canvas="#091120",
    good="#4cd08a", good_bg="#12301f",
    warning="#ffb454", warning_bg="#3a2a10",
    danger="#ff6b5e", danger_bg="#3b1512",
    neutral_bg="#1a2a44", void="#1a2333",
    run="#34c759", stop="#ff3b30",
    series=("#35d0ff", "#ff9f43", "#4cd08a", "#c792ea", "#ff6b5e", "#8fa0b8"),
)

LIGHT = Palette(
    name="light",
    bg="#ffffff", bar="#f7f8fa", panel="#f5f7fa", field="#ffffff", line="#dde2e9",
    text="#18212c", muted="#5b6676", disabled="#838e9e",
    accent="#097ab7", on_accent="#ffffff",
    selection="#e3f4fc", selection_text="#075a85",
    canvas="#ffffff",
    good="#1c7b44", good_bg="#e4f6ea",
    warning="#9c5900", warning_bg="#fbecd2",
    danger="#c0392b", danger_bg="#fde8e6",
    neutral_bg="#e9edf3", void="#f2f2f2",
    run="#34c759", stop="#ff3b30",
    series=("#1f77b4", "#e67e22", "#2e9d5b", "#7b4fb5", "#c0392b", "#5b6676"),
)

PALETTES: dict[str, Palette] = {"dark": DARK, "light": LIGHT}

# Material category → fill colour in the geometry preview. The same in both themes, so a
# model looks like the same model whichever theme draws it.
MATERIAL_COLORS: dict[str, str] = {
    "fuel": "#e2703a",
    "moderator": "#4a90d9",
    "coolant": "#7fc3e8",
    "cladding": "#9aa0a8",
    "structural": "#b09a6d",
    "absorber": "#6f5b9e",
    "reflector": "#5aa877",
}
MATERIAL_FALLBACK = "#c9b458"


class ThemeNotifier(QObject):
    """Emits ``changed(name)`` when the current theme changes."""

    changed = Signal(str)


_current: Palette = DARK
_notifier: ThemeNotifier | None = None


def notifier() -> ThemeNotifier:
    global _notifier
    if _notifier is None:
        _notifier = ThemeNotifier()
    return _notifier


def current() -> Palette:
    return _current


def set_current(name: str) -> None:
    """Make ``name`` the current palette; notify only when it actually changes."""
    global _current
    if name not in PALETTES:
        raise ValueError(f"unknown theme {name!r} (have: {', '.join(PALETTES)})")
    if _current.name == name:
        return
    _current = PALETTES[name]
    notifier().changed.emit(name)


def _resolve(key: str | int) -> str:
    """A palette field name, or an index into the plot series cycle."""
    p = current()
    if isinstance(key, int):
        return p.series[key % len(p.series)]
    return getattr(p, key)


def color(key: str | int, alpha: int = 255) -> QColor:
    c = QColor(_resolve(key))
    c.setAlpha(alpha)
    return c


def _luminance(hex_color: str) -> float:
    c = QColor(hex_color)

    def channel(v: float) -> float:
        return v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4

    return (0.2126 * channel(c.redF()) + 0.7152 * channel(c.greenF())
            + 0.0722 * channel(c.blueF()))


def contrast(a: str, b: str) -> float:
    """WCAG contrast ratio between two colours (1 … 21)."""
    la, lb = _luminance(a), _luminance(b)
    hi, lo = max(la, lb), min(la, lb)
    return (hi + 0.05) / (lo + 0.05)
