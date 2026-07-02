"""Native-arch OpenMC routing: fail-closed discovery + a hardened subprocess env, so
an emulated (Rosetta) app runs transport ~2x faster without cross-arch pollution."""

import os
import sys

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from nbeast.core import native  # noqa: E402


def test_clean_env_strips_arch_hazards_keeps_rest():
    base = {"DYLD_LIBRARY_PATH": "/x", "DYLD_FALLBACK_LIBRARY_PATH": "/y",
            "PYTHONPATH": "/z", "OPENMC_CROSS_SECTIONS": "/xs.xml", "OTHER": "keep"}
    env = native.clean_native_env(base)
    assert "DYLD_LIBRARY_PATH" not in env and "DYLD_FALLBACK_LIBRARY_PATH" not in env
    assert "PYTHONPATH" not in env                      # never leak x86 module paths
    assert env["FI_PROVIDER"] == "tcp"                  # mpich OFI provider for macOS
    assert env["OTHER"] == "keep" and env["OPENMC_CROSS_SECTIONS"] == "/xs.xml"


def test_worker_script_is_the_worker_file():
    assert native.worker_script().endswith("worker.py")
    assert os.path.exists(native.worker_script())


def test_disable_env_forces_current_interpreter(monkeypatch):
    monkeypatch.setenv("NBEAST_DISABLE_NATIVE", "1")
    assert native.native_worker_python() is None


def test_not_translated_returns_none(monkeypatch):
    monkeypatch.delenv("NBEAST_DISABLE_NATIVE", raising=False)
    monkeypatch.setattr(native, "running_translated", lambda: False)
    assert native.native_worker_python() is None         # native/genuine-x86: no reroute


def test_missing_native_env_returns_none(monkeypatch):
    monkeypatch.delenv("NBEAST_DISABLE_NATIVE", raising=False)
    monkeypatch.setattr(native, "running_translated", lambda: True)
    monkeypatch.setattr(native, "_candidate_python", lambda: None)
    assert native.native_worker_python() is None


def test_unprobeable_candidate_returns_none(monkeypatch):
    from pathlib import Path

    monkeypatch.delenv("NBEAST_DISABLE_NATIVE", raising=False)
    monkeypatch.setattr(native, "running_translated", lambda: True)
    monkeypatch.setattr(native, "_candidate_python", lambda: Path("/some/py"))
    monkeypatch.setattr(native, "_probe", lambda p: False)    # probe says "not usable"
    assert native.native_worker_python() is None


def test_running_translated_is_bool():
    assert isinstance(native.running_translated(), bool)


# ---- runner integration: correct command + env, per routing decision -------
def _fake_model():
    import openmc

    m = openmc.Material(); m.add_nuclide("U235", 1.0); m.set_density("g/cm3", 18.7)
    sph = openmc.Sphere(r=8.7, boundary_type="vacuum")
    s = openmc.Settings(); s.run_mode = "eigenvalue"; s.batches = 5; s.particles = 100
    return openmc.Model(openmc.Geometry([openmc.Cell(fill=m, region=-sph)]),
                        openmc.Materials([m]), s)


def _capture_spawn(monkeypatch):
    """Intercept Runner._spawn so no OpenMC actually launches; return the recorder."""
    from nbeast.core import runner

    captured = {}

    class _FakeProc:
        stderr = iter(())
        def wait(self):
            return 0

    def fake_spawn(self, cmd, env):
        captured["cmd"], captured["env"] = cmd, dict(env)
        return _FakeProc()

    monkeypatch.setattr(runner.Runner, "_spawn", fake_spawn)
    return captured


def test_runner_uses_native_command_and_clean_env(monkeypatch, tmp_path):
    from nbeast.core import native as nat
    from nbeast.core import runner

    monkeypatch.setattr(nat, "native_worker_python", lambda: "/opt/arm64/python")
    monkeypatch.setenv("DYLD_LIBRARY_PATH", "/x86/libs")
    cap = _capture_spawn(monkeypatch)

    res = runner.Runner(cross_sections="/xs.xml").run(_fake_model(), tmp_path)
    assert res.engine == "native-arm64"
    assert cap["cmd"][0] == "/opt/arm64/python"
    assert cap["cmd"][1].endswith("worker.py")            # by file path, not -m
    assert "-m" not in cap["cmd"]
    assert "DYLD_LIBRARY_PATH" not in cap["env"]          # x86 loader path stripped
    assert cap["env"]["OPENMC_CROSS_SECTIONS"] == "/xs.xml"


def test_runner_uses_current_interpreter_when_not_native(monkeypatch, tmp_path):
    from nbeast.core import native as nat
    from nbeast.core import runner

    monkeypatch.setattr(nat, "native_worker_python", lambda: None)
    cap = _capture_spawn(monkeypatch)

    res = runner.Runner().run(_fake_model(), tmp_path)
    assert res.engine is None
    assert cap["cmd"] == [sys.executable, "-m", "nbeast.core.worker", str(tmp_path), "5"]


def test_runner_falls_back_when_native_launch_fails(monkeypatch, tmp_path):
    from nbeast.core import native as nat
    from nbeast.core import runner

    monkeypatch.setattr(nat, "native_worker_python", lambda: "/gone/python")
    calls = []

    class _FakeProc:
        stderr = iter(())
        def wait(self):
            return 0

    def flaky_spawn(self, cmd, env):
        calls.append(cmd)
        if cmd[0] == "/gone/python":
            raise FileNotFoundError("no such interpreter")
        return _FakeProc()

    monkeypatch.setattr(runner.Runner, "_spawn", flaky_spawn)
    res = runner.Runner().run(_fake_model(), tmp_path)
    assert res.engine is None                             # fell back cleanly
    assert calls[0][0] == "/gone/python" and calls[1][0] == sys.executable


def test_provenance_records_engine():
    from nbeast.core import provenance

    meta = provenance.capture(template="Godiva", engine="native-arm64")
    assert meta.engine == "native-arm64"
    assert any("native arm64 OpenMC" in ln for ln in meta.summary_lines())
    assert provenance.capture(template="Godiva").engine is None   # default unchanged
