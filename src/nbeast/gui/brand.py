"""NBEAST brand: the flux-gradient N mark in the Cherenkov palette.

The mark is a bold letter **N** filled with a cyan→spark gradient (the app's flux
colormaps meet the glow of a reactor pool) on a deep-navy rounded tile, with a small
fission-spark star at the N's terminal. Drawn with QPainter at any size — the window
icon, welcome mark, About box, README banner, and the .icns master all render from
this one function, so the brand can't drift.

NBEAST is not an acronym.
"""

from __future__ import annotations

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import (
    QColor,
    QFont,
    QIcon,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
    QRadialGradient,
)

# The Cherenkov palette.
NAVY = "#0b1e3d"          # deep pool navy (tile base)
NAVY_DEEP = "#071227"     # tile lower edge
CYAN = "#35d0ff"          # cherenkov glow (gradient start)
CYAN_MID = "#4fc7f7"
SPARK = "#ff9f43"         # fission spark (gradient end + star)
TAGLINE = "Unleash the neutrons."
SUBTITLE = "neutron-flux Monte Carlo on OpenMC"


def _n_path() -> QPainterPath:
    """The N letterform in a 100×100 unit space: two bars + a diagonal band."""
    path = QPainterPath()
    path.addRect(QRectF(16, 18, 18, 64))          # left bar
    path.addRect(QRectF(66, 18, 18, 64))          # right bar
    diag = QPainterPath()
    diag.moveTo(34, 18)
    diag.lineTo(66, 68)
    diag.lineTo(66, 82)
    diag.lineTo(34, 32)
    diag.closeSubpath()
    return path.united(diag)


def _star_path(cx: float, cy: float, outer: float, inner: float) -> QPainterPath:
    """A 4-point fission-spark star."""
    path = QPainterPath()
    points = []
    for i in range(8):
        radius = outer if i % 2 == 0 else inner
        angle = i * 45.0
        from math import cos, radians, sin

        points.append(QPointF(cx + radius * cos(radians(angle - 90)),
                              cy + radius * sin(radians(angle - 90))))
    path.moveTo(points[0])
    for p in points[1:]:
        path.lineTo(p)
    path.closeSubpath()
    return path


def paint_logo(painter: QPainter, size: float, tile: bool = True) -> None:
    """Draw the mark into ``size×size`` at the painter's origin."""
    painter.save()
    painter.setRenderHint(QPainter.Antialiasing)
    painter.scale(size / 100.0, size / 100.0)
    painter.setPen(Qt.NoPen)

    if tile:
        tile_grad = QLinearGradient(0, 0, 0, 100)
        tile_grad.setColorAt(0.0, QColor(NAVY))
        tile_grad.setColorAt(1.0, QColor(NAVY_DEEP))
        tile_path = QPainterPath()
        tile_path.addRoundedRect(QRectF(0, 0, 100, 100), 22, 22)
        painter.fillPath(tile_path, tile_grad)
        # faint pool glow rising from the lower-left
        glow = QRadialGradient(30, 88, 85)
        cyan_glow = QColor(CYAN)
        cyan_glow.setAlpha(46)
        glow.setColorAt(0.0, cyan_glow)
        glow.setColorAt(1.0, QColor(0, 0, 0, 0))
        painter.fillPath(tile_path, glow)

    n_path = _n_path()
    # soft halo behind the letter
    halo = QColor(CYAN)
    halo.setAlpha(70)
    painter.setPen(QPen(halo, 7, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
    painter.drawPath(n_path)
    painter.setPen(Qt.NoPen)

    flux = QLinearGradient(16, 82, 84, 18)        # bottom-left cyan → top-right spark
    flux.setColorAt(0.0, QColor(CYAN))
    flux.setColorAt(0.45, QColor(CYAN_MID))
    flux.setColorAt(1.0, QColor(SPARK))
    painter.fillPath(n_path, flux)

    # the fission spark at the N's terminal
    spark = _star_path(84, 18, 9, 3)
    spark_grad = QRadialGradient(84, 18, 9)
    spark_grad.setColorAt(0.0, QColor("#ffe3bd"))
    spark_grad.setColorAt(1.0, QColor(SPARK))
    painter.fillPath(spark, spark_grad)
    painter.restore()


def logo_pixmap(size: int, tile: bool = True) -> QPixmap:
    pixmap = QPixmap(size, size)
    pixmap.fill(Qt.transparent)
    painter = QPainter(pixmap)
    paint_logo(painter, size, tile=tile)
    painter.end()
    return pixmap


def app_icon() -> QIcon:
    icon = QIcon()
    for size in (16, 32, 64, 128, 256, 512, 1024):
        icon.addPixmap(logo_pixmap(size))
    return icon


def version() -> str:
    try:
        from importlib.metadata import version as _v

        return _v("nbeast")
    except Exception:  # noqa: BLE001
        return "0.0.1"


def banner_pixmap(width: int = 1200, height: int = 300) -> QPixmap:
    """The README/welcome banner: mark + wordmark + subtitle on navy."""
    from PySide6.QtGui import QFontMetricsF

    pixmap = QPixmap(width, height)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.Antialiasing)
    painter.setRenderHint(QPainter.TextAntialiasing)
    grad = QLinearGradient(0, 0, width, 0)
    grad.setColorAt(0.0, QColor(NAVY_DEEP))
    grad.setColorAt(1.0, QColor(NAVY))
    painter.fillRect(pixmap.rect(), grad)

    mark = int(height * 0.62)
    margin = int(height * 0.19)
    painter.drawPixmap(margin, (height - mark) // 2, logo_pixmap(mark))

    x = margin + mark + int(height * 0.13)
    name_font = QFont()
    name_font.setBold(True)
    name_font.setPointSizeF(height * 0.28)
    name_font.setLetterSpacing(QFont.PercentageSpacing, 104)
    sub_font = QFont()
    sub_font.setPointSizeF(height * 0.088)

    # Center the (wordmark + subtitle) block by its *visible* cap heights — not the font
    # bounding box, whose ascent/descent padding is what pushed the block off centre.
    fm_name, fm_sub = QFontMetricsF(name_font), QFontMetricsF(sub_font)
    gap = height * 0.07
    block = fm_name.capHeight() + gap + fm_sub.capHeight()
    top = (height - block) / 2

    painter.setFont(name_font)
    painter.setPen(QColor("#eef6ff"))
    name_baseline = top + fm_name.capHeight()
    painter.drawText(QPointF(x, name_baseline), "NBEAST")

    painter.setFont(sub_font)
    painter.setPen(QColor(CYAN))
    sub_baseline = name_baseline + gap + fm_sub.capHeight()
    painter.drawText(QPointF(x + height * 0.015, sub_baseline), SUBTITLE)
    painter.end()
    return pixmap


def export_assets(out_dir) -> list:
    """Write the icon master (1024px) + README banner; returns the paths."""
    from pathlib import Path

    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    icon_path = out / "nbeast_icon.png"
    banner_path = out / "nbeast_banner.png"
    logo_pixmap(1024).save(str(icon_path))
    banner_pixmap().save(str(banner_path))
    return [icon_path, banner_path]
