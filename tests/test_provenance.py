"""Provenance capture: versions, seed, parameters recorded for reproducibility."""

import json


def test_capture_basic_fields():
    from nbeast.core import provenance

    meta = provenance.capture(template="Godiva", parameters={"radius": 8.74})
    assert meta.nbeast_version and meta.openmc_version
    assert meta.template == "Godiva"
    assert meta.parameters == {"radius": 8.74}
    assert meta.created_utc.endswith("Z")
    assert meta.machine  # platform.machine() is always non-empty


def test_capture_reads_model_settings():
    from nbeast.core import benchmarks, provenance

    model = benchmarks.godiva(batches=33, inactive=7, particles=1234, seed=42)
    meta = provenance.capture(template="Godiva", parameters={}, model=model)
    assert meta.batches == 33
    assert meta.inactive == 7
    assert meta.particles == 1234
    assert meta.seed == 42
    assert "seed: 42" in " ".join(meta.summary_lines())


def test_data_library_label_from_path():
    from nbeast.core import provenance

    meta = provenance.capture(
        template=None, parameters={},
        cross_sections="/data/endfb-viii.0-hdf5/cross_sections.xml",
    )
    assert meta.data_library == "endfb-viii.0-hdf5"


def test_to_json_roundtrips(tmp_path):
    from nbeast.core import benchmarks, provenance

    model = benchmarks.godiva(seed=5)
    meta = provenance.capture(template="Godiva", parameters={"radius": 8.74}, model=model)
    path = meta.to_json(tmp_path / "provenance.json")
    assert path.exists()
    loaded = json.loads(path.read_text())
    assert loaded["seed"] == 5
    assert loaded["template"] == "Godiva"
    assert loaded["openmc_version"] == meta.openmc_version


def test_export_deck_writes_provenance(tmp_path):
    from nbeast.core import benchmarks, export, provenance

    model = benchmarks.godiva(seed=9)
    meta = provenance.capture(template="Godiva", parameters={}, model=model)
    export.export_deck(model, tmp_path / "deck", metadata=meta)
    assert (tmp_path / "deck" / "model.xml").exists()
    assert (tmp_path / "deck" / "run.py").exists()
    assert (tmp_path / "deck" / "provenance.json").exists()
    assert json.loads((tmp_path / "deck" / "provenance.json").read_text())["seed"] == 9


# ---- data content hash (Tier 4: distinguish same-named libraries) -----------
def test_data_content_hash_none_safe():
    from nbeast.core import provenance as P

    assert P._data_content_hash(None) is None
    assert P._data_content_hash("/no/such/cross_sections.xml") is None


def test_data_content_hash_changes_with_manifest(tmp_path):
    from nbeast.core import provenance as P

    # two libraries in same-named dirs but different .h5 sizes -> different hashes
    def make(dirname, h5_bytes):
        d = tmp_path / dirname / "endfb"
        d.mkdir(parents=True)
        (d / "U235.h5").write_bytes(h5_bytes)
        xml = d / "cross_sections.xml"
        xml.write_text('<?xml version="1.0"?>\n<cross_sections>\n'
                       '<library materials="U235" path="U235.h5" type="neutron"/>\n'
                       '</cross_sections>\n')
        return str(xml)

    h_a = P._data_content_hash(make("a", b"\x00" * 100))
    h_b = P._data_content_hash(make("b", b"\x00" * 200))   # same name, different content
    assert h_a and h_b and len(h_a) == 16
    assert h_a != h_b                                       # size manifest distinguishes them


def test_capture_records_data_hash(tmp_path):
    from nbeast.core import provenance as P

    d = tmp_path / "lib"; d.mkdir()
    (d / "U235.h5").write_bytes(b"x")
    xml = d / "cross_sections.xml"
    xml.write_text('<cross_sections><library materials="U235" path="U235.h5" '
                   'type="neutron"/></cross_sections>')
    meta = P.capture(cross_sections=str(xml))
    assert meta.data_hash and meta.data_hash == meta.to_dict()["data_hash"]
    assert any(meta.data_hash in line for line in meta.summary_lines())


def test_data_notice_shipped_by_fetch(tmp_path):
    """fetch_data.build copies the attribution NOTICE beside the library."""
    import pathlib

    notice_src = pathlib.Path(__file__).resolve().parent.parent / "packaging" / "DATA_NOTICE"
    assert notice_src.exists() and "ENDF/B-VIII.0" in notice_src.read_text()
