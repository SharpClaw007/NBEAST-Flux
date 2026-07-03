"""Study → standalone script (Tier 3): the emitted scripts are valid, self-contained,
and actually reproduce the study headlessly using only nbeast.core."""

import ast
import os
import pathlib
import subprocess
import sys

import pytest

from nbeast.core.studies import StudyConfig

_XS = os.environ.get("OPENMC_CROSS_SECTIONS")
requires_data = pytest.mark.skipif(
    not (_XS and pathlib.Path(_XS).exists()), reason="OPENMC_CROSS_SECTIONS not set")

_GODIVA_CTX = dict(template="Godiva", params={"radius": 8.7407},
                   materials={"material": "heu_metal_godiva"})


@pytest.mark.parametrize("kind,params", [
    ("keff", {}),
    ("sweep", {"parameter": "radius", "lo": 8.0, "hi": 9.5, "points": 4}),
    ("search", {"parameter": "radius", "target": 1.0, "lo": 8.0, "hi": 9.5, "max_evals": 8}),
    ("moderation", {}),
    ("poisoning", {"level": "1e14"}),
    ("mgxs", {}),
    ("depletion", {}),
    ("excursion", {}),
])
def test_emitted_script_is_valid_python_and_self_contained(kind, params):
    cfg = StudyConfig(kind=kind, name=f"my {kind}", params=params,
                      quality={"batches": 40, "particles": 800, "seed": 1})
    src = cfg.to_script(**_GODIVA_CTX, cross_sections="/tmp/xs.xml")
    ast.parse(src)                                         # valid Python
    assert "import nbeast" not in src.replace("from nbeast.core", "")  # core-only imports
    assert "from nbeast.core" in src and "PySide6" not in src and "nbeast.gui" not in src
    assert "/tmp/xs.xml" in src                            # cross-section path baked in


def test_sweep_script_bakes_in_range_and_param():
    cfg = StudyConfig(kind="sweep", name="r sweep",
                      params={"parameter": "radius", "lo": 8.0, "hi": 9.5, "points": 5})
    src = cfg.to_script(**_GODIVA_CTX)
    assert "'radius'" in src and "8.0" in src and "9.5" in src and "5" in src
    assert "sweep_values" in src


def test_int_param_is_coerced():
    # assembly n_side is an int parameter → the emitted sweep must round x to int
    cfg = StudyConfig(kind="sweep", name="n", params={"parameter": "n_side", "lo": 2, "hi": 5, "points": 4})
    src = cfg.to_script(template="Fuel assembly", params={"n_side": 3}, materials={})
    assert "int(round(x))" in src


@requires_data
def test_sweep_script_round_trips_headlessly(tmp_path):
    """Emit a Godiva-radius sweep, run the script with the current interpreter, and confirm
    it produces sane k values (k rises with radius; ~1.0 at the critical radius)."""
    cfg = StudyConfig(kind="sweep", name="rt",
                      params={"parameter": "radius", "lo": 8.2, "hi": 9.2, "points": 3},
                      quality={"batches": 40, "particles": 800, "seed": 1})
    script = tmp_path / "sweep_study.py"
    script.write_text(cfg.to_script(**_GODIVA_CTX, cross_sections=_XS))

    env = dict(os.environ, OPENMC_CROSS_SECTIONS=_XS)
    proc = subprocess.run([sys.executable, str(script)], cwd=tmp_path, env=env,
                          capture_output=True, text=True, timeout=300)
    assert proc.returncode == 0, f"script failed:\n{proc.stderr[-2000:]}"

    # parse the printed "points = [...]" line
    line = next(ln for ln in proc.stdout.splitlines() if ln.startswith("points ="))
    points = ast.literal_eval(line.split("=", 1)[1].strip())
    assert len(points) == 3
    ks = [k for _, k, _ in points]
    assert ks[0] < ks[-1]                                  # bigger sphere → higher k
    assert any(0.95 < k < 1.05 for k in ks)               # spans the critical radius
