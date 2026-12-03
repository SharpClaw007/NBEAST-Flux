"""The guided model pages: Template, Materials and Geometry."""

import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
pytest.importorskip("PySide6")

from nbeast.core import cad, materials, specs  # noqa: E402
from nbeast.gui.main_window import CAD_TEMPLATE, MainWindow  # noqa: E402
from nbeast.gui.step_pages import GeometryPage, MaterialsPage, TemplatePage  # noqa: E402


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


@pytest.mark.parametrize("template", list(specs.SPECS))
def test_every_template_renders_every_page(win, template):
    win.set_template(template)
    pages = [TemplatePage(win), MaterialsPage(win), GeometryPage(win)]
    for page in pages:
        page.refresh()
        page.refresh()                      # idempotent
    geo = pages[2]
    assert geo.form.keys() == [p.key for p in win.spec.params_in("Geometry")]
    assert geo.fixed_note.isHidden() == bool(geo.form.keys())
    assert set(pages[1].pickers) == {r.key for r in win.spec.material_roles}
    assert pages[0].cards[template].isChecked()


def test_template_card_switches_template(win):
    page = TemplatePage(win)
    page.refresh()
    other = next(n for n in specs.SPECS if n != win._template)
    page.cards[other].click()
    assert win._template == other


def test_cad_card_reverts_when_cad_is_unavailable(win, monkeypatch):
    monkeypatch.setattr(cad, "is_available", lambda: False)
    page = TemplatePage(win)
    page.refresh()
    before = win._template
    page.cards[CAD_TEMPLATE].click()
    page.refresh()
    assert win._template == before and page.cards[before].isChecked()


def test_example_button_loads_the_example(win):
    page = TemplatePage(win)
    page.example_buttons["godiva"].click()
    assert win._template == "Godiva"


def test_geometry_edit_goes_through_the_document(win):
    page = GeometryPage(win)
    page.refresh()
    p = win.spec.params_in("Geometry")[0]
    page.form.editor(p.key).setValue(p.default + p.step)
    assert win._param_values[win._template][p.key] == pytest.approx(p.default + p.step)
    assert win.doc.undo_stack.count() == 1


def test_undo_updates_field_without_new_command(win):
    page = GeometryPage(win)
    page.refresh()
    p = win.spec.params_in("Geometry")[0]
    page.form.editor(p.key).setValue(p.default + p.step)
    win.doc.undo_stack.undo()
    page.refresh()
    assert page.form.editor(p.key).value() == pytest.approx(p.default)
    assert win.doc.undo_stack.count() == 1 and win.doc.undo_stack.canRedo()


def test_units_switch_converts_the_field_not_the_model(win):
    page = GeometryPage(win)
    page.refresh()
    p = next(q for q in win.spec.params_in("Geometry") if q.unit == "cm")
    win.units_combo.setCurrentIndex(1)
    page.refresh()
    assert page.form.editor(p.key).suffix() == " in"
    assert win._param_values[win._template][p.key] == pytest.approx(p.default)
    assert win.doc.undo_stack.count() == 0


def test_missing_material_data_shows_banner_and_button(win, monkeypatch):
    monkeypatch.setattr(materials, "available_names", lambda *_a, **_k: set())
    opened = []
    monkeypatch.setattr(win, "_open_data_library", lambda **k: opened.append(k))
    page = MaterialsPage(win)
    page.refresh()
    assert not page.banner.isHidden() and "Needs cross-section data" in page.banner.text()
    page.data_button.click()
    assert opened


def test_material_pick_is_undoable(win):
    page = MaterialsPage(win)
    page.refresh()
    role = win.spec.material_roles[0]
    combo = page.pickers[role.key]
    other = next(i for i in range(combo.count())
                 if combo.itemData(i) != win._material_values[win._template][role.key])
    combo.setCurrentIndex(other)
    combo.activated.emit(other)
    assert win._material_values[win._template][role.key] == combo.itemData(other)
    assert win.doc.undo_stack.count() == 1


def test_cad_pages_show_the_summary(win):
    win.doc.set_template(CAD_TEMPLATE)
    win._cad.update(step="/tmp/part.step", materials=["heu"])
    for page in (MaterialsPage(win), GeometryPage(win)):
        page.refresh()
        assert not page.cad.isHidden() and page.form.isHidden()
        assert "part.step" in page.cad.file_label.text() and page.cad.solids.count() == 1
