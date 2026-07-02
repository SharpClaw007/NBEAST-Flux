"""Brand: the flux-gradient N renders at all sizes, carries the Cherenkov palette,
and is wired into the window icon, welcome screen, and About box."""

import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
pytest.importorskip("PySide6")


@pytest.fixture(scope="module")
def qapp():
    from PySide6.QtWidgets import QApplication

    app = QApplication.instance() or QApplication([])
    yield app


def test_logo_renders_at_all_sizes(qapp):
    from nbeast.gui import brand

    for size in (16, 32, 64, 128, 512, 1024):
        pix = brand.logo_pixmap(size)
        assert not pix.isNull() and pix.width() == size


def test_logo_carries_the_cherenkov_palette(qapp):
    """Sample the rendered mark: navy tile corner region, cyan in the lower-left of
    the N, warm spark at the top-right terminal."""
    from nbeast.gui import brand

    img = brand.logo_pixmap(200).toImage()

    def rgb(x, y):
        c = img.pixelColor(x, y)
        return c.red(), c.green(), c.blue()

    r, g, b = rgb(100, 12)            # tile top edge → navy (dark, blue-dominant)
    assert b > r and b > 40 and r < 60
    r, g, b = rgb(50, 160)            # lower-left N bar → cyan (blue+green high)
    assert b > 180 and g > 140 and r < 140
    r, g, b = rgb(168, 36)            # spark region → warm (red dominant)
    assert r > 180 and r > b


def test_app_icon_and_version(qapp):
    from nbeast.gui import brand

    icon = brand.app_icon()
    assert not icon.isNull()
    assert brand.version()            # non-empty string
    assert "acronym" in __import__("nbeast.gui.brand", fromlist=["x"]).__doc__


def test_banner_and_exports(qapp, tmp_path):
    from nbeast.gui import brand

    banner = brand.banner_pixmap(600, 150)
    assert banner.width() == 600 and not banner.isNull()
    paths = brand.export_assets(tmp_path)
    assert all(p.exists() and p.stat().st_size > 1000 for p in paths)


def test_window_and_welcome_carry_the_mark(qapp, tmp_path):
    from nbeast.gui.main_window import MainWindow
    from nbeast.gui.welcome import WelcomeDialog

    win = MainWindow(run_root=tmp_path, project_dir=tmp_path / "p")
    assert not win.windowIcon().isNull()
    assert hasattr(win, "_show_about")
    dialog = WelcomeDialog([], show_startup=False)
    from PySide6.QtWidgets import QLabel

    assert any(lbl.pixmap() and not lbl.pixmap().isNull()
               for lbl in dialog.findChildren(QLabel))
    dialog.close()
    win.close()
