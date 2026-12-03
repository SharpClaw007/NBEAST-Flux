"""The Analyze gallery: eight cards with availability, saved studies as chips."""

import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
pytest.importorskip("PySide6")

from PySide6.QtWidgets import QApplication  # noqa: E402

from nbeast.core.studies import StudyResult  # noqa: E402
from nbeast.gui import theme  # noqa: E402
from nbeast.gui.analysis_state import ANALYSIS_KINDS  # noqa: E402
from nbeast.gui.analyze_page import AnalyzeGallery  # noqa: E402
from nbeast.gui.main_window import MainWindow  # noqa: E402


@pytest.fixture(scope="module")
def qapp():
    app = QApplication.instance() or QApplication([])
    yield app


@pytest.fixture
def win(qapp, tmp_path):
    w = MainWindow(run_root=tmp_path, project_dir=tmp_path / "p")
    w.set_template("Pin cell")
    yield w
    w.close()


def test_eight_cards_with_copy(win):
    g = AnalyzeGallery(win)
    g.refresh()
    assert list(g.cards) == list(ANALYSIS_KINDS)
    c = g.cards["sweep"]
    assert c.title.text() == "Parameter sweep" and c.question.text().endswith("?")
    assert c.status.text() == "Ready" and c.action_button.text() == "Set up →"


def test_inapplicable_card_is_dimmed_and_explains(win):
    g = AnalyzeGallery(win)
    g.refresh()
    c = g.cards["excursion"]
    assert c.property("state") == "dimmed" and c.action_button.text() == "Why?"
    assert c.reason.isHidden()
    c.action_button.click()
    assert not c.reason.isHidden() and "expansion feedback" in c.reason.text()


def test_shield_slab_dims_everything_under_one_sentence(win):
    win.set_template("Shield slab")
    g = AnalyzeGallery(win)
    g.refresh()
    assert all(c.property("state") == "dimmed" for c in g.cards.values())
    assert not g.banner.isHidden() and "eigenvalue model" in g.banner.text()


def test_saved_studies_show_as_chips_and_counts(win):
    win._add_study("sweep")
    sid = win.studies.configs()[-1].study_id
    win.studies.set_result(sid, StudyResult(ok=True, summary="5 points swept over Pitch"))
    g = AnalyzeGallery(win)
    g.refresh()
    got = []
    g.studyRequested.connect(got.append)
    assert [b.text() for b in g.chips] == ["Parameter sweep · 5 points swept over Pitch"]
    assert g.cards["sweep"].status.text() == "1 saved"
    assert g.cards["sweep"].action_button.text() == "New →"
    g.chips[0].click()
    assert got == [sid]


def test_card_asks_for_a_new_study(win):
    g = AnalyzeGallery(win)
    g.refresh()
    got = []
    g.newStudyRequested.connect(got.append)
    g.cards["mgxs"].action_button.click()
    assert got == ["mgxs"]


def test_card_updates_when_data_arrives(win, monkeypatch):
    from nbeast.core import poisons

    monkeypatch.setattr(poisons, "is_available", lambda *_: False)
    g = AnalyzeGallery(win)
    g.refresh()
    opened = []
    assert g.cards["poisoning"].status.text() == "Needs Xe/Sm data"

    def fake_library(focus_category=None):
        opened.append(focus_category)
        monkeypatch.setattr(poisons, "is_available", lambda *_: True)

    monkeypatch.setattr(win, "_open_data_library", fake_library)
    g.cards["poisoning"].action_button.click()
    assert opened == ["Poisons"] and g.cards["poisoning"].status.text() == "Ready"


def test_gallery_renders_in_both_themes(win):
    g = AnalyzeGallery(win)
    g.refresh()
    for name in ("light", "dark"):
        theme.apply(QApplication.instance(), name)
        g.grab()
