"""Run the transport worker on a *native* OpenMC when the app itself is emulated.

On Apple Silicon the main app env is x86_64 (under Rosetta 2); a native arm64 OpenMC
runs the same transport ~2x faster. When we detect we're emulated AND a native OpenMC
interpreter is present AND a capability probe confirms it actually works, runs are
routed to it. Otherwise this returns ``None`` and the caller uses the current
interpreter — i.e. today's behaviour, unchanged.

Cross-arch safety (this is the historically fragile boundary):
  * The worker is launched **by file path**, never ``-m`` + ``PYTHONPATH`` — the worker
    imports only stdlib + the native env's own openmc/numpy, so no x86 site-packages
    (with x86 compiled extensions) can ever leak into the arm64 process.
  * ``DYLD_LIBRARY_PATH`` / ``DYLD_FALLBACK_LIBRARY_PATH`` / ``PYTHONPATH`` are stripped
    from the native subprocess env — the exact pollution that caused arch-mix crashes.
  * The data crossing the boundary is arch-neutral: model.xml in, HDF5 statepoint out,
    JSON events on stderr (all verified byte-identical between the two builds).
  * ``NBEAST_DISABLE_NATIVE=1`` forces the current interpreter (an escape hatch).
"""

from __future__ import annotations

import os
import platform
import subprocess
import sys
from functools import lru_cache
from pathlib import Path

_WORKER = Path(__file__).resolve().parent / "worker.py"


def clean_native_env(base: dict | None = None) -> dict:
    """A subprocess environment safe for a *native-arch* child: strip the loader/module
    paths that would drag x86 libraries into it, and set the mpich OFI provider the
    worker needs on macOS."""
    env = dict(os.environ if base is None else base)
    for key in ("DYLD_LIBRARY_PATH", "DYLD_FALLBACK_LIBRARY_PATH", "PYTHONPATH"):
        env.pop(key, None)
    env["FI_PROVIDER"] = "tcp"
    return env


def running_translated() -> bool:
    """True when this (x86_64) process is running under Rosetta 2 on Apple Silicon."""
    if sys.platform != "darwin" or platform.machine() != "x86_64":
        return False
    try:
        out = subprocess.run(["sysctl", "-n", "sysctl.proc_translated"],
                             capture_output=True, text=True, timeout=5)
        return out.stdout.strip() == "1"
    except Exception:  # noqa: BLE001
        return False


def _candidate_python() -> Path | None:
    override = os.environ.get("NBEAST_NATIVE_PYTHON")
    if override:
        p = Path(override)
        return p if p.exists() else None
    from nbeast.core import cad          # reuse the native arm64 OpenMC env (runs CSG too)

    return cad.dagmc_python()


@lru_cache(maxsize=8)
def _probe(python: str) -> bool:
    """Confirm the candidate is genuinely a native arm64 interpreter with a working
    OpenMC + NumPy. Keyed on ``stdout`` (not the return code): importing openmc.lib
    can emit a benign mpich-finalize abort at exit, so the printed arch is the signal
    that the import actually succeeded."""
    try:
        out = subprocess.run(
            [python, "-c", "import platform, numpy, openmc.lib; print(platform.machine())"],
            capture_output=True, text=True, timeout=120, env=clean_native_env())
    except Exception:  # noqa: BLE001
        return False
    return "arm64" in out.stdout


def native_worker_python() -> str | None:
    """A native-arch Python to run the transport worker, or ``None`` to use the current
    interpreter. ``None`` whenever we're already native, not emulated, disabled, or no
    verified native env exists — so the default path is always today's behaviour."""
    if os.environ.get("NBEAST_DISABLE_NATIVE"):
        return None
    if not running_translated():
        return None
    cand = _candidate_python()
    if cand is None or not _probe(str(cand)):
        return None
    return str(cand)


def worker_script() -> str:
    return str(_WORKER)
