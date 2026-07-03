#!/usr/bin/env python
"""Post-install smoke test: prove a freshly-installed prefix can actually run.

Run with the *installed* interpreter and the installer's bundled data, e.g.:
    OPENMC_CROSS_SECTIONS=$PREFIX/share/nbeast/data/cross_sections.xml \
        $PREFIX/bin/python scripts/installer_smoke.py

Builds the bundled Godiva benchmark and runs a short criticality calc; asserts the
package imports, OpenMC is wired up, the bundled cross sections resolve, and k_eff comes
out near 1.0. Automates the manual step in packaging/RELEASE.md. Exits non-zero on any
failure so a release CI job fails on a broken installer."""

from __future__ import annotations

import sys


def main() -> int:
    import openmc

    import nbeast
    from nbeast.core import benchmarks

    print(f"nbeast {nbeast.__version__} · openmc {openmc.__version__}")
    model = benchmarks.godiva(batches=40, particles=1200, inactive=10, seed=1)
    with openmc.StatePoint(model.run(output=False)) as sp:
        k = float(sp.keff.nominal_value)
    ok = 0.9 < k < 1.1
    print(f"installer smoke: Godiva k_eff = {k:.4f} — {'OK' if ok else 'FAIL'}")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
