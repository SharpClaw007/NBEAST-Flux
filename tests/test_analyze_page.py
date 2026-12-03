"""The guided Analyze step: studies open in-pane, run, persist and survive leaving."""

import os
import pathlib
import time

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
pytest.importorskip("PySide6")

from PySide6.QtWidgets import QApplication  # noqa: E402

from nbeast.core.studies import StudyResult  # noqa: E402
from nbeast.gui.main_window import MainWindow  # noqa: E402

_XS = os.environ.get("OPENMC_CROSS_SECTIONS")
requires_data = pytest.mark.skipif(
    not (_XS and pathlib.Path(_XS).exists()),
    reason="OPENMC_CROSS_SECTIONS not set or missing",
)


@pytest.fixture(scope="module")
def qapp():
    app = QApplication.instance() or QApplication([])
    yield app


@pytest.fixture
def win(qapp, tmp_path):
    w = MainWindow(run_root=tmp_path, project_dir=tmp_path / "p", mode="guided")
    w.set_template("Pin cell")
    yield w
    w.close()


# ---- helpers ------------------------------------------------------------------------
def stub(panel):
    """Make the panel's worker start a no-op, so a run can be driven by hand."""
    panel.controller.start = lambda *a, **k: None


def reopen(win, tmp_path):
    """Close the window and open a new one on the same project."""
    win.close()
    return MainWindow(run_root=tmp_path, project_dir=tmp_path / "p", mode="guided")


def wait_until(predicate, timeout_s):
    deadline = time.monotonic() + timeout_s
    while not predicate():
        if time.monotonic() > deadline:
            raise TimeoutError("condition not met in time")
        QApplication.processEvents()
        time.sleep(0.02)


# ---- tests ------------------------------------------------------------------------------
def test_gallery_is_full_width_until_a_study_opens(win):
    page = win.guided.pages["analyze"]
    win.guided.go_to("analyze")
    assert page.open_id is None and win.guided._body.currentWidget() is page.gallery
    page.new_study("sweep")
    sid = page.open_id
    assert win.studies.get(sid).kind == "sweep" and win.guided._body.currentIndex() == 0
    assert win.guided.preview_stack.currentWidget() is page.preview_slot
    assert page.host.crumb.text() == "Analyze › Parameter sweep"
    assert page.host.substeps["configure"].property("current") == "true"
    page.host.back_button.click()
    assert page.open_id is None and win.guided._body.currentWidget() is page.gallery


@pytest.mark.parametrize("template,kind", [("Pin cell", k) for k in (
    "sweep", "search", "moderation", "poisoning", "mgxs", "depletion")]
    + [("Godiva", "excursion"), ("Godiva", "activation")])
def test_every_kind_opens_in_pane(win, template, kind):
    page = win.guided.pages["analyze"]
    win.set_template(template)
    win.guided.go_to("analyze")
    page.new_study(kind)
    assert page.open_id and kind in page.panel.kinds and page.host.isVisibleTo(win)


def test_excursion_previews_in_the_excursion_view(win):
    page = win.guided.pages["analyze"]
    win.set_template("Godiva")
    win.guided.go_to("analyze")
    page.new_study("excursion")
    assert win.guided.preview_stack.currentIndex() == 0
    assert win.tabs.currentWidget() is win.excursion_view
    assert win.guided.current() == "analyze"


def test_settings_and_result_survive_reopening(win, tmp_path):
    page = win.guided.pages["analyze"]
    win.guided.go_to("analyze")
    page.new_study("sweep")
    sid = page.open_id
    page.panel.n_spin.setValue(4)
    page.panel.batches_spin.setValue(25)
    page.close_study()
    assert win.studies.get(sid).params["points"] == 4
    assert win.studies.get(sid).params["batches"] == 25
    win.studies.set_result(sid, StudyResult(
        ok=True, summary="2 points", points=[[1.2, 1.3, 0.001], [1.3, 1.35, 0.001]],
        data={"parameter": "pitch", "mode": "sweep"}))
    win2 = reopen(win, tmp_path)
    try:
        page2 = win2.guided.pages["analyze"]
        win2.guided.go_to("analyze")
        assert page2.open_study(sid)
        assert page2.panel.n_spin.value() == 4 and page2.panel.table.rowCount() == 2
        assert page2.host.substeps["result"].property("current") == "true"
        assert page2.host.note.isHidden()
    finally:
        win2.close()


def test_old_mgxs_result_asks_to_run_again(win):
    page = win.guided.pages["analyze"]
    win._add_study("mgxs")
    sid = win.studies.configs()[-1].study_id
    win.studies.set_result(sid, StudyResult(ok=True, summary="2-group constants for 3 domains"))
    win.guided.go_to("analyze")
    page.open_study(sid)
    assert page.host.note.text() == "Run again to see the full result."
    assert "2-group constants" in page.panel.status.text()


