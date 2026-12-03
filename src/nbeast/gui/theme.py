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
MATERIAL_UNKNOWN = "#b0b0b0"       # a CAD solid whose material has no colour of its own
# A stable palette for downloaded library materials in the CAD import (presets carry
# their own colours); assigned by sorted position so each keeps its colour across sessions.
CAD_LIBRARY_COLORS = (
    "#e0533d", "#3d7de0", "#4caf50", "#b569c9", "#e0a53d", "#39b7c4",
    "#d1477f", "#7a8b3d", "#6d6df0", "#c98a4b", "#5aa469", "#a05fb0",
)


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


# ---- applying the theme -------------------------------------------------------
_SHEET = """
QMainWindow, QDialog { background: $bg; }
QWidget:disabled { color: $disabled; }
QMenuBar { background: $bar; border-bottom: 1px solid $line; }
QMenuBar::item { background: transparent; padding: 4px 10px; border-radius: 4px; }
QMenuBar::item:selected { background: $selection; color: $selection_text; }
QMenu { background: $panel; border: 1px solid $line; padding: 4px; }
QMenu::item { padding: 5px 22px 5px 22px; border-radius: 4px; }
QMenu::item:selected { background: $selection; color: $selection_text; }
QMenu::item:disabled { color: $disabled; }
QMenu::separator { height: 1px; background: $line; margin: 4px 8px; }
QToolBar { background: $bar; border: 0; border-bottom: 1px solid $line; padding: 5px 8px;
           spacing: 6px; }
QToolBar::separator { width: 1px; background: $line; margin: 4px 6px; }
QStatusBar { background: $bar; border-top: 1px solid $line; color: $muted; }
QStatusBar::item { border: 0; }
QSplitter::handle { background: $line; }
QSplitter::handle:horizontal { width: 1px; }
QSplitter::handle:vertical { height: 1px; }

QTabWidget::pane { border: 1px solid $line; border-radius: 8px; background: $bg; top: -1px; }
QTabBar { qproperty-drawBase: 0; }
QTabBar::tab { background: transparent; color: $muted; padding: 5px 14px; margin: 3px 2px 6px 2px;
               border-radius: 6px; }
QTabBar::tab:hover { color: $text; background: $neutral_bg; }
QTabBar::tab:selected { background: $selection; color: $selection_text; font-weight: 600; }

QTreeView, QListView, QTableView { background: $panel; alternate-background-color: $field;
    border: 1px solid $line; border-radius: 8px; outline: 0; gridline-color: $line; }
QTreeView::item, QListView::item { padding: 3px 4px; border-radius: 4px; }
QTreeView::item:selected, QListView::item:selected, QTableView::item:selected {
    background: $selection; color: $selection_text; }
QTreeView::item:disabled, QListView::item:disabled { color: $disabled; }
QHeaderView::section { background: $bar; color: $muted; border: 0;
    border-bottom: 1px solid $line; padding: 5px 8px; font-weight: 600; }
QTableCornerButton::section { background: $bar; border: 0; }

QLineEdit, QTextEdit, QPlainTextEdit { background: $field; border: 1px solid $line;
    border-radius: 6px; padding: 4px 8px; selection-background-color: $selection;
    selection-color: $selection_text; }
QLineEdit:focus, QTextEdit:focus, QPlainTextEdit:focus { border-color: $accent; }
QLineEdit:disabled { color: $disabled; }

QPushButton { background: $panel; border: 1px solid $line; border-radius: 6px;
              padding: 5px 14px; }
QPushButton:hover { border-color: $accent; }
QPushButton:pressed { background: $selection; }
QPushButton:disabled { color: $disabled; background: $bar; border-color: $line; }
QPushButton:default { border-color: $accent; }
QPushButton[role="primary"] { background: $accent; border-color: $accent; color: $on_accent;
                              font-weight: 600; }
QPushButton[role="run"] { background: $run; border-color: $run; color: #ffffff;
                          font-weight: 600; }
QPushButton[role="stop"] { background: $stop; border-color: $stop; color: #ffffff;
                           font-weight: 600; }
QPushButton[role="warning"] { color: $warning; border-color: $warning; }
QWidget[role="run-bar"] { background: $bar; border-top: 1px solid $line; }

QWidget[role="step-bar"] { background: $bar; border-bottom: 1px solid $line; }
QWidget[role="guided-column"] { background: $bar; }
QScrollArea[role="plain"] { background: transparent; border: 0; }
QLabel[role="heading"] { font-size: 18px; font-weight: 600; }
QLabel[role="project"] { font-weight: 600; }
QPushButton[role="step"] { background: transparent; border: 0; border-radius: 0;
    border-bottom: 2px solid transparent; color: $muted; padding: 6px 10px; }
QPushButton[role="step"]:hover { color: $text; }
QPushButton[role="step"][state="done"] { color: $text; }
QPushButton[role="step"][state="attention"] { color: $warning; }
QPushButton[role="step"][current="true"] { color: $accent; border-bottom: 2px solid $accent;
                                           font-weight: 600; }
QPushButton[role="step"]:disabled { color: $disabled; background: transparent; }
QPushButton[role="card"] { background: $panel; border: 1px solid $line; border-radius: 8px;
                           text-align: left; padding: 10px; }
QPushButton[role="card"]:checked { border-color: $accent; background: $selection; }
QPushButton[role="segment"] { background: $field; border: 1px solid $line; }
QPushButton[role="segment"]:checked { background: $accent; border-color: $accent;
                                      color: $on_accent; }
QPushButton[role="segment"]:checked:disabled { background: $neutral_bg; border-color: $line;
                                               color: $disabled; }
QPushButton[role="primary"]:disabled, QPushButton[role="run"]:disabled,
QPushButton[role="stop"]:disabled { background: $neutral_bg; border-color: $line;
                                    color: $disabled; }

QProgressBar { background: $neutral_bg; border: 0; border-radius: 4px; text-align: center;
               min-height: 8px; }
QProgressBar::chunk { background: $accent; border-radius: 4px; }

QScrollBar:vertical { background: transparent; width: 10px; margin: 0; }
QScrollBar:horizontal { background: transparent; height: 10px; margin: 0; }
QScrollBar::handle { background: $line; border-radius: 4px; margin: 2px; }
QScrollBar::handle:vertical { min-height: 28px; }
QScrollBar::handle:horizontal { min-width: 28px; }
QScrollBar::handle:hover { background: $disabled; }
QScrollBar::add-line, QScrollBar::sub-line { width: 0; height: 0; }
QScrollBar::add-page, QScrollBar::sub-page { background: transparent; }

QToolTip { background: $panel; color: $text; border: 1px solid $line; padding: 4px 6px; }
QGroupBox { border: 1px solid $line; border-radius: 8px; margin-top: 10px; padding-top: 8px; }
QGroupBox::title { subcontrol-origin: margin; left: 10px; padding: 0 4px; color: $muted; }

QLabel[role="muted"] { color: $muted; }
QLabel[role="caption"] { color: $muted; padding: 4px; }
QLabel[role="small"] { color: $muted; font-size: 11px; }
QLabel[role="good"] { color: $good; }
QLabel[role="warning"] { color: $warning; }
QLabel[role="danger"] { color: $danger; }
QLabel[role="badge-good"], QLabel[role="badge-warning"], QLabel[role="badge-danger"],
QLabel[role="badge-neutral"] { border-radius: 7px; padding: 3px 10px; font-weight: 600; }
QLabel[role="badge-good"] { color: $good; background: $good_bg; }
QLabel[role="badge-warning"] { color: $warning; background: $warning_bg; }
QLabel[role="badge-danger"] { color: $danger; background: $danger_bg; }
QLabel[role="badge-neutral"] { color: $muted; background: $neutral_bg; }
QLabel[role="banner-warning"] { color: $warning; background: $warning_bg;
    border: 1px solid $warning; border-radius: 6px; padding: 6px 8px; }
QFrame[role="card"], QLabel[role="card"] { background: $panel; border: 1px solid $line;
                                           border-radius: 8px; }
QFrame[role="card"]:hover { border-color: $accent; }
QLabel[role="card-title"] { font-weight: 600; }
QLabel[role="card-status"] { color: $muted; font-size: 11px; }
QFrame[role="card"][state="dimmed"] QLabel { color: $muted; }
QFrame[role="card"][state="dimmed"]:hover { border-color: $line; }
QFrame[role="card"][state="attention"] QLabel[role="card-status"] { color: $warning; }
QPushButton[role="chip"] { background: $field; border: 1px solid $line; border-radius: 12px;
                           padding: 3px 10px; }
QPushButton[role="chip"]:hover { border-color: $accent; }
QLabel[role="crumb"] { color: $muted; font-weight: 600; }
QLabel[role="substep"] { color: $muted; padding: 2px 6px; }
QLabel[role="substep"][current="true"] { color: $accent; font-weight: 600;
                                         border-bottom: 2px solid $accent; }
"""


