"""The Criticality-excursion result view.

An animated power-vs-time hero plot (▶ plays the transient while a core indicator glows
Cherenkov blue→white at peak), a plain-language verdict + gauge tiles + a yield scale bar
vs reference events, and live what-if sliders (k / mass / feedback recompute the burst in
real time) plus a scrub cursor. Regime-adaptive (subcritical / delayed ramp / prompt
burst). Pure Qt + pyqtgraph — no GL, so it renders headless.
"""

from __future__ import annotations

import numpy as np
import pyqtgraph as pg
from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtGui import QColor, QRadialGradient, QPainter, QLinearGradient
from PySide6.QtWidgets import (
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSlider,
    QVBoxLayout,
    QWidget,
)

from nbeast.core import kinetics as K
from . import brand, theme
from .uikit import make_selectable

# Reference criticality events, in total fissions, for the yield scale bar.
_REFERENCES = [
    (1.0e15, "small accident"),
    (1.0e17, "Godiva max burst"),
    (2.5e18, "Tokaimura 1999"),
    (1.45e23, "1 kiloton"),
]
_REGIME_ROLE = {"subcritical": "muted", "delayed": "warning", "prompt": "danger"}


class _CoreGlow(QWidget):
    """A small circular core indicator that glows by instantaneous power (0→1)."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedSize(84, 84)
        self._intensity = 0.0
        theme.notifier().changed.connect(lambda _name: self.update())

    def set_intensity(self, value: float) -> None:
        self._intensity = float(max(0.0, min(1.0, value)))
        self.update()

    def paintEvent(self, _event):  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = self.rect().adjusted(6, 6, -6, -6)
        cx, cy = r.center().x(), r.center().y()
        v = self._intensity
        # cold navy → cherenkov cyan → white-hot as intensity rises
        if v < 0.5:
            core = _lerp(QColor(brand.NAVY), QColor(brand.CYAN), v / 0.5)
        else:
            core = _lerp(QColor(brand.CYAN), QColor(255, 255, 255), (v - 0.5) / 0.5)
        grad = QRadialGradient(cx, cy, r.width() / 2)
        grad.setColorAt(0.0, core)
        edge = QColor(brand.NAVY_DEEP)
        grad.setColorAt(1.0, edge)
        p.setBrush(grad)
        p.setPen(QColor(brand.CYAN) if v > 0.05 else theme.color("line"))
        p.drawEllipse(r)
        p.end()


def _lerp(a: QColor, b: QColor, t: float) -> QColor:
    t = max(0.0, min(1.0, t))
    return QColor(int(a.red() + (b.red() - a.red()) * t),
                  int(a.green() + (b.green() - a.green()) * t),
                  int(a.blue() + (b.blue() - a.blue()) * t))


class _ScaleBar(QWidget):
    """A log yield-scale bar placing this excursion among reference events."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMinimumHeight(46)
        self._fissions = 0.0
        theme.notifier().changed.connect(lambda _name: self.update())

    def set_fissions(self, fissions: float) -> None:
        self._fissions = max(fissions, 0.0)
        self.update()

    def paintEvent(self, _event):  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        w, h = self.width(), self.height()
        y = 18
        lo, hi = 1e13, 1e24
        def x_of(fis):
            fis = min(max(fis, lo), hi)          # keep the marker on the bar for huge yields
            return int(8 + (w - 16) * (np.log10(fis) - np.log10(lo)) /
                       (np.log10(hi) - np.log10(lo)))
        grad = QLinearGradient(0, 0, w, 0)
        grad.setColorAt(0.0, QColor(brand.CYAN))
        grad.setColorAt(1.0, QColor(brand.SPARK))
        p.setPen(Qt.NoPen)
        p.setBrush(grad)
        p.drawRoundedRect(8, y, w - 16, 8, 4, 4)
        p.setPen(theme.color("muted"))
        for fis, label in _REFERENCES:
            xr = x_of(fis)
            p.drawLine(xr, y - 3, xr, y + 11)
            p.drawText(xr - 40, y + 26, 80, 12, Qt.AlignHCenter, label)
        if self._fissions > 0:
            xr = x_of(self._fissions)
            p.setPen(theme.color("danger"))
            p.setBrush(theme.color("danger"))
            p.drawEllipse(xr - 5, y - 2, 12, 12)
        p.end()


