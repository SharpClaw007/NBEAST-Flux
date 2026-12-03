"""ParameterForm: labelled, unit-aware editors for a template's parameters."""

import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
pytest.importorskip("PySide6")

from PySide6.QtWidgets import QSpinBox  # noqa: E402

from nbeast.core import specs  # noqa: E402
from nbeast.gui.parameter_form import ParameterForm  # noqa: E402

PITCH = specs.Parameter("pitch", "Pitch", 1.26, 0.5, 5.0, step=0.01, decimals=3, unit="cm")
N = specs.Parameter("n_side", "Pins per side", 7, 1, 17, step=1, kind="int")


@pytest.fixture(scope="module")
def qapp():
    from PySide6.QtWidgets import QApplication

    app = QApplication.instance() or QApplication([])
    yield app


def test_builds_one_editor_per_parameter(qapp):
    form = ParameterForm()
    form.set_fields([PITCH, N], {"pitch": 1.26, "n_side": 7}, "SI")
    assert form.keys() == ["pitch", "n_side"]
    assert form.editor("pitch").value() == pytest.approx(1.26)
    assert form.editor("pitch").suffix() == " cm"
    assert isinstance(form.editor("n_side"), QSpinBox) and form.label_text("pitch") == "Pitch"


def test_user_edit_emits_stored_units(qapp):
    form = ParameterForm()
    form.set_fields([PITCH], {"pitch": 1.26}, "US")
    seen = []
    form.edited.connect(lambda k, v: seen.append((k, v)))
    assert form.editor("pitch").suffix() == " in"
    form.editor("pitch").setValue(1.0)
    assert seen == [("pitch", pytest.approx(2.54))]


def test_set_value_does_not_emit(qapp):
    form = ParameterForm()
    form.set_fields([PITCH], {"pitch": 1.26}, "SI")
    seen = []
    form.edited.connect(lambda *a: seen.append(a))
    form.set_value("pitch", 1.5)
    assert form.editor("pitch").value() == pytest.approx(1.5) and not seen


def test_same_fields_keep_their_editors(qapp):
    form = ParameterForm()
    form.set_fields([PITCH], {"pitch": 1.26}, "SI")
    before = form.editor("pitch")
    form.set_fields([PITCH], {"pitch": 1.4}, "SI")
    assert form.editor("pitch") is before and before.value() == pytest.approx(1.4)
    form.set_fields([PITCH], {"pitch": 1.4}, "US")
    assert form.editor("pitch") is not before


def test_empty_field_list_is_allowed(qapp):
    form = ParameterForm()
    form.set_fields([], {}, "SI")
    assert form.keys() == []
