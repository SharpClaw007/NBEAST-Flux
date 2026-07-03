"""The validation single-source-of-truth stays coherent — fast, no OpenMC.

Guards that REFERENCES, the doc table, and the acceptance logic can't drift apart
structurally (the numeric agreement is checked by the runs in test_benchmarks.py and
scripts/regenerate_validation.py)."""

import pathlib

from nbeast.core import benchmarks as B

_DOC = pathlib.Path(__file__).resolve().parent.parent / "docs" / "validation.md"
_SCRIPT = pathlib.Path(__file__).resolve().parent.parent / "scripts" / "regenerate_validation.py"


def test_every_reference_has_a_real_factory():
    for ref in B.REFERENCES.values():
        assert hasattr(B, ref.factory), f"{ref.key}: no benchmarks.{ref.factory}"
        assert ref.published > 0 and ref.published_sigma >= 0
        assert ref.doc_quality[2] >= ref.ci_quality[2]        # doc runs no fewer particles


def test_within_band_and_band_agree():
    ref = B.REFERENCES["godiva"]
    lo, hi = B.band(ref, 0.0009)
    assert B.within_band(ref, lo + 1e-9, 0.0009) and B.within_band(ref, hi - 1e-9, 0.0009)
    assert not B.within_band(ref, hi + 1e-3, 0.0009)          # outside the interval
    # a cheaper (larger-σ) run gets a wider band — the documented CI widening
    assert (B.band(ref, 0.003)[1] - B.band(ref, 0.003)[0]) > (hi - lo)


def test_pincell_band_is_the_documented_window():
    lo, hi = B.band(B.REFERENCES["pincell"], 0.0009)
    assert round(lo, 3) == 1.401 and round(hi, 3) == 1.425    # matches the doc/test window


def test_doc_has_generator_markers_and_every_anchor_label():
    text = _DOC.read_text()
    assert "BEGIN criticality-anchors" in text and "END criticality-anchors" in text
    for ref in B.REFERENCES.values():
        assert ref.label in text, f"{ref.key} label missing from validation.md"


def test_regenerator_script_exists_and_is_referenced():
    assert _SCRIPT.exists()
    assert "regenerate_validation.py" in _DOC.read_text()
