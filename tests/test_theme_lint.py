"""No GUI module names a colour itself — colours come from ``nbeast.gui.theme``."""

import re
from pathlib import Path

GUI = Path(__file__).resolve().parents[1] / "src" / "nbeast" / "gui"

# theme.py defines the palettes, brand.py the logo; report.py and report_center.py build
# the exported report, which stays light whatever the on-screen theme.
ALLOWED = {"theme.py", "brand.py", "report.py", "report_center.py"}
# Files not migrated yet. Tasks 4 and 5 remove entries; test_migration_is_complete
# (Task 7) asserts it is empty.
PENDING = {"geometry_view.py", "excursion_view.py", "data_library.py", "cad_import.py",
           "compare_dialog.py", "monitor.py", "spectrum.py", "viewport3d.py",
           "sweep_dialog.py", "moderation_dialog.py", "depletion_dialog.py",
           "decay_dialog.py"}
HEX = re.compile(r"""["'][^"']*#[0-9a-fA-F]{3,8}\b""")
NAMED = re.compile(
    r"""setBackground\(\s*["']\w+["']\)|Qt\.(white|black|red|green|blue|gray|darkGray|lightGray)\b""")


def test_no_colour_literals_outside_theme():
    bad = [f"{p.name}:{n}" for p in sorted(GUI.glob("*.py"))
           if p.name not in ALLOWED | PENDING
           for n, line in enumerate(p.read_text().splitlines(), 1)
           if not line.lstrip().startswith("#") and (HEX.search(line) or NAMED.search(line))]
    assert not bad, bad