def build_stylesheet(p: Palette) -> str:
    from dataclasses import asdict
    from string import Template

    values = {k: v for k, v in asdict(p).items() if isinstance(v, str)}
    return Template(_SHEET).substitute(values)


def build_qpalette(p: Palette):
    from PySide6.QtGui import QPalette

    pal = QPalette()
    roles = {
        QPalette.Window: p.bg, QPalette.WindowText: p.text,
        QPalette.Base: p.field, QPalette.AlternateBase: p.panel,
        QPalette.Text: p.text, QPalette.PlaceholderText: p.muted,
        QPalette.Button: p.panel, QPalette.ButtonText: p.text,
        QPalette.Highlight: p.selection, QPalette.HighlightedText: p.selection_text,
        QPalette.ToolTipBase: p.panel, QPalette.ToolTipText: p.text,
        QPalette.Link: p.accent, QPalette.BrightText: p.on_accent,
        QPalette.Light: p.line, QPalette.Midlight: p.line, QPalette.Mid: p.line,
        QPalette.Dark: p.bar, QPalette.Shadow: p.bar,
    }
    if hasattr(QPalette, "Accent"):
        roles[QPalette.Accent] = p.accent
    for role, value in roles.items():
        pal.setColor(role, QColor(value))
    for role in (QPalette.WindowText, QPalette.Text, QPalette.ButtonText):
        pal.setColor(QPalette.Disabled, role, QColor(p.disabled))
    return pal


