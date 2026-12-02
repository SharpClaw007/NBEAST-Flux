"""The app-wide theme: palettes, application, roles, plots, icons, live switching."""

import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
pytest.importorskip("PySide6")

from nbeast.gui import theme  # noqa: E402


@pytest.fixture(scope="module")
def qapp():
    from PySide6.QtWidgets import QApplication

    app = QApplication.instance() or QApplication([])
    yield app
    app.setStyleSheet("")


@pytest.fixture(autouse=True)
def _reset_theme():
    yield
    theme.set_current("dark")


# ---- Task 1: palettes and the current theme ---------------------------------
def test_palettes_share_keys_and_are_valid_colours(qapp):
    from dataclasses import fields

    from PySide6.QtGui import QColor

    for p in theme.PALETTES.values():
        for f in fields(p):
            if f.name in ("name", "series"):
                continue
            assert QColor(getattr(p, f.name)).isValid(), (p.name, f.name)
        assert len(p.series) == 6


@pytest.mark.parametrize("name", ["dark", "light"])
def test_contrast_floors(name):
    p = theme.PALETTES[name]
    for surface in (p.bg, p.panel, p.field, p.canvas):
        assert theme.contrast(p.text, surface) >= 7.0
        assert theme.contrast(p.muted, surface) >= 4.5
        assert theme.contrast(p.disabled, surface) >= 3.0
    assert theme.contrast(p.on_accent, p.accent) >= 4.5
    assert theme.contrast(p.selection_text, p.selection) >= 4.5
    for fg, bg in ((p.good, p.good_bg), (p.warning, p.warning_bg), (p.danger, p.danger_bg)):
        assert theme.contrast(fg, bg) >= 4.5


def test_default_is_dark_and_switch_notifies(qapp):
    assert theme.current().name == "dark"
    seen = []
    theme.notifier().changed.connect(seen.append)
    theme.set_current("light")
    theme.set_current("light")
    assert theme.current() is theme.LIGHT and seen == ["light"]


def test_unknown_name_raises():
    with pytest.raises(ValueError):
        theme.set_current("solarized")


def test_color_helper(qapp):
    assert theme.color("accent").name() == "#35d0ff"
    assert theme.color("accent", alpha=60).alpha() == 60
