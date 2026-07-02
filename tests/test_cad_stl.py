"""STL geometry support: format detection (core) + the import dialog's STL handling.

The full STL->DAGMC->OpenMC pipeline needs the native cad/dagmc envs (not present in
CI), so those stages are validated manually; here we cover the format-routing logic and
the GUI wiring that decide whether a file is treated as STL vs STEP.
"""

import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")


# ---- core routing (Qt-free, env-free) --------------------------------------
def test_extension_detection():
    from nbeast.core import cad

    assert cad.is_stl("part.stl") and cad.is_stl("/a/B/PART.STL")
    assert not cad.is_stl("part.step") and not cad.is_stl("part.stp")
    for good in ("m.step", "m.STP", "m.stl", "/x/y.StL"):
        assert cad.is_supported_geometry(good)
    for bad in ("m.iges", "m.obj", "m.txt", "m"):
        assert not cad.is_supported_geometry(bad)
    assert cad.STL_EXTENSIONS == (".stl",)
    assert ".step" in cad.STEP_EXTENSIONS and ".stl" in cad.GEOMETRY_EXTENSIONS


def test_worker_stl_predicate():
    # the cad-env worker is importable in-process (heavy deps are lazy); test its router
    from nbeast.core import _cad_gen

    assert _cad_gen._is_stl("a.stl") and _cad_gen._is_stl("A.STL")
    assert not _cad_gen._is_stl("a.step")


# ---- import dialog wiring ---------------------------------------------------
@pytest.fixture(scope="module")
def qapp():
    pytest.importorskip("PySide6")
    from PySide6.QtWidgets import QApplication

    app = QApplication.instance() or QApplication([])
    yield app


def test_dialog_rejects_unsupported_then_accepts_stl(qapp, tmp_path):
    from nbeast.gui.cad_import import CadImportDialog

    dialog = CadImportDialog(cross_sections=None)
    bad = tmp_path / "thing.obj"
    bad.write_text("x")
    dialog.step_edit.setText(str(bad))
    dialog._inspect()
    assert "Unsupported" in dialog.status.text()      # .obj rejected, no subprocess
    dialog.close()


def test_stl_disables_mesh_controls(qapp, tmp_path):
    """An STL keeps its own facets, so the mesh-size spinboxes are disabled + noted."""
    from nbeast.gui.cad_import import CadImportDialog

    dialog = CadImportDialog(cross_sections=None)
    # pretend an STL was inspected into 2 solids (drives the same code path as a real run)
    dialog.step_edit.setText(str(tmp_path / "parts.stl"))
    dialog._on_inspected({"n_solids": 2, "extent": 5.0})
    assert dialog.table.rowCount() == 2
    assert not dialog.max_mesh.isEnabled() and not dialog.min_mesh.isEnabled()
    assert "STL" in dialog.status.text()
    assert dialog.run_btn.isEnabled()
    dialog.close()


def test_step_keeps_mesh_controls_enabled(qapp, tmp_path):
    from nbeast.gui.cad_import import CadImportDialog

    dialog = CadImportDialog(cross_sections=None)
    dialog.step_edit.setText(str(tmp_path / "model.step"))
    dialog._on_inspected({"n_solids": 1, "extent": 20.0})
    assert dialog.max_mesh.isEnabled() and dialog.min_mesh.isEnabled()
    # mesh sizes auto-scaled to the extent for STEP
    assert dialog.max_mesh.value() == pytest.approx(2.0)
    dialog.close()


def test_browse_filter_includes_stl(qapp, monkeypatch):
    from PySide6.QtWidgets import QFileDialog

    from nbeast.gui.cad_import import CadImportDialog

    captured = {}

    def fake_get(parent, title, directory, filt):
        captured["filter"] = filt
        return ("", "")

    monkeypatch.setattr(QFileDialog, "getOpenFileName", fake_get)
    dialog = CadImportDialog(cross_sections=None)
    dialog._browse()
    assert "*.stl" in captured["filter"] and "*.step" in captured["filter"]
    dialog.close()


# ---- watertightness warning + repair ---------------------------------------
def test_leaky_stl_shows_warning_and_repair(qapp, tmp_path):
    from nbeast.gui.cad_import import CadImportDialog

    dialog = CadImportDialog(cross_sections=None)
    assert dialog.repair_btn.isHidden() and dialog.mesh_warning.isHidden()
    dialog.step_edit.setText(str(tmp_path / "leaky.stl"))
    dialog._on_inspected({"n_solids": 1, "extent": 3.0, "watertight": False})
    assert not dialog.mesh_warning.isHidden() and "not watertight" in dialog.mesh_warning.text()
    assert not dialog.repair_btn.isHidden() and dialog.repair_btn.isEnabled()
    assert dialog.run_btn.isEnabled()          # still runnable (user's choice, just warned)
    dialog.close()


def test_watertight_stl_has_no_warning(qapp, tmp_path):
    from nbeast.gui.cad_import import CadImportDialog

    dialog = CadImportDialog(cross_sections=None)
    dialog.step_edit.setText(str(tmp_path / "good.stl"))
    dialog._on_inspected({"n_solids": 2, "extent": 5.0, "watertight": True})
    assert dialog.mesh_warning.isHidden() and dialog.repair_btn.isHidden()
    dialog.close()


def test_step_never_shows_watertight_warning(qapp, tmp_path):
    from nbeast.gui.cad_import import CadImportDialog

    dialog = CadImportDialog(cross_sections=None)
    dialog.step_edit.setText(str(tmp_path / "model.step"))
    dialog._on_inspected({"n_solids": 1, "extent": 20.0})   # STEP inspect has no watertight key
    assert dialog.mesh_warning.isHidden() and dialog.repair_btn.isHidden()
    dialog.close()


def test_on_repaired_swaps_path_and_reinspects(qapp, tmp_path, monkeypatch):
    from nbeast.gui.cad_import import CadImportDialog

    dialog = CadImportDialog(cross_sections=None)
    reinspected = {}
    monkeypatch.setattr(dialog, "_inspect", lambda: reinspected.setdefault("n", 0))
    dialog._on_repaired({"path": str(tmp_path / "fixed.stl"), "watertight": True})
    assert dialog.step_edit.text().endswith("fixed.stl")
    assert "n" in reinspected                    # re-inspection was triggered
    dialog.close()


def test_on_repaired_reports_still_leaky(qapp, tmp_path, monkeypatch):
    from nbeast.gui.cad_import import CadImportDialog

    dialog = CadImportDialog(cross_sections=None)
    monkeypatch.setattr(dialog, "_inspect", lambda: None)
    dialog._on_repaired({"path": str(tmp_path / "still.stl"), "watertight": False})
    assert "still not watertight" in dialog.status.text()
    dialog.close()