def apply(app, name: str | None = None) -> None:
    """Theme the whole application. ``name=None`` uses the saved preference."""
    set_current(name if name is not None else saved_name())
    p = current()
    app.setStyle("Fusion")
    app.setPalette(build_qpalette(p))
    app.setStyleSheet(build_stylesheet(p))


def set_prop(widget, name: str, value) -> None:
    """Set a dynamic property the stylesheet selects on (``role``, ``state``,
    ``current`` …) and re-polish, so it takes effect on a live widget."""
    widget.setProperty(name, value)
    style = widget.style()
    style.unpolish(widget)
    style.polish(widget)
    widget.update()


def set_role(widget, role: str | None) -> None:
    """Give ``widget`` a theme role (``muted``, ``primary``, ``badge-good`` …); the
    stylesheet styles it."""
    set_prop(widget, "role", role)


def numeric_font(base=None):
    """``base`` (or the application font) with tabular figures, so digits don't jitter in
    live readouts. The family is never changed — the app uses the system UI font."""
    from PySide6.QtGui import QFont
    from PySide6.QtWidgets import QApplication

    font = QFont(base) if base is not None else QFont(QApplication.font())
    try:
        font.setFeature(QFont.Tag("tnum"), 1)
    except (AttributeError, TypeError):    # Qt without font features: leave it as is
        pass
    return font


# ---- persistence --------------------------------------------------------------
_SETTINGS_KEY = "appearance/theme"


def _settings():
    from PySide6.QtCore import QSettings

    return QSettings("NBEAST", "NBEAST")


def saved_name() -> str:
    """The saved theme name; anything unknown (hand-edited, future version) is dark."""
    value = _settings().value(_SETTINGS_KEY, "dark")
    return value if isinstance(value, str) and value in PALETTES else "dark"


def save_name(name: str) -> None:
    _settings().setValue(_SETTINGS_KEY, name)


# ---- plots ----------------------------------------------------------------------
# Plots and plot items register here (weakly) so a theme switch restyles what is already
# on screen. Each binding is (weakref to the object, function that restyles it).
import weakref  # noqa: E402

