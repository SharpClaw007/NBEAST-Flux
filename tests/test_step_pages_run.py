"""The guided run pages: Run settings, Run, Results and the interim Analyze page."""

import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
pytest.importorskip("PySide6")

from PySide6.QtCore import Qt  # noqa: E402
from PySide6.QtWidgets import QLabel  # noqa: E402

from nbeast.core import materials  # noqa: E402
from nbeast.gui.main_window import QUALITY_PRESETS, MainWindow, _inactive_for  # noqa: E402
from nbeast.gui.step_pages_run import (  # noqa: E402
    AnalyzeInterimPage,
    ResultsPage,
    RunPage,
    SettingsPage,
)


@pytest.fixture(scope="module")
def qapp():
    from PySide6.QtWidgets import QApplication

    app = QApplication.instance() or QApplication([])
    yield app


@pytest.fixture
def win(qapp, tmp_path):
    w = MainWindow(run_root=tmp_path, project_dir=tmp_path / "p")
    w.set_template("Pin cell")
    yield w
    w.close()


def test_quality_buttons_mirror_the_preset(win):
    page = SettingsPage(win)
    page.refresh()
    assert page.quality_buttons["Standard"].isChecked()
    page.quality_buttons["High"].click()
    assert win.quality_combo.currentText() == "High"
    assert (win.batches_spin.value(), win.particles_spin.value()) == (200, 5000)
    win.quality_combo.setCurrentText("Quick")
    page.refresh()
    assert page.quality_buttons["Quick"].isChecked() and page.batches.value() == 50


def test_advanced_is_collapsed_and_bound_both_ways(win):
    page = SettingsPage(win)
    page.refresh()
    assert page.advanced.isHidden()
    page.advanced_toggle.click()
    assert not page.advanced.isHidden()
    page.batches.setValue(300)
    assert win.batches_spin.value() == 300
    win.seed_spin.setValue(42)
    assert page.seed.value() == 42
    assert page.inactive.text().startswith(str(_inactive_for(300)))


def test_fixed_source_settings_wording(win):
    win.set_template("Shield slab")
    page = SettingsPage(win)
    page.refresh()
    assert page.inactive.text().startswith("0")
    assert "Source strength" in page.norm_label.text()


def test_preview_names_every_preset(win):
    page = SettingsPage(win)
    page.refresh()
    text = " ".join(label.text() for label in page.preview.findChildren(QLabel))
    assert "100 batches × 2,000 particles = 200,000 histories" in text
    assert all(name in text for name in QUALITY_PRESETS)


def test_run_page_buttons_mirror_actions(win):
    page = RunPage(win)
    page.refresh()
    assert page.run_button.isEnabled() and not page.stop_button.isEnabled()
    win.run_action.setEnabled(False)
    assert not page.run_button.isEnabled()


@pytest.mark.parametrize("state", ["none", "running", "fresh", "stale", "saved"])
def test_run_page_status_follows_freshness(win, state):
    page = RunPage(win)
    win._set_freshness(state)
    page.refresh()
    assert page.status.text() == win._FRESHNESS[state][0] and page.detail.text()


def test_run_page_explains_blocked_run(win, monkeypatch):
    monkeypatch.setattr(materials, "available_names", lambda *_a, **_k: set())
    page = RunPage(win)
    page.refresh()
    assert not page.blocked.isHidden() and "Materials step" in page.blocked.text()


def test_run_page_fixed_source_note(win):
    page = RunPage(win)
    page.refresh()
    assert page.fixed_note.isHidden()
    win.set_template("Shield slab")
    page.refresh()
    assert not page.fixed_note.isHidden()


def test_results_fields_fold_3d_into_a_toggle(win, monkeypatch):
    picked = []
    monkeypatch.setattr(win, "_on_result_selected", picked.append)
    page = ResultsPage(win)
    page.refresh()
    scores = [page.fields.item(i).data(Qt.UserRole) for i in range(page.fields.count())]
    assert "flux" in scores and "spectrum" in scores
    assert not any(s.endswith("__3d") for s in scores)
    page.select("flux")
    assert picked[-1] == "flux" and page.dim_buttons["3d"].isEnabled()
    page.set_3d(True)
    assert picked[-1] == "flux__3d"


def test_results_spectrum_row_shows_the_spectrum(win):
    page = ResultsPage(win)
    page.refresh()
    page.select("spectrum")
    assert win.tabs.currentWidget() is win.spectrum_view


def test_saved_runs_load_and_compare(win, monkeypatch):
    from nbeast.core.project import RunRecord

    win.project.runs[:] = [RunRecord(id="a", template="Pin cell"),
                           RunRecord(id="b", template="Pin cell")]
    loaded, compared = [], []
    monkeypatch.setattr(win, "_load_history_run", loaded.append)
    monkeypatch.setattr(win, "_compare_history_runs", lambda a, b: compared.append((a, b)))
    page = ResultsPage(win)
    page.refresh()
    assert page.runs.count() == 2 and not page.compare_button.isEnabled()
    page.runs.item(0).setSelected(True)
    assert page.load_button.isEnabled()
    page.load_button.click()
    assert loaded == ["a"]
    page.runs.item(1).setSelected(True)
    assert page.compare_button.isEnabled()
    page.compare_button.click()
    assert compared == [("a", "b")]


def test_interim_analyze_lists_studies_without_keff(win):
    win._add_study("sweep")
    page = AnalyzeInterimPage(win)
    page.refresh()
    assert page.studies.count() == 1 and "Expert mode" in page.note.text()
