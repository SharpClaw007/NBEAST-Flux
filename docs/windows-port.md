# Windows port: handoff notes

Status: **not started.** This is a plan and a list of known obstacles written on
macOS, without a Windows machine. Nothing here has been compiled or run on Windows
yet. Items marked *(expected)* are predictions from reading code, not observations.

## Goal

A self-contained Windows installer for NBEAST, equivalent to the existing macOS
(arm64) and Linux (x86-64) ones: the user runs one installer, gets a Start Menu
entry, and never sees Python or conda.

## Why this is hard

NBEAST itself is Python + Qt and every other dependency (PySide6, VTK, pyvista,
numpy, scipy, h5py, lxml, matplotlib) already has `win-64` builds on conda-forge.
The single missing piece is **OpenMC**:

- Upstream OpenMC supports Linux and macOS only; its documented answer for Windows
  is WSL or Docker.
- conda-forge has no `win-64` `openmc` package, so the env in `environment.yml`
  cannot be solved on Windows.

So the work is: build OpenMC 0.15.3 for Windows ourselves, package it, and then fix
the Unix assumptions in NBEAST and its installer scripts.

This mirrors what the repo already does for Apple Silicon. Read
`packaging/openmc-arm64/README.md` and `build_openmc_arm64.sh` first: they rebuild
the conda-forge `openmc-feedstock` recipe with a single variant file
(`nodagmc` / `nompi` / Python 3.12) using `rattler-build`, producing a local conda
channel that `constructor` consumes. The Windows build should end up the same shape.

## Target configuration

Same as the base installer on the other platforms:

- OpenMC **0.15.3**, `nodagmc`, `nompi`, OpenMP on
- Python 3.12
- HDF5 from conda-forge (the arm64 variant pins `1.14.6`)
- CAD / DAGMC add-on: **out of scope** (it is macOS-arm64-only today anyway)

## Known obstacles

### 1. Compiling OpenMC's C++ *(expected)*

- **Compiler choice.** Plain MSVC (`cl`) only implements an old OpenMP level by
  default, and OpenMC relies on OpenMP. `clang-cl` (LLVM, MSVC ABI, with LLVM's
  OpenMP runtime) is the likely best fit and is compatible with conda-forge's
  Windows toolchain. MinGW-w64 (MSYS2) is the most forgiving compiler for
  POSIX-flavoured code, but its binaries use a different C++ ABI and its own HDF5,
  which makes it a poor fit for a conda package. Use it only as a diagnostic
  ("is this a code problem or a toolchain problem?").
- **POSIX-only code.** Expect a handful of spots that need a patch or `#ifdef`:
  `unistd.h` includes, `dlopen` / `dlsym` (custom source plugins), signal
  handling, possibly path handling.
- **No Windows build script in the feedstock.** The recipe ships a `build.sh`.
  Check whether `recipe/recipe.yaml` skips Windows; either way a `bld.bat` (or a
  platform branch in the recipe) has to be written.

### 2. `openmc.lib` must work, not just `openmc.exe`

NBEAST does **not** only shell out to the `openmc` executable. The run worker
(`src/nbeast/core/worker.py`) drives the batch loop through `openmc.lib` (ctypes
bindings to the shared library), and depletion and `core/native.py` import it too.
So the shared library is a hard requirement. Two known problems:

- `openmc/lib/__init__.py` hardcodes the library name:

  ```python
  if sys.platform == 'darwin':
      _suffix = 'dylib'
  else:
      _suffix = 'so'
  _filename = importlib.resources.files(__name__) / f'libopenmc.{_suffix}'
  ```

  On Windows this needs a patch to load the `.dll` (and the build must install the
  DLL where that lookup expects it, or the lookup must change).
- **DLL exports.** The bindings read global *data* symbols with
  `c_bool.in_dll(_dll, "DAGMC_ENABLED")` and similar, in addition to calling
  functions. With the MSVC ABI nothing is exported from a DLL unless asked;
  `CMAKE_WINDOWS_EXPORT_ALL_SYMBOLS=ON` is the usual shortcut, but verify that the
  data symbols are reachable from ctypes *(expected trouble spot)*.
- **Dependent DLL lookup.** Python 3.8+ on Windows no longer searches `PATH` for
  a DLL's dependencies. If loading `openmc.dll` fails with a "module not found"
  error although the file exists, the cause is usually `hdf5.dll` etc. not being
  found; `os.add_dll_directory(...)` for the env's `Library\bin` is the fix.

### 3. NBEAST's own Unix assumptions

- **Graceful stop.** `core/runner.py` and `core/depletion.py` cancel a run with
  `proc.terminate()`, and the worker catches `SIGTERM` / `SIGINT`
  (`worker.py:102-103`) to finish the current batch and shut down cleanly. On
  Windows `terminate()` is a hard kill and the handler never runs. Needs a
  Windows-safe stop channel (for example a stop file or a line on stdin, or
  `CREATE_NEW_PROCESS_GROUP` + `CTRL_BREAK_EVENT`).
- **`launch.sh`** (bash, process-group reaping with `kill -TERM -$PGID`): needs a
  Windows equivalent, or the reaping moves into Python.
- **`core/native.py`** calls `sysctl`; it is already guarded by a
  `sys.platform != "darwin"` check, so probably fine. Confirm.
- `FI_PROVIDER=tcp` is an mpich workaround; harmless on a `nompi` build.
- Run the test suite on Windows and expect path / temp-dir / file-locking
  failures (Windows cannot delete or overwrite a file that is still open, which
  matters for HDF5 statepoints).

### 4. Installer

- `packaging/construct.yaml.in` has `installer_type: sh`. Windows needs `exe`.
- `packaging/post_install.sh` is bash and uses `$PREFIX/bin/python`. Windows needs
  a `post_install.bat`; the interpreter is `%PREFIX%\python.exe`.
