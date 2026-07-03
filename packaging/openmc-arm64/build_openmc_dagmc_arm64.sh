#!/usr/bin/env bash
# Build a NATIVE osx-arm64 OpenMC with DAGMC enabled (Phase 6, Stage C).
#
# Same feedstock recipe as the nodagmc build, but the dagmc variant: links the
# Stage B arm64 DAGMC (from a local channel) + conda-forge arm64 MOAB and compiles
# -DOPENMC_USE_DAGMC=ON, so OpenMC can run .h5m CAD geometry natively on Apple
# Silicon. Output is a local conda channel (separate from the nodagmc build).
#
# Requires: rattler-build, and the Stage B DAGMC channel. Run on Apple Silicon.
# Usage: ./build_openmc_dagmc_arm64.sh [dagmc_channel] [workdir] [outdir]
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
DAGMC_CHANNEL="${1:-/tmp/dagmc-arm64-build}"
WORK="${2:-/tmp/openmc-feedstock}"
OUT="${3:-/tmp/openmc-dagmc-arm64-build}"
# Portable conda bin + pinned feedstock (both env-overridable).
CONDA_BIN="${CONDA_BIN:-${CONDA_PREFIX:-$HOME/miniforge3}/bin}"
FEEDSTOCK_REF="${FEEDSTOCK_REF:-}"

echo ">>> [1/4] Fetch conda-forge openmc-feedstock recipe (${FEEDSTOCK_REF:-HEAD})"
rm -rf "$WORK"
if [ -n "$FEEDSTOCK_REF" ]; then
  git clone https://github.com/conda-forge/openmc-feedstock "$WORK"
  git -C "$WORK" checkout --quiet "$FEEDSTOCK_REF"
else
  git clone --depth 1 https://github.com/conda-forge/openmc-feedstock "$WORK"
fi
FEEDSTOCK_SHA="$(git -C "$WORK" rev-parse HEAD)"
echo ">>> feedstock commit: $FEEDSTOCK_SHA"

echo ">>> [2/4] Install our single arm64 dagmc/nompi variant"
cp "$HERE/variant-dagmc.yaml" "$WORK/.ci_support/osx_arm64_dagmc_nompi_py312.yaml"

echo ">>> [3/4] Patch build.sh: ignore Homebrew prefix (Apple Silicon CMake leak)"
if ! grep -q CMAKE_IGNORE_PREFIX_PATH "$WORK/recipe/build.sh"; then
  sed -i '' \
    's#export CONFIGURE_ARGS=""#export CONFIGURE_ARGS="-DCMAKE_IGNORE_PREFIX_PATH=/opt/homebrew"#' \
    "$WORK/recipe/build.sh"
fi

# A custom build chain needs its own gates: run the feedstock's package tests by default.
# RUN_PACKAGE_TESTS=0 restores `--test skip` (the best-effort CI path — see release.yml).
TEST_ARGS=()
[ "${RUN_PACKAGE_TESTS:-1}" = "0" ] && TEST_ARGS=(--test skip)

echo ">>> [4/4] Build (native arm64, DAGMC enabled) using DAGMC channel: $DAGMC_CHANNEL"
# Scrub Homebrew + put the conda toolchain (incl. rattler-build) on PATH.
env -u HOMEBREW_PREFIX -u HOMEBREW_CELLAR -u HOMEBREW_REPOSITORY \
    -u LIBRARY_PATH -u LDFLAGS -u CPPFLAGS -u CFLAGS -u CXXFLAGS \
    -u CMAKE_PREFIX_PATH -u PKG_CONFIG_PATH -u CPATH \
    PATH="$CONDA_BIN:/usr/bin:/bin:/usr/sbin:/sbin" \
    rattler-build build \
      -r "$WORK/recipe/recipe.yaml" \
      -m "$WORK/.ci_support/osx_arm64_dagmc_nompi_py312.yaml" \
      --target-platform osx-arm64 \
      --ignore-recipe-variants \
      ${TEST_ARGS[@]+"${TEST_ARGS[@]}"} \
      -c "$DAGMC_CHANNEL" \
      -c conda-forge \
      --output-dir "$OUT"

mkdir -p "$OUT"
printf 'openmc-feedstock %s\nbuilt %s\n' "$FEEDSTOCK_SHA" "$(date -u +%FT%TZ)" > "$OUT/FEEDSTOCK_SHA.txt"
echo ">>> Built channel at: $OUT (feedstock $FEEDSTOCK_SHA)"
find "$OUT" -name 'openmc-*dagmc*.conda'
