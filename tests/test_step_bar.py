"""The step bar: seven numbered step buttons carrying their state."""

import os
from dataclasses import replace

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
pytest.importorskip("PySide6")

from nbeast.gui import steps  # noqa: E402
from nbeast.gui.step_bar import StepBar  # noqa: E402

OK = steps.Snapshot(is_cad=False, cad_imported=False, missing_materials=(),
                    build_error=None, freshness="none", has_result=False)


@pytest.fixture(scope="module")
def qapp():
    from PySide6.QtWidgets import QApplication

    app = QApplication.instance() or QApplication([])
    yield app


def states(**over):
    snap = replace(OK, **over)
    return steps.derive_states(snap)


def test_seven_numbered_buttons(qapp):
    bar = StepBar()
    bar.set_states(states())
    assert [bar.button(k).text() for k, _ in steps.STEPS][:2] == ["1  Template", "2  Materials"]


def test_states_map_to_properties_and_enabled(qapp):
    bar = StepBar()
    bar.set_states(states(missing_materials=("UO2",)))
    assert bar.button("materials").property("state") == "attention"
    assert "UO2" in bar.button("materials").toolTip()
    assert not bar.button("materials").icon().isNull()
    assert not bar.button("results").isEnabled() and bar.button("run").isEnabled()


def test_current_is_exclusive(qapp):
    bar = StepBar()
    bar.set_states(states())
    bar.set_current("geometry")
    assert bar.current() == "geometry"
    assert [k for k, _ in steps.STEPS if bar.button(k).property("current") == "true"] == ["geometry"]


def test_click_requests_the_step(qapp):
    bar = StepBar()
    bar.set_states(states())
    seen = []
    bar.stepRequested.connect(seen.append)
    bar.button("run").click()
    assert seen == ["run"]