- The generated `bin/nbeast` launcher becomes a Start Menu shortcut (constructor
  supports this through `menuinst`) that sets `OPENMC_CROSS_SECTIONS` and starts
  `python -m nbeast.gui.app` without a console window (`pythonw.exe`).
- `packaging/build_installer.sh` is bash; it may run under Git Bash, or needs a
  port.
- The cross-section data bundle (HDF5 + relative-path `cross_sections.xml`) is
  platform independent and should carry over unchanged.

## Plan

Do the spike (steps 1 to 3) before touching the installer or the app. It answers
the only real question, which is whether OpenMC 0.15.3 builds and runs correctly
on Windows with a small, maintainable patch set.

### Step 1: compile OpenMC by hand

Work outside `rattler-build` first; the edit / compile loop is much faster.

Prerequisites: Visual Studio Build Tools (for the Windows SDK and linker),
Miniforge, Git.

Starting point, **untested**, adjust as needed:

```bat
conda create -n omc-win -c conda-forge python=3.12 cmake ninja clang lld llvm-openmp hdf5 libpng numpy scipy h5py lxml
conda activate omc-win
git clone --recurse-submodules --branch v0.15.3 https://github.com/openmc-dev/openmc
cd openmc
cmake -S . -B build -G Ninja ^
  -DCMAKE_BUILD_TYPE=Release ^
  -DCMAKE_C_COMPILER=clang-cl -DCMAKE_CXX_COMPILER=clang-cl ^
  -DCMAKE_PREFIX_PATH=%CONDA_PREFIX%\Library ^
  -DCMAKE_INSTALL_PREFIX=%CONDA_PREFIX%\Library ^
  -DCMAKE_WINDOWS_EXPORT_ALL_SYMBOLS=ON ^
  -DOPENMC_USE_OPENMP=ON -DOPENMC_USE_MPI=OFF -DOPENMC_USE_DAGMC=OFF ^
  -DOPENMC_BUILD_TESTS=OFF
cmake --build build
```

Run it from a "x64 Native Tools" prompt so the SDK is on the path. Keep every
source change as a separate commit on a branch of the OpenMC clone so the patches
can be exported with `git format-patch` later.

Done when: `openmc.exe` and the OpenMC DLL both link.

### Step 2: run Godiva with the executable

Install the Python package from the same checkout (`pip install .`), point
`OPENMC_CROSS_SECTIONS` at the NBEAST data directory, and run the existing smoke
script, which builds Godiva and checks k-eff:

```bat
pip install -e path\to\NBEAST-flux
python path\to\NBEAST-flux\scripts\installer_smoke.py
```

Done when: it prints `Godiva k_eff = ... OK` (0.9 < k < 1.1). For a stricter
check, compare k-eff against the macOS / Linux value for the same seed; it should
agree within statistical uncertainty.

### Step 3: make `openmc.lib` load

Patch the suffix logic in `openmc/lib/__init__.py`, sort out DLL placement and
dependent-DLL lookup, then:

```bat
python -c "import openmc.lib; print('ok')"
```

Then run a real NBEAST run through `nbeast.core.worker` (start a short
eigenvalue run from the GUI or the runner tests).

Done when: a run started from NBEAST completes and reports k-eff.

**Go / no-go.** If steps 1 to 3 need more than a small set of contained patches
(rough guide: under ten, each understandable in isolation), stop and reconsider:
the cost recurs on every OpenMC upgrade. The fallback for Windows users is WSL.

### Step 4: package it

Create `packaging/openmc-win64/` modelled on `packaging/openmc-arm64/`:

- a variant file for `win-64`, `nodagmc`, `nompi`, Python 3.12
- a build script that clones the feedstock at a pinned SHA, adds `bld.bat` and
  the patches from steps 1 to 3, and runs `rattler-build` with
  `--target-platform win-64`
- a README recording what was patched and why

Done when: `openmc-0.15.3-nodagmc_nompi_*.conda` for `win-64` installs into a
clean env and step 2's smoke script passes there.

### Step 5: port NBEAST's Unix bits

The items in "NBEAST's own Unix assumptions" above. Graceful stop is the one that
needs design; the rest is mechanical. Get the test suite passing on Windows.

### Step 6: installer

`installer_type: exe`, `post_install.bat`, Start Menu shortcut, and a Windows
path through `build_installer.sh`. Verify on a clean Windows machine or VM with
no conda installed: install, launch from the Start Menu, run Godiva.

### Step 7: CI and docs

- Add a `windows-latest` job to `.github/workflows/release.yml` next to the
  linux-64 and osx-arm64 installer jobs, plus a Windows test job in `ci.yml`.
- Update the README platform badge, install table, and the "No Windows build"
  limitation.
- Long term, upstream the patches to OpenMC and a `win-64` build to the
  conda-forge feedstock so this stops being a private fork.

## Reference: files to read first

| File | Why |
| --- | --- |
| `packaging/openmc-arm64/README.md`, `build_openmc_arm64.sh`, `variant.yaml` | The pattern to copy |
| `packaging/construct.yaml.in`, `post_install.sh`, `build_installer.sh` | Installer pieces to port |
| `packaging/RELEASE.md` | Release process |
| `.github/workflows/release.yml` | Where the Windows job goes |
| `src/nbeast/core/worker.py`, `runner.py`, `depletion.py`, `native.py` | `openmc.lib` use and process control |
| `scripts/installer_smoke.py` | The Godiva smoke test |
| `launch.sh` | Dev launcher to port |

## Findings log

Record what actually happens on Windows here (compiler used, each patch and the
error it fixed, k-eff results), so the predictions above get replaced by facts.

- *(empty)*
