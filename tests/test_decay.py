"""Activation & decay heat: core (radioactivedecay + Way-Wigner) + the dialog."""

import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from nbeast.core import decay  # noqa: E402


def test_way_wigner_shape():
    # ~6.5% at shutdown, monotonically falling, always positive
    heat = decay.way_wigner_decay_heat(1e9, irradiation_s=3.15e7, cooling_s=[1, 100, 1e5, 1e7])
    assert 0.05 < heat[0] / 1e9 < 0.08
    assert heat[0] > heat[1] > heat[2] > heat[3] > 0


def test_fission_product_inventory_scales():
    inv = decay.fission_product_inventory(1e20)
    assert inv["Cs-137"] == pytest.approx(0.0617 * 1e20)
    assert all(v > 0 for v in inv.values())


@pytest.mark.skipif(not decay.is_available(), reason="radioactivedecay not installed")
def test_decay_series_activity_and_dominant_nuclide():
    inv = decay.fission_product_inventory(1e22)
    res = decay.decay_series(inv, decay.cooling_grid(3.15e8))
    assert len(res["activity_bq"]) == len(res["top_nuclides"])
    assert res["activity_bq"][1] > res["activity_bq"][-1]        # activity decays
    # long-cooling inventory is dominated by a long-lived nuclide (Cs-137 / Sr-90)
    late_top = {n for n, _ in res["top_nuclides"][-1]}
    assert late_top & {"Cs-137", "Sr-90", "Ba-137m"}


@pytest.mark.skipif(not decay.is_available(), reason="radioactivedecay not installed")
def test_analyze_fission_end_to_end():
    res = decay.analyze(mode="fission", n_fissions=1e22, operating_power_w=1e8,
                        irradiation_s=3.15e7)
    assert res["decay_heat_w"][1] > 0 and res["n_species"] > 5
    assert len(res["cooling_s"]) == len(res["decay_heat_w"]) == len(res["gamma_mev_per_s"])


@pytest.mark.skipif(not decay.is_available(), reason="radioactivedecay not installed")
def test_activation_inventory_produces_activation_products():
    inv = decay.activation_inventory({"Co-59": 1e24, "Fe-58": 1e23}, flux=1e14, irradiation_s=3.15e7)
    assert "Co-60" in inv and inv["Co-60"] > 0


# ---- dialog ----------------------------------------------------------------
@pytest.fixture(scope="module")
def qapp():
    pytest.importorskip("PySide6")
    pytest.importorskip("pyqtgraph")
    from PySide6.QtWidgets import QApplication

    app = QApplication.instance() or QApplication([])
    yield app


def test_activation_study_registered():
    from nbeast.core import studies

    assert "activation" in studies.STUDY_KINDS
    assert "activation" in studies.available_kinds(eigenvalue=True, moderated=False)


@pytest.mark.skipif(not decay.is_available(), reason="radioactivedecay not installed")
def test_decay_dialog_computes_and_emits(qapp, tmp_path):
    from nbeast.gui.main_window import MainWindow

    win = MainWindow(run_root=tmp_path, project_dir=tmp_path / "p")
    win.set_template("Godiva")
    results = []
    from nbeast.gui.decay_dialog import DecayDialog

    d = DecayDialog(win)
    d.studyResult.connect(lambda r: results.append(r))
    d.power.setValue(200.0)               # triggers recompute + emit
    assert results and results[-1].points and results[-1].scalars["shutdown_decay_heat_w"] > 0
    # activation mode also computes without crashing
    d.mode.setCurrentText("Material activation")
    d.close()
    win.close()
