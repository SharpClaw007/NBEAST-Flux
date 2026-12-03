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
    app.setStyleSheet("")                       # don't leak the theme into other modules
    app.setPalette(app.style().standardPalette())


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


# ---- Task 2: applying the theme to the application ---------------------------
@pytest.fixture
def settings(tmp_path, monkeypatch):
    """Theme persistence goes to a throwaway ini file, never the user's real settings."""
    from PySide6.QtCore import QSettings

    path = str(tmp_path / "s.ini")
    monkeypatch.setattr(theme, "_settings", lambda: QSettings(path, QSettings.IniFormat))


@pytest.mark.parametrize("name", ["dark", "light"])
def test_apply_sets_style_palette_and_sheet(qapp, name):
    from PySide6.QtGui import QPalette

    theme.apply(qapp, name)
    p = theme.PALETTES[name]
    assert qapp.palette().color(QPalette.Window).name() == p.bg
    assert p.accent in qapp.styleSheet()
    assert theme.current() is p
    # With a stylesheet set, Qt wraps the style in an unnamed proxy; drop the sheet to
    # see the base style underneath.
    qapp.setStyleSheet("")
    assert qapp.style().objectName().lower() == "fusion"


def test_saved_name_defaults_and_rejects_garbage(settings):
    assert theme.saved_name() == "dark"
    theme._settings().setValue("appearance/theme", "solarized")
    assert theme.saved_name() == "dark"
    theme.save_name("light")
    assert theme.saved_name() == "light"


def test_apply_without_name_uses_saved(qapp, settings):
    theme.save_name("light")
    theme.apply(qapp)
    assert theme.current().name == "light"


def test_set_role_sets_property(qapp):
    from PySide6.QtWidgets import QLabel

    lab = QLabel("x")
    theme.set_role(lab, "muted")
    assert lab.property("role") == "muted"


def test_numeric_font_keeps_family(qapp):
    f = theme.numeric_font()
    assert f.family() == qapp.font().family()


def test_stylesheet_has_every_role():
    sheet = theme.build_stylesheet(theme.DARK)
    for role in ("primary", "run", "stop", "muted", "caption", "good", "warning", "danger",
                 "badge-good", "badge-warning", "badge-danger", "badge-neutral", "card",
                 "banner-warning"):
        assert f'role="{role}"' in sheet


# ---- Task 3: roles on real widgets -------------------------------------------
def test_main_window_builds_without_apply(qapp, tmp_path):
    from nbeast.gui.main_window import MainWindow

    qapp.setStyleSheet("")
    win = MainWindow(run_root=tmp_path, project_dir=tmp_path / "p")
    win.set_template("Pin cell")
    for state, role in (("fresh", "badge-good"), ("stale", "badge-warning"),
                        ("saved", "badge-neutral"), ("none", "badge-neutral")):
        win._set_freshness(state)
        assert win._fresh_badge.property("role") == role
    win.close()


# ---- Task 4: plots follow the theme ------------------------------------------
def test_style_plot_follows_theme(qapp):
    import pyqtgraph as pg

    plot = pg.PlotWidget()
    theme.style_plot(plot)
    assert plot.backgroundBrush().color().name() == theme.DARK.canvas
    theme.set_current("light")
    assert plot.backgroundBrush().color().name() == theme.LIGHT.canvas


def test_bind_pen_follows_theme(qapp):
    import pyqtgraph as pg

    plot = pg.PlotWidget()
    curve = plot.plot([0, 1], [0, 1])
    theme.bind_pen(curve, 0, width=2)
    assert curve.opts["pen"].color().name() == theme.DARK.series[0]
    theme.set_current("light")
    assert curve.opts["pen"].color().name() == theme.LIGHT.series[0]
    line = plot.addLine(y=1.0)
    theme.bind_pen(line, "danger")
    assert line.pen.color().name() == theme.LIGHT.danger


def test_dead_plots_do_not_break_switching(qapp):
    import gc

    import pyqtgraph as pg

    plot = pg.PlotWidget()
    theme.style_plot(plot)
    del plot
    gc.collect()
    theme.set_current("light")
    theme.set_current("dark")       # must not raise


def test_convergence_monitor_uses_theme(qapp):
    from nbeast.gui.monitor import ConvergenceMonitor

    mon = ConvergenceMonitor()
    assert mon._k_plot.backgroundBrush().color().name() == theme.DARK.canvas


# ---- Task 5: custom-painted widgets follow the theme --------------------------
@pytest.mark.parametrize("name", ["dark", "light"])
def test_geometry_view_paints_theme_background(qapp, name):
    from nbeast.gui.geometry_view import GeometryView

    theme.set_current(name)
    view = GeometryView()
    view.resize(300, 200)
    img = view.grab().toImage()
    assert img.pixelColor(2, 2).name() == theme.PALETTES[name].canvas


def test_geometry_view_repaints_on_switch(qapp):
    from nbeast.gui.geometry_view import GeometryView

    view = GeometryView()
    view.resize(300, 200)
    theme.set_current("light")
    assert view.grab().toImage().pixelColor(2, 2).name() == theme.LIGHT.canvas


