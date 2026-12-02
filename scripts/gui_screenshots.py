"""Off-screen screenshots of the NBEAST window and dialogs in a chosen theme.

    python scripts/gui_screenshots.py --theme dark --out /tmp/shots

Runs no simulation, uses a throwaway project directory, and redirects QSettings to a
temporary folder so it never touches your real preferences. Used for the docs and to
eyeball a theme change across every surface at once.
"""

from __future__ import annotations

import argparse
import os
import sys
import tempfile
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--theme", choices=("dark", "light"), default="dark")
    parser.add_argument("--out", required=True, type=Path)
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)

    from PySide6.QtCore import QSettings
    from PySide6.QtWidgets import QApplication, QTabWidget

    scratch = Path(tempfile.mkdtemp(prefix="nbeast-shots-"))
    QSettings.setDefaultFormat(QSettings.IniFormat)
    QSettings.setPath(QSettings.IniFormat, QSettings.UserScope, str(scratch / "settings"))

    from nbeast.gui import theme
    from nbeast.gui.main_window import MainWindow

    app = QApplication.instance() or QApplication(sys.argv[:1])
    theme.apply(app, args.theme)

    win = MainWindow(run_root=scratch / "runs", project_dir=scratch / "project")
    win.set_template("Pin cell")
    win.resize(1440, 900)
    win.show()

    failures: list[str] = []

    def shoot(widget, name: str) -> None:
        app.processEvents()
        if not widget.grab().save(str(args.out / f"{name}.png")):
            failures.append(f"{name}: could not save")

    def attempt(name: str, build, tab: int | None = None) -> None:
        """Build a dialog, shoot it, close it; a failure is reported, not fatal."""
        try:
            dialog = build()
            if tab is not None:
                dialog.findChild(QTabWidget).setCurrentIndex(tab)
            dialog.show()
            shoot(dialog, name)
            dialog.close()
        except Exception as exc:  # noqa: BLE001 — report every surface that can't render
            failures.append(f"{name}: {type(exc).__name__}: {exc}")

    shoot(win, "shell")
    for index, name in ((1, "convergence"), (3, "spectrum")):
        win.tabs.setCurrentIndex(index)
        shoot(win, name)
    win.tabs.setCurrentIndex(0)
    win._add_study("sweep")
    shoot(win, "studies")

    from nbeast.gui.data_library import DataLibraryDialog
    from nbeast.gui.decay_dialog import DecayDialog
    from nbeast.gui.depletion_dialog import DepletionDialog
    from nbeast.gui.mgxs_dialog import MgxsDialog
    from nbeast.gui.moderation_dialog import ModerationDialog
    from nbeast.gui.poisoning_dialog import PoisoningDialog
    from nbeast.gui.sweep_dialog import SweepDialog
    from nbeast.gui.welcome import WelcomeDialog

    attempt("welcome", lambda: WelcomeDialog(win._recent_projects(), parent=win))
    attempt("data-library", lambda: DataLibraryDialog(
        active_xml=win._cross_sections, starter_xml=win._starter_xml, parent=win))
    attempt("data-library-elements", lambda: DataLibraryDialog(
        active_xml=win._cross_sections, starter_xml=win._starter_xml, parent=win), tab=1)
    for name, cls in (("sweep", SweepDialog), ("moderation", ModerationDialog),
                      ("poisoning", PoisoningDialog), ("mgxs", MgxsDialog),
                      ("depletion", DepletionDialog), ("decay", DecayDialog)):
        attempt(name, lambda cls=cls: cls(win, parent=win))

    win.close()
    for line in failures:
        print("FAILED", line)
    print(f"wrote {len(list(args.out.glob('*.png')))} screenshots to {args.out}")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
