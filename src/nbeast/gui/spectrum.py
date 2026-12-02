"""Flux energy-spectrum plot (pyqtgraph), flux-per-lethargy vs energy (log-E)."""

from __future__ import annotations

import numpy as np
import pyqtgraph as pg
from . import theme
from PySide6.QtWidgets import QLabel, QVBoxLayout, QWidget

_CAPTION = (
    "Neutron flux vs energy, plotted per unit lethargy (so equal areas mean equal "
    "neutron populations). A thermal reactor shows three features: a thermal peak "
    "(~0.025 eV, left), a flat 1/E slowing-down region in the middle, and a fast "
    "fission peak (~1 MeV, right). The shaded band is the ±1σ Monte Carlo "
    "uncertainty — wide bands mean that energy region needs more particles."
)


class SpectrumView(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)

        self._plot = pg.PlotWidget()
        theme.style_plot(self._plot)
        self._plot.setLogMode(x=True, y=False)  # log energy axis
        self._plot.setTitle("Flux energy spectrum")
        self._plot.setLabel("bottom", "energy (eV)")
        self._plot.setLabel("left", "flux per unit lethargy (a.u.)")
        self._plot.showGrid(x=True, y=True, alpha=0.3)
        # ±1σ uncertainty band (drawn under the mean curve).
        self._lo = self._plot.plot([], [], pen=None)
        self._hi = self._plot.plot([], [], pen=None)
        self._band = pg.FillBetweenItem(self._lo, self._hi)
        theme.bind_brush(self._band, 0, alpha=60)
        self._plot.addItem(self._band)
        self._curve = self._plot.plot([], [])
        theme.bind_pen(self._curve, 0, width=2)
        layout.addWidget(self._plot)

        caption = QLabel(_CAPTION)
        caption.setWordWrap(True)
        theme.set_role(caption, "caption")
        layout.addWidget(caption)

        self._has_data = False

    @property
    def has_data(self) -> bool:
        return self._has_data

    def clear(self) -> None:
        self._curve.setData([], [])
        self._lo.setData([], [])
        self._hi.setData([], [])
        self._has_data = False

    def set_spectrum(self, energy_edges, flux, flux_std=None) -> None:
        edges = np.asarray(energy_edges, dtype=float)
        values = np.asarray(flux, dtype=float)
        midpoints = np.sqrt(edges[:-1] * edges[1:])
        lethargy = np.log(edges[1:] / edges[:-1])
        per_lethargy = np.divide(
            values, lethargy, out=np.zeros_like(values), where=lethargy > 0
        )
        self._curve.setData(midpoints, per_lethargy)
        if flux_std is not None:
            std = np.asarray(flux_std, dtype=float)
            std_leth = np.divide(
                std, lethargy, out=np.zeros_like(std), where=lethargy > 0
            )
            self._lo.setData(midpoints, per_lethargy - std_leth)
            self._hi.setData(midpoints, per_lethargy + std_leth)
        else:
            self._lo.setData([], [])
            self._hi.setData([], [])
        self._has_data = bool(values.size)