_bindings: list[tuple[weakref.ref, object]] = []
_hooked = False


def _alive(obj) -> bool:
    """False once the Qt object behind a Python wrapper has been deleted."""
    import shiboken6

    return obj is not None and shiboken6.isValid(obj)


def _bind(obj, restyle, now: bool = True) -> None:
    """Style ``obj`` (now and) on every theme change, for as long as it lives. Holds only
    a weak reference, and uses one shared signal connection however many are bound."""
    global _hooked
    if now:
        restyle(obj)
    if len(_bindings) >= 256 and len(_bindings) % 256 == 0:     # shed the dead as we grow
        _bindings[:] = [(r, f) for r, f in _bindings if _alive(r())]
    _bindings.append((weakref.ref(obj), restyle))
    if not _hooked:
        notifier().changed.connect(_restyle_all)
        _hooked = True


def _restyle_all(_name: str = "") -> None:
    alive = []
    for ref, restyle in _bindings:
        obj = ref()
        if not _alive(obj):
            continue
        try:
            restyle(obj)
        except RuntimeError:        # the Qt object behind the wrapper is already deleted
            continue
        alive.append((ref, restyle))
    _bindings[:] = alive


def on_change(owner, restyle) -> None:
    """Call ``restyle(owner)`` on every theme change while ``owner`` is alive. Use this
    rather than connecting to :func:`notifier` directly: a lambda connected there keeps
    a closed widget alive and fires on it after Qt has deleted it."""
    _bind(owner, restyle, now=False)


def _style_plot_now(plot) -> None:
    import pyqtgraph as pg

    p = current()
    plot.setBackground(p.canvas)
    item = plot.getPlotItem()
    for name in ("left", "bottom", "right", "top"):
        axis = item.getAxis(name)
        axis.setPen(pg.mkPen(p.line))
        axis.setTextPen(pg.mkPen(p.muted))
    if item.legend is not None:
        item.legend.setLabelTextColor(p.text)
        item.legend.update()


def style_plot(plot) -> None:
    """Theme a ``pg.PlotWidget`` (background, axes, tick + label text, legend)."""
    _bind(plot, _style_plot_now)


def bind_pen(item, key: str | int, **pen_kwargs) -> None:
    """Give a curve or line its pen from a palette field name or a series index."""
    import pyqtgraph as pg

    _bind(item, lambda it: it.setPen(pg.mkPen(_resolve(key), **pen_kwargs)))


def bind_symbols(item, key: str | int) -> None:
    """Give a curve's point symbols their pen + fill from the palette."""
    def restyle(it):
        it.setSymbolPen(color(key))
        it.setSymbolBrush(color(key))

    _bind(item, restyle)


def brush(key: str | int, alpha: int = 255):
    from PySide6.QtGui import QBrush

    return QBrush(color(key, alpha))


def bind_brush(item, key: str | int, alpha: int = 255) -> None:
    """Give a filled item (e.g. an uncertainty band) its fill from the palette."""
    _bind(item, lambda it: it.setBrush(brush(key, alpha)))


# ---- icons ------------------------------------------------------------------------
def icon(name: str, key: str | int = "text", size: int = 16):
    """A bundled SVG icon tinted with a palette colour. Built fresh each call, so a
    caller that re-asks after a theme change gets the new colour."""
    from pathlib import Path

    from PySide6.QtCore import QByteArray, Qt
    from PySide6.QtGui import QIcon, QPainter, QPixmap
    from PySide6.QtSvg import QSvgRenderer

    path = Path(__file__).parent / "icons" / f"{name}.svg"
    if not path.is_file():
        raise KeyError(f"no icon named {name!r}")
    svg = path.read_text().replace("currentColor", _resolve(key))
    renderer = QSvgRenderer(QByteArray(svg.encode()))
    result = QIcon()
    for scale in (1, 2):
        pixmap = QPixmap(size * scale, size * scale)
        pixmap.fill(Qt.transparent)
        painter = QPainter(pixmap)
        renderer.render(painter)
        painter.end()
        pixmap.setDevicePixelRatio(scale)
        result.addPixmap(pixmap)
    return result
