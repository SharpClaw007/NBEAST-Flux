"""Tier 3 GUI: export-as-script, the 🎲 new-seed, and the same-realization guards."""

import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")


@pytest.fixture(scope="module")
def qapp():
    pytest.importorskip("PySide6")
    from PySide6.QtWidgets import QApplication

    app = QApplication.instance() or QApplication([])
    yield app


def _win(tmp_path):
    from nbeast.gui.main_window import MainWindow

    return MainWindow(run_root=tmp_path, project_dir=tmp_path / "p")


def test_export_study_script_writes_runnable_file(qapp, tmp_path, monkeypatch):
    from PySide6.QtWidgets import QFileDialog

    win = _win(tmp_path)
    win.set_template("Godiva")
    cfg = win.studies.add("sweep", win._current_settings(),
                          params={"parameter": "radius", "lo": 8.0, "hi": 9.5, "points": 3})
    out = tmp_path / "exported.py"
    monkeypatch.setattr(QFileDialog, "getSaveFileName",
                        staticmethod(lambda *a, **k: (str(out), "")))
    win._export_study_script(cfg.study_id)
    assert out.exists()
    src = out.read_text()
    import ast
    ast.parse(src)                                        # valid Python
    assert "sweep_values" in src and "'radius'" in src and "nbeast.gui" not in src
    win.close()


def test_export_cancelled_writes_nothing(qapp, tmp_path, monkeypatch):
    from PySide6.QtWidgets import QFileDialog

    win = _win(tmp_path)
    win.set_template("Godiva")
    cfg = win.studies.add("keff", win._current_settings())
    monkeypatch.setattr(QFileDialog, "getSaveFileName",
                        staticmethod(lambda *a, **k: ("", "")))   # user cancels
    win._export_study_script(cfg.study_id)                # must not raise
    win.close()


def test_new_seed_changes_seed(qapp, tmp_path):
    win = _win(tmp_path)
    seeds = set()
    for _ in range(8):
        win._new_seed()
        s = win.seed_spin.value()
        assert 1 <= s <= 2_147_483_647
        seeds.add(s)
    assert len(seeds) > 1                                 # actually varies
    win.close()


def test_identical_archived_run_detection(qapp, tmp_path):
    win = _win(tmp_path)
    win.set_template("Godiva")
    assert win._identical_archived_run() is False         # nothing archived yet

    class _Rec:
        template = "Godiva"
        seed = win.seed_spin.value()
        batches = win.batches_spin.value()
        particles = win.particles_spin.value()
        parameters = dict(win._param_values["Godiva"])

    win.project.runs.append(_Rec())
    assert win._identical_archived_run() is True          # same config+seed
    win._new_seed()
    assert win._identical_archived_run() is False         # 🎲 → independent
    win.close()


def test_compare_same_realization_helper(qapp):
    from nbeast.gui.compare_dialog import CompareDialog

    class _Rec:
        def __init__(self, seed, params):
            self.template, self.seed = "Godiva", seed
            self.batches, self.particles = 100, 5000
            self.parameters = params

    a = _Rec(1, {"radius": 8.74})
    same = _Rec(1, {"radius": 8.74})
    diff_seed = _Rec(2, {"radius": 8.74})
    diff_param = _Rec(1, {"radius": 9.00})
    assert CompareDialog._same_realization(a, same) is True
    assert CompareDialog._same_realization(a, diff_seed) is False
    assert CompareDialog._same_realization(a, diff_param) is False