def test_result_is_stored_with_the_model_signature(win):
    page = win.guided.pages["analyze"]
    win.guided.go_to("analyze")
    page.new_study("sweep")
    sid = page.open_id
    stub(page.panel)
    page.panel.start()
    page.panel._on_point(1.2, 1.3, 0.001)
    page.panel._on_finished({"mode": "sweep", "points": [(1.2, 1.3, 0.001)], "stopped": False})
    saved = win.studies.get_result(sid)
    assert len(saved.points) == 1 and saved.data["model_signature"] == win._current_signature()


def test_result_notes_a_changed_model(win):
    test_result_is_stored_with_the_model_signature(win)
    page = win.guided.pages["analyze"]
    assert page.host.note.isHidden()
    win.set_param("pitch", win.doc.current_params["pitch"] + 0.1)
    page.refresh()
    assert page.host.note.text() == "The model changed since this result was computed."


def test_leaving_a_running_study_keeps_it_running(win):
    page = win.guided.pages["analyze"]
    win.guided.go_to("analyze")
    page.new_study("sweep")
    sid = page.open_id
    panel = page.panel
    stub(panel)
    panel.start()
    page.close_study()
    win.guided.go_to("geometry")
    assert win.arbiter.owner == sid and not win.run_bar.progress.isHidden()
    assert not win.guided.pages["geometry"].isEnabled()
    panel._on_point(1.2, 1.3, 0.001)
    panel._on_finished({"mode": "sweep", "points": [(1.2, 1.3, 0.001)], "stopped": False})
    assert win.studies.get_result(sid).ok and not win.arbiter.busy
    assert win.run_bar.progress.isHidden()
    win.guided.go_to("analyze")
    page.open_study(sid)
    assert page.panel is panel and panel.table.rowCount() == 1


def test_mode_switch_during_study_run(win):
    page = win.guided.pages["analyze"]
    win.guided.go_to("analyze")
    page.new_study("sweep")
    sid = page.open_id
    stub(page.panel)
    page.panel.start()
    win.set_mode("expert")
    assert win.arbiter.owner == sid and win.model_tree.currentItem() is not None
    assert win.model_tree.node_kind(win.model_tree.currentItem()) == ("study", sid)
    win.set_mode("guided")
    assert win.guided.current() == "analyze" and page.open_id == sid and page.panel.running


def test_stop_in_the_run_bar_stops_the_study(win, monkeypatch):
    page = win.guided.pages["analyze"]
    win.guided.go_to("analyze")
    page.new_study("sweep")
    stub(page.panel)
    page.panel.start()
    hits = []
    monkeypatch.setattr(page.panel.controller, "cancel", lambda: hits.append(1))
    win.stop_action.trigger()
    assert hits == [1]


def test_cmd_r_runs_the_open_study_and_the_run_button_runs_the_baseline(win, monkeypatch):
    page = win.guided.pages["analyze"]
    calls = []
    monkeypatch.setattr(win, "start_run", lambda: calls.append("baseline"))
    win.guided.go_to("analyze")
    page.new_study("sweep")
    monkeypatch.setattr(page.panel, "start", lambda: calls.append("study"))
    win.run_action.trigger()
    win.run_button.click()
    page.close_study()
    win.run_action.trigger()
    assert calls == ["study", "baseline", "baseline"]


def test_template_change_drops_open_studies(win):
    page = win.guided.pages["analyze"]
    win.guided.go_to("analyze")
    page.new_study("sweep")
    win.set_template("Godiva")
    assert page.open_id is None and page.panel is None


def test_closing_the_window_stops_a_running_study(win):
    page = win.guided.pages["analyze"]
    win.guided.go_to("analyze")
    page.new_study("sweep")
    panel = page.panel
    stub(panel)
    panel.start()
    win.close()
    assert not panel.running and not win.arbiter.busy


def test_analyze_page_lists_studies_without_keff(win):           # replaces the interim-page test
    page = win.guided.pages["analyze"]
    win._add_study("sweep")
    win.guided.go_to("analyze")
    assert [b.text().split(" · ")[0] for b in page.gallery.chips] == ["Parameter sweep"]


@requires_data
def test_sweep_runs_from_the_analyze_step_and_persists(win):
    page = win.guided.pages["analyze"]
    win.guided.go_to("analyze")
    page.new_study("sweep")
    sid = page.open_id
    p = page.panel
    p.n_spin.setValue(2)
    p.batches_spin.setValue(10)
    p.particles_spin.setValue(100)
    p.start()
    wait_until(lambda: not p.running, timeout_s=180)
    r = win.studies.get_result(sid)
    assert r.ok and len(r.points) == 2 and p.table.rowCount() == 2 and not win.edit_locked