@pytest.mark.parametrize("name", ["dark", "light"])
def test_element_cell_states_are_readable(qapp, name):
    from nbeast.gui import data_library

    theme.set_current(name)
    for status in data_library._ElementCell._BG:
        fg, bg = data_library.element_cell_colors(status, enabled=True)
        assert theme.contrast(fg, bg) >= 4.5


# ---- Task 6: icons --------------------------------------------------------------
def test_icon_tints_with_theme(qapp):
    def dominant(icon):
        img = icon.pixmap(32, 32).toImage()
        cols = [img.pixelColor(x, y) for x in range(img.width()) for y in range(img.height())]
        return max((c for c in cols if c.alpha() > 200), key=lambda c: c.alpha()).name()

    assert dominant(theme.icon("play", "accent")) == theme.DARK.accent
    theme.set_current("light")
    assert dominant(theme.icon("play", "accent")) == theme.LIGHT.accent


def test_unknown_icon_raises(qapp):
    with pytest.raises(KeyError):
        theme.icon("no-such-icon")


def test_tree_groups_have_icons(qapp, tmp_path):
    from nbeast.gui.main_window import MainWindow

    win = MainWindow(run_root=tmp_path, project_dir=tmp_path / "p")
    win.set_template("Pin cell")
    assert not win.model_tree.topLevelItem(0).icon(0).isNull()
    win.close()


# ---- Task 7: live switch + export safety --------------------------------------
def test_view_menu_switches_theme_live(qapp, tmp_path, settings):
    from PySide6.QtGui import QPalette

    from nbeast.gui.main_window import MainWindow

    win = MainWindow(run_root=tmp_path, project_dir=tmp_path / "p")
    win.set_template("Pin cell")
    assert win.theme_actions["dark"].isChecked()
    win.theme_actions["light"].trigger()
    assert theme.current().name == "light" and theme.saved_name() == "light"
    assert qapp.palette().color(QPalette.Window).name() == theme.LIGHT.bg
    assert win.geometry_view.grab().toImage().pixelColor(2, 2).name() == theme.LIGHT.canvas
    assert win.monitor._k_plot.backgroundBrush().color().name() == theme.LIGHT.canvas
    assert not win.theme_actions["dark"].isChecked()
    win.close()


def test_export_modules_do_not_use_theme():
    from pathlib import Path

    import nbeast.gui

    gui = Path(nbeast.gui.__file__).parent
    for name in ("report.py", "render.py"):
        assert "theme" not in (gui / name).read_text()


# ---- final review fixes ---------------------------------------------------------
def _receivers():
    from PySide6.QtCore import SIGNAL

    return theme.notifier().receivers(SIGNAL("changed(QString)"))


def _flush_deletes(qapp):
    from PySide6.QtCore import QCoreApplication, QEvent

    QCoreApplication.sendPostedEvents(None, QEvent.DeferredDelete)
    qapp.processEvents()


def test_disabled_widgets_use_the_disabled_colour(qapp):
    from PySide6.QtWidgets import QCheckBox, QLabel

    theme.apply(qapp, "dark")
    for cls in (QLabel, QCheckBox):
        widget = cls("x")
        widget.setEnabled(False)
        widget.ensurePolished()
        assert widget.palette().color(widget.foregroundRole()).name() == theme.DARK.disabled
    qapp.setStyleSheet("")


def test_deleted_geometry_views_stop_listening(qapp):
    from nbeast.gui.geometry_view import GeometryView

    view = GeometryView()
    before = _receivers()
    for _ in range(4):
        view.render_pixmap(120, 80)          # each makes + deletes a detached clone
    _flush_deletes(qapp)
    theme.set_current("light")               # prunes anything dead
    assert _receivers() <= before


def test_reopening_the_data_library_does_not_accumulate_listeners(qapp, tmp_path):
    from nbeast.gui.main_window import MainWindow

    win = MainWindow(run_root=tmp_path, project_dir=tmp_path / "p")
    win._open_data_library()
    _flush_deletes(qapp)
    theme.set_current("light")
    theme.set_current("dark")
    baseline = _receivers()
    for _ in range(3):
        win._open_data_library()
    _flush_deletes(qapp)
    theme.set_current("light")
    assert _receivers() <= baseline
    win.close()


def test_error_messages_recolour_on_switch(qapp, tmp_path):
    from nbeast.gui.messages import MessagesStrip

    strip = MessagesStrip()
    strip.log("boom", "error")
    item = strip.list.item(strip.list.count() - 1)
    assert item.foreground().color().name() == theme.DARK.danger
    theme.set_current("light")
    assert item.foreground().color().name() == theme.LIGHT.danger


def test_saved_name_survives_a_non_string_value(settings):
    theme._settings().setValue("appearance/theme", ["dark", "light"])
    assert theme.saved_name() == "dark"


# ---- Phase 2: guided roles ------------------------------------------------------
def test_stylesheet_has_guided_roles():
    sheet = theme.build_stylesheet(theme.DARK)
    for needle in ('role="step"', 'state="attention"', 'current="true"',
                   'QPushButton[role="card"]', 'role="segment"'):
        assert needle in sheet
