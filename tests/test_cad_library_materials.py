"""CAD import can assign downloaded data-library materials, not just the 4 presets."""

import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

XS = os.environ.get("OPENMC_CROSS_SECTIONS")


# ---- core serialization (Qt-free) ------------------------------------------
def test_library_material_spec_expands_to_nuclides():
    from nbeast.core import cad

    spec = cad.library_material_spec("uo2", XS)
    assert spec["name"] == "lib_uo2"
    assert spec["density"] > 0 and spec["density_units"] == "g/cm3"
    names = [n["nuclide"] for n in spec["nuclides"]]
    assert "U235" in names and "O16" in names          # add_element expanded
    assert all("percent_type" in n for n in spec["nuclides"])


def test_library_material_spec_captures_thermal_scattering():
    from nbeast.core import cad, materials

    if "water" not in materials.LIBRARY:
        pytest.skip("no water in library")
    spec = cad.library_material_spec("water", XS)
    assert "c_H_in_H2O" in spec["sab"]                  # S(alpha,beta) survives


def test_material_specs_mixes_presets_and_library_uniquely():
    from nbeast.core import cad

    specs = cad.material_specs(["heu", "lib_uo2", "heu", "lib_water"], cross_sections=XS)
    names = [s["name"] for s in specs]
    assert names == ["heu", "lib_uo2", "lib_water"]     # deduped, order-preserving
    heu = next(s for s in specs if s["name"] == "heu")
    assert heu["nuclides"] == cad.MATERIAL_PRESETS["heu"]["nuclides"]


def test_lib_tag_never_collides_with_preset():
    from nbeast.core import cad

    # a library key equal to a preset key still yields a distinct tag
    assert not any(f"lib_{k}" in cad.MATERIAL_PRESETS for k in ("uo2", "water"))


# ---- dialog wiring ----------------------------------------------------------
@pytest.fixture(scope="module")
def qapp():
    pytest.importorskip("PySide6")
    from PySide6.QtWidgets import QApplication

    app = QApplication.instance() or QApplication([])
    yield app


def test_combo_offers_presets_plus_library(qapp):
    from nbeast.core import cad, materials
    from nbeast.gui.cad_import import CadImportDialog

    dialog = CadImportDialog(cross_sections=XS)
    combo = dialog._material_combo()
    datas = [combo.itemData(i) for i in range(combo.count())]
    lib_tags = [d for d in datas if d and d.startswith("lib_")]
    assert lib_tags, "no library materials offered"
    # every offered library tag resolves to a real, installed material
    installed = materials.available_names(XS)
    for tag in lib_tags:
        key = tag[len("lib_"):]
        assert key in materials.LIBRARY and materials.LIBRARY[key].is_available(installed)
    # presets still present + listed first
    assert all(d in cad.MATERIAL_PRESETS for d in datas[:len(cad.MATERIAL_PRESETS)])
    dialog.close()


def test_resolvers_give_color_and_label_for_both_sources(qapp):
    from nbeast.gui.cad_import import CadImportDialog

    dialog = CadImportDialog(cross_sections=XS)
    # preset
    assert dialog._tag_color("heu").startswith("#")
    assert dialog._tag_label("heu") == "HEU metal (Godiva)"
    # library
    assert dialog._tag_color("lib_uo2").startswith("#")
    assert dialog._tag_label("lib_uo2")           # non-empty
    # unknown tag degrades gracefully
    assert dialog._tag_color("lib_does_not_exist") == "#b0b0b0"
    dialog.close()


def test_assigning_library_material_flows_through_colors_labels(qapp):
    from nbeast.gui.cad_import import CadImportDialog

    dialog = CadImportDialog(cross_sections=XS)
    dialog._on_inspected(2)
    combo = dialog.table.cellWidget(0, 1)
    # pick the first library entry
    lib_idx = next(i for i in range(combo.count())
                   if combo.itemData(i) and combo.itemData(i).startswith("lib_"))
    combo.setCurrentIndex(lib_idx)
    colors, labels = dialog._colors_labels()
    assert colors[0].startswith("#") and labels[0]
    assert dialog.table.item(0, 0).background().color().isValid()
    dialog.close()
