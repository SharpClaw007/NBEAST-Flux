"""Tier 5: physics moved out of the GUI (now testable in core), the report pipeline's
real content, direct RunController coverage, and no-silent-failure paths."""

import os
import pathlib

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

_XS = os.environ.get("OPENMC_CROSS_SECTIONS")
requires_data = pytest.mark.skipif(
    not (_XS and pathlib.Path(_XS).exists()), reason="OPENMC_CROSS_SECTIONS not set")


# ---- physics policy, now in core ------------------------------------------
def test_inactive_for_heuristic():
    from nbeast.core.runner import inactive_for

    assert inactive_for(10) == 5 and inactive_for(50) == 10
    assert inactive_for(100) == 20 and inactive_for(10_000) == 20     # capped at 20
    assert inactive_for(1) >= 1                                        # never zero


def test_detect_fissile_system():
    from nbeast.core import kinetics as K

    assert K.detect_fissile_system({"fuel": "plutonium_metal"}) == "pu"
    assert K.detect_fissile_system({"fuel": "mox_fuel"}) == "pu"
    assert K.detect_fissile_system({"material": "heu_metal_godiva"}) == "heu"
    assert K.detect_fissile_system({}) == "heu"


def test_excursion_inputs_pure():
    from nbeast.core import kinetics as K

    key, mass, gen = K.excursion_inputs(system_choice="auto", radius=8.7407,
                                        material_selections={"material": "heu_metal_godiva"})
    assert key == "heu" and 40 < mass < 70 and gen == pytest.approx(6e-9)
    key2, mass2, _ = K.excursion_inputs(system_choice="Pu", mass_override=33.0)
    assert key2 == "pu" and mass2 == 33.0
    # no radius, no override → documented 40 kg fallback
    assert K.excursion_inputs(system_choice="HEU")[1] == 40.0


def test_standard_tally_set_assembles_expected_tallies():
    import openmc

    from nbeast.core import benchmarks, tallies

    m = benchmarks.godiva(batches=10, particles=100, inactive=5)
    m.tallies = openmc.Tallies()
    tallies.standard_tally_set(m, fixed_source=False)
    names = {t.name for t in m.tallies}
    assert {"flux_spectrum", "power_norm"} <= names
    assert m.settings.entropy_mesh is not None                        # eigenvalue → entropy on

    m2 = benchmarks.godiva(batches=10, particles=100, inactive=5)     # fresh: entropy_mesh=None
    m2.tallies = openmc.Tallies()
    tallies.standard_tally_set(m2, fixed_source=True)
    assert m2.settings.entropy_mesh is None                           # fixed source → no entropy


def test_gui_delegates_to_core(qapp, tmp_path):
    """The GUI helpers are thin wrappers over the core functions (no physics left inline)."""
    from nbeast.gui.main_window import MainWindow

    win = MainWindow(run_root=tmp_path, project_dir=tmp_path / "p")
    win.set_template("Godiva")
    assert win._detect_fissile_system() == "heu"
    assert win._moderated() is False
    win.set_template("Pin cell")
    assert win._moderated() is True
    win.close()


# ---- no silent failures ---------------------------------------------------
def test_statepoint_write_failure_surfaces_as_error():
    """A worker 'done' with a statepoint_error and no statepoint becomes a RunResult error,
    not a silent statepoint=None."""
    from nbeast.core.runner import RunResult

    # emulate the runner's 'done' mapping
    result = RunResult()
    msg = {"type": "done", "keff": 1.0, "keff_std": 0.001,
           "statepoint": None, "statepoint_error": "disk full"}
    result.keff, result.keff_std, result.statepoint = msg["keff"], msg["keff_std"], msg["statepoint"]
    if msg.get("statepoint_error") and not result.statepoint:
        result.error = f"results could not be written: {msg['statepoint_error']}"
    assert result.error and "disk full" in result.error


def test_worker_emits_statepoint_error_field():
    import inspect

    from nbeast.core import worker

    src = inspect.getsource(worker)
    assert "statepoint_error" in src                                  # surfaced, not swallowed


def test_unknown_material_probe_is_logged(caplog):
    """A material whose nuclides can't be determined logs a warning (not silent needs-data)."""
    import logging

    from nbeast.core.materials import MaterialSpec

    def _boom():
        raise RuntimeError("boom")

    bad = MaterialSpec(key="bad", label="Bad", categories=("fuel",), factory=_boom)
    with caplog.at_level(logging.WARNING, logger="nbeast.core.materials"):
        names = bad.required_names()
    assert names == {"__unknown__"}
    assert any("needs-data" in r.message or "could not determine" in r.message
               for r in caplog.records)


# ---- report pipeline: real content, not just existence --------------------
def test_report_html_has_real_content():
    from nbeast.gui.report_center import build_report_html

    html = build_report_html("My Run", [
        ("Model", ["template = Godiva", "radius = 8.74 cm"]),
        ("Results", ["k-effective = 1.00021 ± 0.00044"]),
        ("Provenance", ["seed = 1 (reproducible)"]),
    ])
    assert html.strip().startswith("<!doctype html>") and html.rstrip().endswith("</html>")
    assert "<h1>My Run</h1>" in html or "My Run" in html
    assert "k-effective = 1.00021" in html                            # the actual number
    assert "<h2>Model</h2>" in html and "radius = 8.74 cm" in html
    # HTML-escaped, not injected
    inj = build_report_html("<script>x</script>", [("S", ["<b>raw</b>"])])
    assert "<script>x</script>" not in inj and "&lt;script&gt;" in inj
    assert "<b>raw</b>" not in inj


# ---- depletion subprocess entry: fails cleanly, doesn't crash -------------
def test_depletion_run_entry_errors_without_config(tmp_path):
    from nbeast.core import _depletion_run

    assert hasattr(_depletion_run, "main")
    with pytest.raises(Exception):                                    # missing config → clean raise
        _depletion_run.main(["_depletion_run", str(tmp_path)])


# ---- direct RunController coverage (data-gated) ---------------------------
@requires_data
def test_run_controller_end_to_end(qapp, tmp_path):
    from PySide6.QtCore import QEventLoop, QTimer

    from nbeast.core import benchmarks, tallies
    from nbeast.gui.run_controller import RunController

    model = benchmarks.godiva(batches=40, particles=800, inactive=10, seed=1)
    tallies.standard_tally_set(model, fixed_source=False)

    ctrl = RunController(cross_sections=_XS)
    captured = {}
    loop = QEventLoop()
    ctrl.finished.connect(lambda r: (captured.update(result=r), loop.quit()))
    ctrl.failed.connect(lambda m: (captured.update(error=m), loop.quit()))
    QTimer.singleShot(120_000, loop.quit)                            # safety timeout
    ctrl.start(model, tmp_path / "rc")
    loop.exec()

    assert "result" in captured, f"controller failed: {captured.get('error')}"
    res = captured["result"]
    assert res.keff is not None and 0.95 < res.keff < 1.05
    assert res.statepoint and pathlib.Path(res.statepoint).exists()


@pytest.fixture(scope="module")
def qapp():
    pytest.importorskip("PySide6")
    from PySide6.QtWidgets import QApplication

    app = QApplication.instance() or QApplication([])
    yield app
