"""Nuclear-data uncertainty on decay curves from SANDY fission-yield covariances."""

import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from nbeast.core import data_uncertainty as DU  # noqa: E402

sandy_needed = pytest.mark.skipif(not DU.is_available(), reason="sandy/radioactivedecay absent")


def test_zap_to_name():
    assert DU._zap_to_name(551370) == "Cs-137"       # Z=55 A=137
    assert DU._zap_to_name(531310) == "I-131"


def test_fissile_zam_table():
    assert DU.FISSILE_ZAM["U235"] == 922350 and DU.FISSILE_ZAM["Pu239"] == 942390


@sandy_needed
def test_fission_yields_have_values_and_uncertainties():
    ys = DU.fission_yields("U235")
    assert len(ys) > 100                              # hundreds of FPs
    fy, dfy = ys["Cs-137"]
    assert 0.03 < fy < 0.08 and dfy > 0               # ~6% cumulative yield, nonzero σ
    assert "I-131" in ys


@sandy_needed
def test_fission_yields_work_offline(monkeypatch):
    """Yields come from SANDY's bundled archive — no network (the IAEA host 403s)."""
    import socket

    def _blocked(*a, **k):
        raise OSError("network blocked by test")

    monkeypatch.setattr(socket.socket, "connect", _blocked)
    DU.fission_yields.cache_clear()
    DU._nfpy_table.cache_clear()
    ys = DU.fission_yields("U235")
    assert len(ys) > 100 and "Cs-137" in ys


@sandy_needed
def test_fission_yields_default_to_thermal_energy():
    """ENDF tabulates yields per incident-neutron energy; the default must be the
    thermal table, not whichever energy happens to be last in the file (14 MeV)."""
    fy, dfy = DU.fission_yields("U235")["Cs-137"]
    assert fy == pytest.approx(0.0619, abs=5e-4)       # ENDF/B-VIII.0 thermal cumulative
    assert dfy < 1e-3                                  # thermal σ, ~10× below the 14 MeV σ


@sandy_needed
def test_fission_yields_energy_selectable():
    fast, _ = DU.fission_yields("U235", energy_ev=14.0e6)["Cs-137"]
    assert fast == pytest.approx(0.0493, abs=5e-4)
    near, _ = DU.fission_yields("U235", energy_ev=1.0e6)["Cs-137"]   # nearest table: 0.5 MeV
    assert near == pytest.approx(0.0622, abs=5e-4)


@sandy_needed
def test_fission_yields_u238_falls_back_to_fast():
    """U-238 has no thermal evaluation; the default is its lowest table (0.5 MeV)."""
    fy, _ = DU.fission_yields("U238")["Cs-137"]
    assert fy == pytest.approx(0.0605, abs=5e-4)


@sandy_needed
def test_uncertainty_bands_small():
    from nbeast.core import decay

    cooling = decay.cooling_grid(3.15e7, n=8)
    b = DU.uncertainty_bands(1e21, cooling, n_samples=4, seed=1)
    assert b["n_samples"] == 4 and b["n_species"] > 50
    assert len(b["activity_mean"]) == len(cooling) == len(b["activity_std"])
    assert all(m > 0 for m in b["activity_mean"][1:])
    assert b["activity_rel_unc"] > 0                  # real data uncertainty
    # reproducible with the same seed
    b2 = DU.uncertainty_bands(1e21, cooling, n_samples=4, seed=1)
    assert b2["activity_mean"][1] == pytest.approx(b["activity_mean"][1])


# ---- dialog wiring ---------------------------------------------------------
@pytest.fixture(scope="module")
def qapp():
    pytest.importorskip("PySide6")
    pytest.importorskip("pyqtgraph")
    from PySide6.QtWidgets import QApplication

    app = QApplication.instance() or QApplication([])
    yield app


@pytest.mark.skipif(not DU.is_available(), reason="needs radioactivedecay+sandy")
def test_decay_dialog_has_nd_checkbox_and_draws_bands(qapp, tmp_path):
    from nbeast.gui.decay_dialog import DecayDialog
    from nbeast.gui.main_window import MainWindow

    win = MainWindow(run_root=tmp_path, project_dir=tmp_path / "p")
    win.set_template("Godiva")
    d = DecayDialog(win)
    assert d._nd_check.isEnabled()                    # sandy present → enabled
    # feed a synthetic band directly (avoid the ~seconds-long sampling in a unit test)
    d._on_bands({"activity_mean": list(d._last_res["activity_bq"]),
                 "activity_std": [0.1 * a for a in d._last_res["activity_bq"]],
                 "activity_rel_unc": 0.033, "n_samples": 24})
    assert "nuclear-data" in d.status.text().lower() and "%" in d.status.text()
    d.close()
    win.close()
