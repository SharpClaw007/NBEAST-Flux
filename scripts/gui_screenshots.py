"""Off-screen screenshots of the NBEAST window and dialogs in a chosen theme.

    python scripts/gui_screenshots.py --theme dark --mode guided --out /tmp/shots

``--mode guided`` (the default) shoots ``guided-<step>.png`` for the guided steps (the
Analyze step as ``guided-analyze`` and ``guided-analyze-sweep``), then the dialogs. The Results step needs a result: pass ``--statepoint PATH`` (a finished
run of the Pin cell template) to shoot it; without one it is reported as skipped.
``--mode expert`` shoots the expert shell, its views and the dialogs.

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
    parser.add_argument("--mode", choices=("guided", "expert"), default="guided")
    parser.add_argument("--statepoint", type=Path, default=None,
                        help="a Pin cell statepoint.h5, to shoot the guided Results step")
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

    win = MainWindow(run_root=scratch / "runs", project_dir=scratch / "project",
                     mode=args.mode)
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

    skipped: list[str] = []
    if args.mode == "guided":
        for step in ("template", "materials", "geometry", "settings", "run"):
            win.guided.go_to(step)
            shoot(win, f"guided-{step}")
        if args.statepoint is None:
            skipped.append("guided-results: no --statepoint given")
        else:
            win._load_results(str(args.statepoint))
            win._set_freshness("saved")       # honest badge: not the current config
            win.guided.refresh()
            if win.guided.go_to("results"):
                if app.platformName() == "offscreen":
                    # The field maps are VTK, which cannot draw off-screen; show the
                    # (pyqtgraph) spectrum instead of a "headless" placeholder.
                    win.guided.pages["results"].select("spectrum")
                shoot(win, "guided-results")
            else:
                failures.append("guided-results: the Results step did not open")
        # The Analyze step: the gallery with one saved sweep that has a result, then
        # that study open. Seeded through the study store, so no transport runs.
        try:
            from nbeast.core.studies import StudyResult

            win._add_study("sweep")
            sid = [c.study_id for c in win.studies.configs() if c.kind == "sweep"][-1]
            pitch = win.doc.current_params["pitch"]
            config = win.studies.get(sid)
            config.params = {"parameter": "pitch", "lo": round(pitch * 0.8, 4),
                             "hi": round(pitch * 1.2, 4), "points": 5}
            win.studies.update(config)
            ks = (1.312, 1.351, 1.384, 1.409, 1.427)
            points = [(round(pitch * f, 4), k, 0.0009) for f, k in
                      zip((0.8, 0.9, 1.0, 1.1, 1.2), ks)]
            win.studies.set_result(sid, StudyResult(
                ok=True, summary="5 points swept over Pitch", points=points,
                data={"parameter": "pitch", "mode": "sweep",
                      "model_signature": win._current_signature()},
                created_utc="2026-12-03T12:00:00Z"))
            win._refresh_studies()
            page = win.guided.pages["analyze"]
            if not win.guided.go_to("analyze"):
                raise RuntimeError("the Analyze step did not open")
            page.close_study()
            page.refresh()
            shoot(win, "guided-analyze")
            if not page.open_study(sid):
                raise RuntimeError("the sweep study did not open")
            shoot(win, "guided-analyze-sweep")
            page.close_study()
        except Exception as exc:  # noqa: BLE001
            failures.append(f"guided-analyze: {type(exc).__name__}: {exc}")
        win.guided.go_to("template")
    else:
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
    for line in skipped:
        print("SKIPPED", line)
    for line in failures:
        print("FAILED", line)
    print(f"wrote {len(list(args.out.glob('*.png')))} screenshots to {args.out}")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
