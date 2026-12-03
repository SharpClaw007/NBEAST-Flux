"""Availability and card states for the Analyze gallery."""

import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from nbeast.core import studies as core_studies  # noqa: E402
from nbeast.gui.analysis_state import (  # noqa: E402
    ANALYSIS_KINDS,
    AnalysisContext,
    card_states,
    none_apply,
)

BASE = dict(is_cad=False, fixed_source=False, moderated=True, poisons_ready=True,
            depletion_ready=True, decay_ready=True, saved={})


def ctx(**kw):
    return AnalysisContext(**{**BASE, **kw})


@pytest.fixture(scope="module")
def qapp():
    pytest.importorskip("PySide6")
    from PySide6.QtWidgets import QApplication

    app = QApplication.instance() or QApplication([])
    yield app


def test_all_eight_kinds_in_registry_order():
    assert tuple(card_states(ctx())) == ANALYSIS_KINDS == (
        "sweep", "search", "moderation", "poisoning", "mgxs", "depletion", "excursion",
        "activation")


def test_moderated_lattice():
    st = card_states(ctx())
    assert st["excursion"].status == "not_applicable"
    assert "expansion feedback" in st["excursion"].reason
    assert all(st[k].status == "ready" for k in ANALYSIS_KINDS if k != "excursion")


def test_bare_assembly():
    st = card_states(ctx(moderated=False))
    assert st["excursion"].status == "ready"
    assert st["moderation"].status == st["poisoning"].status == "not_applicable"


def test_fixed_source_and_cad_dim_everything():
    for c in (ctx(fixed_source=True, moderated=False), ctx(is_cad=True)):
        assert all(s.status == "not_applicable" for s in card_states(c).values())
        assert none_apply(c)
    assert none_apply(ctx()) is None


def test_missing_data_and_addon():
    st = card_states(ctx(poisons_ready=False, depletion_ready=False, decay_ready=False))
    assert (st["depletion"].status, st["depletion"].status_text) == ("needs_data",
                                                                    "Needs chain data")
    assert (st["poisoning"].status, st["poisoning"].action) == ("needs_data", "download")
    assert (st["activation"].status, st["activation"].action) == ("needs_addon", "install")


def test_not_applicable_wins_over_missing_data():
    st = card_states(ctx(moderated=False, poisons_ready=False))
    assert st["poisoning"].status == "not_applicable"


def test_saved_count():
    s = card_states(ctx(saved={"sweep": 2}))["sweep"]
    assert (s.status, s.status_text, s.action) == ("saved", "2 saved", "new")


@pytest.mark.parametrize("template", ["Pin cell", "Godiva", "Shield slab"])
def test_addable_kinds_unchanged(qapp, tmp_path, template):
    # the tree's Add-study list is the same set core.available_kinds gave before
    from nbeast.gui.main_window import MainWindow

    win = MainWindow(run_root=tmp_path, project_dir=tmp_path / "p")
    win.set_template(template)
    eigen = not win._is_fixed_source
    moderated = eigen and win._moderated()
    expected = core_studies.available_kinds(eigenvalue=eigen, moderated=moderated)
    applicable = ["keff"] + [k for k, s in card_states(win.analysis_context()).items()
                             if s.status != "not_applicable"]
    assert applicable == expected
    win.close()