class _Gauge(QFrame):
    """A big-number tile."""

    def __init__(self, label: str):
        super().__init__()
        self.setFrameShape(QFrame.StyledPanel)
        theme.set_role(self, "card")
        lay = QVBoxLayout(self)
        lay.setContentsMargins(10, 6, 10, 6)
        lay.setSpacing(0)
        self._value = QLabel("—")
        vf = self._value.font(); vf.setPointSize(vf.pointSize() + 5); vf.setBold(True)
        self._value.setFont(theme.numeric_font(vf))
        self._label = QLabel(label)
        theme.set_role(self._label, "small")
        lay.addWidget(self._value)
        lay.addWidget(self._label)

    def set(self, value: str) -> None:
        self._value.setText(value)


class ExcursionView(QWidget):
    """Populate with :meth:`set_result`; then it animates + is interactive."""

    sliderChanged = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self._ex: K.Excursion | None = None
        self._base: dict = {}
        self._t_plot = None
        self._p_plot = None
        self._play_timer = QTimer(self)
        self._play_timer.timeout.connect(self._advance_play)
        self._play_i = 0
        self._recompute_timer = QTimer(self)
        self._recompute_timer.setSingleShot(True)
        self._recompute_timer.setInterval(20)
        self._recompute_timer.timeout.connect(self._recompute)

        root = QVBoxLayout(self)
        root.setContentsMargins(10, 10, 10, 10)
        root.setSpacing(8)

        # -- verdict + core glow --
        top = QHBoxLayout()
        self._core = _CoreGlow()
        top.addWidget(self._core)
        self._verdict = QLabel("Run a criticality-excursion study to see the power transient.")
        self._verdict.setWordWrap(True)
        make_selectable(self._verdict)
        vf = self._verdict.font(); vf.setPointSize(vf.pointSize() + 1)
        self._verdict.setFont(vf)
        top.addWidget(self._verdict, 1)
        root.addLayout(top)

        # -- gauges --
        self._gauge_row = QHBoxLayout()
        self._gauges = {k: _Gauge(lbl) for k, lbl in (
            ("a", ""), ("b", ""), ("c", ""), ("d", ""))}
        for g in self._gauges.values():
            self._gauge_row.addWidget(g)
        root.addLayout(self._gauge_row)

        # measured kinetics inputs (β_eff, Λ, feedback) — shows they're first-principles
        self._kinetics_line = QLabel("")
        theme.set_role(self._kinetics_line, "small")
        make_selectable(self._kinetics_line)
        root.addWidget(self._kinetics_line)

        # -- hero plot --
        pg.setConfigOptions(antialias=True)
        self._plot = pg.PlotWidget()
        theme.style_plot(self._plot)
        self._plot.setLabel("bottom", "time")
        self._plot.setLabel("left", "power (W)")
        self._plot.setLogMode(x=False, y=True)
        self._plot.getAxis("left").enableAutoSIPrefix(False)   # log axis shows 10ⁿ, not ×1e12
        self._plot.showGrid(x=True, y=True, alpha=0.25)
        self._curve = self._plot.plot([], [])
        theme.bind_pen(self._curve, "accent", width=2)
        self._marker = self._plot.plot([], [], symbol="o", symbolBrush=brand.SPARK,
                                       symbolSize=11, pen=None)
        self._cursor = pg.InfiniteLine(angle=90, movable=False)
        theme.bind_pen(self._cursor, "danger", style=Qt.DashLine)
        self._cursor.hide()
        self._plot.addItem(self._cursor)
        self._plot.scene().sigMouseMoved.connect(self._on_hover)
        root.addWidget(self._plot, 1)

        # -- scale bar --
        self._scale = _ScaleBar()
        root.addWidget(self._scale)

        # -- controls: play + what-if sliders --
        controls = QGridLayout()
        self._play_btn = QPushButton("▶ Play burst")
        self._play_btn.clicked.connect(self._toggle_play)
        controls.addWidget(self._play_btn, 0, 0, 1, 1)
        self._readout = QLabel("")
        self._readout.setFont(theme.numeric_font(self._readout.font()))
        theme.set_role(self._readout, "muted")
        controls.addWidget(self._readout, 0, 1, 1, 3)

        self._sliders: dict[str, QSlider] = {}
        for col, (key, label) in enumerate((("k", "k-eff"), ("mass", "mass ×"),
                                            ("feedback", "feedback ×"))):
            controls.addWidget(QLabel(label), 1, col)
            s = QSlider(Qt.Horizontal)
            s.setRange(0, 100)
            s.setValue(50)
            s.valueChanged.connect(lambda _v: self._recompute_timer.start())
            self._sliders[key] = s
            controls.addWidget(s, 2, col)
        root.addLayout(controls)

        self._warnings = QLabel("")
        self._warnings.setWordWrap(True)
        theme.set_role(self._warnings, "warning")
        make_selectable(self._warnings)
        root.addWidget(self._warnings)

    # ---- population -----------------------------------------------------------
    def set_result(self, excursion: K.Excursion, *, system_key: str, mass_kg: float) -> None:
        self._base = {
            "system": K.SYSTEMS[system_key], "system_key": system_key, "mass": mass_kg,
            "keff": (excursion.kinetics.rho and (1.0 / (1.0 - excursion.kinetics.rho))) or 1.0,
            "beta_eff": excursion.kinetics.beta_eff,
            "generation_time": excursion.kinetics.generation_time,
            "density_reactivity": self._infer_density_reactivity(excursion, system_key, mass_kg),
        }
        for s in self._sliders.values():
            s.blockSignals(True); s.setValue(50); s.blockSignals(False)
        self._ex = excursion
        self._render(excursion)

    @staticmethod
    def _infer_density_reactivity(ex: K.Excursion, system_key: str, mass_kg: float) -> float:
        """Recover the feedback coefficient the run used (so sliders scale from it)."""
        a = ex.summary.get("feedback_alpha_per_j")
        if a:
            sys = K.SYSTEMS[system_key]
            return a * (mass_kg * sys.heat_capacity) / (3.0 * sys.lin_expansion)
        return K.SYSTEMS[system_key].density_reactivity

    # ---- interactive recompute ------------------------------------------------
    def _recompute(self) -> None:
        if not self._base:
            return
        base = self._base
        kb = max(base["keff"], 1.0)
        k = _slider_anchored(self._sliders["k"].value(), kb * 0.97, kb, kb * 1.08)
        mass = _slider_anchored(self._sliders["mass"].value(),
                                base["mass"] * 0.5, base["mass"], base["mass"] * 3.0)
        fb = _slider_anchored(self._sliders["feedback"].value(),
                              base["density_reactivity"] * 0.3, base["density_reactivity"],
                              base["density_reactivity"] * 3.0)
        ex = K.analyze(k, base["system"], mass_kg=mass, beta_eff=base["beta_eff"],
                       generation_time=base["generation_time"], density_reactivity=fb)
        self._ex = ex
        self._render(ex, from_slider=True)
        self.sliderChanged.emit()

    # ---- rendering ------------------------------------------------------------
    def _render(self, ex: K.Excursion, *, from_slider: bool = False) -> None:
        self._play_timer.stop()
        self._play_i = 0
        self._play_btn.setText("▶ Play burst")
        self._verdict.setText(self._verdict_text(ex))
        theme.set_role(self._verdict, _REGIME_ROLE.get(ex.regime))
        self._set_gauges(ex)
        k = ex.kinetics
        st = "measured" if not from_slider else "what-if"
        sf = ex.summary.get("shape_factor", 1.0)
        st_note = (f"   ·   space-time feedback ×{sf:.2f} (Tier B+)"
                   if sf and abs(sf - 1.0) > 0.02 else "")
        self._kinetics_line.setText(
            f"kinetics ({st}):  β_eff = {k.beta_eff * 1e5:.0f} pcm   ·   "
            f"Λ = {_eng(k.generation_time)}s   ·   feedback dρ/d(density) ≈ "
            f"{self._base.get('density_reactivity', 0):+.2f}{st_note}")
        self._warnings.setText("\n".join(f"⚠ {w}" for w in ex.warnings))
        self._scale.set_fissions(ex.summary.get("total_fissions", 0.0))

        if ex.history is not None and len(ex.history.t):
            t, p = np.asarray(ex.history.t), np.asarray(ex.history.power)
            unit, scale = _time_unit(t[-1])
            self._plot.setLabel("bottom", f"time ({unit})")
            self._t_plot, self._p_plot = t * scale, np.clip(p, 1e-3, None)
            self._curve.setData(self._t_plot, self._p_plot)
            self._focus_ranges()            # explicit x/y range — robust across regimes
            self._marker.setData([], [])
            self._core.set_intensity(0.0)
        else:
            self._t_plot = self._p_plot = None
            self._curve.setData([], [])
            self._marker.setData([], [])
            self._core.set_intensity(0.0)
        self._readout.setText("")

    def _focus_ranges(self) -> None:
        """Fit the plot to the data every render — pyqtgraph's autorange doesn't reliably
        re-fit here, and a sharp prompt burst is a spike lost in a wide flat window, so we
        zoom x onto where the power actually lives (peak ≥ 1e-6) and set the log-y span."""
        t, p = self._t_plot, self._p_plot
        peak = float(p.max())
        sig = np.where(p >= peak * 1.0e-6)[0]
        if len(sig) >= 2:
            t0, t1 = float(t[sig[0]]), float(t[sig[-1]])
        else:
            t0, t1 = float(t[0]), float(t[-1])
        pad = 0.06 * (t1 - t0) if t1 > t0 else max(abs(t1), 1.0)
        self._plot.setXRange(t0 - pad, t1 + pad, padding=0)
        pmin = float(p[p > 0].min()) if (p > 0).any() else 1e-3
        ymin = np.log10(max(pmin, peak * 1e-9, 1e-3))
        ymax = np.log10(max(peak, 1e-2))
        if ymax <= ymin:
            ymax = ymin + 1.0
        self._plot.setYRange(ymin, ymax, padding=0.05)

    def _verdict_text(self, ex: K.Excursion) -> str:
        d = ex.kinetics.rho_dollars
        s = ex.summary
        if ex.regime == "subcritical":
            return f"Subcritical — ρ = {d:+.2f}$. No excursion; the chain dies out."
        if ex.regime == "delayed":
            per = s.get("stable_period_s")
            return (f"Delayed-supercritical (ρ = {d:+.2f}$, below prompt-critical): power "
                    f"rises with a {per:.1f}s period — a controllable ramp, no burst.")
        return (f"{d:+.1f}$ — prompt-supercritical: a {_eng(s['fwhm_s'])}s burst releasing "
                f"{s['total_fissions']:.1e} fissions (~{s['tnt_equivalent_kg']:.2g} kg TNT-eq), "
                f"peaking at {_eng(s['peak_power_w'])}W and heating the fuel to "
                f"{s['peak_temperature_k']:.0f} K.")

    def _set_gauges(self, ex: K.Excursion) -> None:
        s = ex.summary
        if ex.regime == "prompt":
            data = [("Peak power", f"{_eng(s['peak_power_w'])}W"),
                    ("Yield", f"{s['tnt_equivalent_kg']:.2g} kg TNT"),
                    ("Fuel ΔT", f"+{s['temperature_rise_k']:.0f} K"),
                    ("Prompt period", f"{_eng(s['prompt_period_s'])}s")]
        elif ex.regime == "delayed":
            data = [("Reactivity", f"{ex.kinetics.rho_dollars:+.2f}$"),
                    ("Stable period", f"{s.get('stable_period_s', 0):.1f} s"),
                    ("Doubling time", f"{s.get('doubling_time_s', 0):.1f} s"),
                    ("Regime", "delayed")]
        else:
            data = [("Reactivity", f"{ex.kinetics.rho_dollars:+.2f}$"),
                    ("Regime", "subcritical"), ("", ""), ("", "")]
        for (g, (label, value)) in zip(self._gauges.values(), data):
            g._label.setText(label)
            g.set(value if label else "")

    # ---- play animation -------------------------------------------------------
    def _toggle_play(self) -> None:
        if self._t_plot is None:
            return
        if self._play_timer.isActive():
            self._play_timer.stop()
            self._play_btn.setText("▶ Play burst")
        else:
            if self._play_i >= len(self._t_plot) - 1:
                self._play_i = 0
            self._play_btn.setText("⏸ Pause")
            self._play_timer.start(40)

    def _advance_play(self) -> None:
        if self._t_plot is None:
            self._play_timer.stop()
            return
        n = len(self._t_plot)
        self._play_i = min(self._play_i + max(1, n // 60), n - 1)
        i = self._play_i
        self._marker.setData([self._t_plot[i]], [self._p_plot[i]])
        self._update_glow_and_readout(i)
        if i >= n - 1:
            self._play_timer.stop()
            self._play_btn.setText("▶ Replay")

    def _update_glow_and_readout(self, i: int) -> None:
        peak = self._p_plot.max()
        v = np.log10(self._p_plot[i] + 1) / max(np.log10(peak + 1), 1e-9)
        self._core.set_intensity(v)
        ex = self._ex
        temp = reac = None
        if ex is not None and ex.history is not None and i < len(ex.history.temperature):
            temp = ex.history.temperature[i]
            reac = ex.history.reactivity[i]
        parts = [f"t = {self._t_plot[i]:.3g}", f"power = {_eng(self._p_plot[i])}W"]
        if temp is not None:
            parts.append(f"T = {temp:.0f} K")
        if reac is not None:
            parts.append(f"ρ = {reac / max(ex.kinetics.beta_eff, 1e-9):+.2f}$")
        self._readout.setText("   ".join(parts))

    # ---- scrub ----------------------------------------------------------------
    def _on_hover(self, pos) -> None:
        if self._t_plot is None or self._play_timer.isActive():
            return
        vb = self._plot.getViewBox()
        if not self._plot.sceneBoundingRect().contains(pos):
            self._cursor.hide()
            return
        x = vb.mapSceneToView(pos).x()
        i = int(np.clip(np.searchsorted(self._t_plot, x), 0, len(self._t_plot) - 1))
        self._cursor.setPos(self._t_plot[i])
        self._cursor.show()
        self._marker.setData([self._t_plot[i]], [self._p_plot[i]])
        self._update_glow_and_readout(i)


def _slider_geom(v: int, lo: float, hi: float) -> float:
    """0..100 → geometric interpolation lo..hi (50 = geometric midpoint)."""
    frac = v / 100.0
    return float(lo * (hi / lo) ** frac)


def _slider_anchored(v: int, lo: float, base: float, hi: float) -> float:
    """0..100 → geometric interp with 50 anchored exactly at ``base`` (lo at 0, hi at 100),
    so the neutral position reproduces the measured run and returning to it restores it."""
    if lo <= 0 or base <= 0 or hi <= 0:          # geometric interp needs positive endpoints
        return float(base)
    if v <= 50:
        return float(lo * (base / lo) ** (v / 50.0))
    return float(base * (hi / base) ** ((v - 50) / 50.0))


def _time_unit(span: float):
    """Largest (coarsest) unit that keeps the displayed span ≥ 1, so a ns burst reads in
    ns and a multi-second ramp reads in s (not 1e11 ns)."""
    for unit, scale in (("s", 1.0), ("ms", 1e3), ("µs", 1e6), ("ns", 1e9)):
        if span * scale >= 1.0:
            return unit, scale
    return "ns", 1e9


def _eng(x: float) -> str:
    if x == 0 or not np.isfinite(x):
        return f"{x:g} "
    for scale, p in ((1e12, "T"), (1e9, "G"), (1e6, "M"), (1e3, "k"), (1.0, ""),
                     (1e-3, "m"), (1e-6, "µ"), (1e-9, "n"), (1e-12, "p")):
        if abs(x) >= scale:
            return f"{x / scale:.3g} {p}"
    return f"{x:.3g} "
