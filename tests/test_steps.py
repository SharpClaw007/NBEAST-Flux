"""Guided steps: the pure step-state derivation, and the window's snapshot of itself."""

import os
from dataclasses import replace

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
pytest.importorskip("PySide6")

from nbeast.core import materials, specs  # noqa: E402
from nbeast.gui import steps  # noqa: E402

OK = steps.Snapshot(is_cad=False, cad_imported=False, missing_materials=(),
                    build_error=None, freshness="none", has_result=False)


def status(snap):
    return {k: v.status for k, v in steps.derive_states(snap).items()}


def test_fresh_model_before_any_run():
    assert status(OK) == {"template": "done", "materials": "done", "geometry": "done",
                          "settings": "done", "run": "todo", "results": "unavailable",
                          "analyze": "todo"}


def test_missing_material_flags_materials_step():
    st = steps.derive_states(replace(OK, missing_materials=("UO2", "Water")))
    assert st["materials"].status == "attention"
    assert "UO2, Water" in st["materials"].reason


def test_build_error_flags_geometry_and_locks_analyze():
    st = steps.derive_states(replace(OK, build_error="pitch too small"))
    assert st["geometry"].status == "attention" and st["geometry"].reason == "pitch too small"
    assert st["analyze"].status == "unavailable"


@pytest.mark.parametrize("fresh,run", [("fresh", "done"), ("stale", "attention"),
                                       ("running", "todo"), ("saved", "todo"), ("none", "todo")])
def test_run_step_follows_freshness(fresh, run):
    assert status(replace(OK, freshness=fresh))["run"] == run


def test_results_available_only_with_a_result():
    assert status(replace(OK, has_result=True))["results"] == "todo"


def test_cad_without_import_needs_attention():
    st = status(replace(OK, is_cad=True, build_error="Import a CAD file to define the geometry."))
    assert st["materials"] == "attention" and st["geometry"] == "attention"


def test_neighbours():
    assert steps.neighbours("template") == (None, "materials")
    assert steps.neighbours("analyze") == ("results", None)


# ---- against the real window ----------------------------------------------------
@pytest.fixture(scope="module")
def qapp():
    from PySide6.QtWidgets import QApplication

    app = QApplication.instance() or QApplication([])
    yield app


def _window(tmp_path):
    from nbeast.gui.main_window import MainWindow

    return MainWindow(run_root=tmp_path, project_dir=tmp_path / "p")


@pytest.mark.parametrize("template", list(specs.SPECS))
def test_snapshot_for_every_template(qapp, tmp_path, template):
    win = _window(tmp_path)
    win.set_template(template)
    snap = win.step_snapshot()
    assert snap.build_error is None and not snap.has_result and not snap.is_cad
    win.close()


def test_state_changed_fires_on_edit_and_freshness(qapp, tmp_path):
    win = _window(tmp_path)
    win.set_template("Pin cell")
    seen = []
    win.stateChanged.connect(lambda: seen.append(1))
    p = win.spec.params_in("Geometry")[0]
    win.set_param(p.key, p.default + p.step)
    assert seen
    seen.clear()
    win._set_freshness("stale")
    assert seen and win.step_snapshot().freshness == "stale"
    win.close()


def test_snapshot_reports_missing_material_data(qapp, tmp_path, monkeypatch):
    win = _window(tmp_path)
    win.set_template("Pin cell")
    monkeypatch.setattr(materials, "available_names", lambda *_a, **_k: set())
    assert win.step_snapshot().missing_materials
    win.close()
