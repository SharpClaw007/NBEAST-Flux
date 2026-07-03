"""Phase 0 / Spike A deliverable: build a curated cross-section library.

Prototype for the v1 data pipeline. Findings baked in from Phase 0:
  * openmc_data_downloader pulls individual nuclide HDF5 files, which is exactly
    the curated-subset mechanism we want (full ENDF/B-VIII.0 is multi-GB).
  * Its ENDF/B-VIII.0 S(a,b) asset URLs are dead (404). S(a,b) is recovered from
    ENDF/B-7.1 instead (fine for a teaching tool; thermal scattering kernels are
    nearly identical between the two for c_H_in_H2O).
  * Enrichment expansion needs U234/U235/U236/U238 — enumerate nuclides
    explicitly rather than relying on whole-element ('-e') expansion.
  * The downloader rewrites cross_sections.xml per call, so we ignore its XML and
    build a single unified one from every .h5 in the data dir via DataLibrary.

Result for the pin-cell set: ~390 MB, well under the <1 GB v1 budget.

Usage:
    python spikes/fetch_data.py [dest_dir]
"""

import pathlib
import subprocess
import sys
import tempfile
import time

from openmc.data import DataLibrary

# Curated nuclide set for the pin-cell / criticality spike. Expand for v1.
NEUTRON_NUCLIDES = [
    "U234", "U235", "U236", "U238",  # enrichment expansion
    "O16", "O17", "O18",             # all natural O isotopes — UO2/water need_data on O18 otherwise
    "H1", "H2",
    "Zr90", "Zr91", "Zr92", "Zr94", "Zr96",
]
SAB_TABLES = ["c_H_in_H2O"]

# Extended set for the scheduled full-data validation job: the nuclides the published
# ICSBEP/Mosteller anchors need beyond the bundled starter (Jezebel Pu-Ga, LCT-001 6061-Al
# clad trace elements, Mosteller borated moderator). Kept broad enough that the element
# expansions used by those models resolve.
EXTENDED_NUCLIDES = [
    "Pu239", "Pu240", "Pu241", "Pu242", "Ga69", "Ga71",              # Jezebel
    "Al27", "Cr50", "Cr52", "Cr53", "Cr54", "Fe54", "Fe56", "Fe57", "Fe58",
    "Mn55", "Cu63", "Cu65", "Mg24", "Mg25", "Mg26", "Ti46", "Ti47", "Ti48",
    "Ti49", "Ti50", "Zn64", "Zn66", "Zn67", "Zn68", "Zn70", "Si28", "Si29", "Si30",
    "B10", "B11",                                                    # Mosteller borated water
]

NEUTRON_LIB = "ENDFB-8.0-NNDC"
SAB_LIB = "ENDFB-7.1-NNDC"  # 8.0 sab assets are 404; 7.1 works


def _dl(*args: str) -> None:
    # The per-nuclide download host is flaky (404s, connection resets); retry with
    # backoff. --no-overwrite means each retry resumes where the last left off.
    last: Exception | None = None
    for attempt in range(5):
        try:
            subprocess.run(["openmc_data_downloader", *args], check=True)
            return
        except subprocess.CalledProcessError as exc:
            last = exc
            time.sleep(5 * (attempt + 1))
    raise RuntimeError(f"data download failed after 5 attempts: {last}")


def build(dest: pathlib.Path, extended: bool = False) -> pathlib.Path:
    dest.mkdir(parents=True, exist_ok=True)

    nuclides = NEUTRON_NUCLIDES + (EXTENDED_NUCLIDES if extended else [])
    # Neutron data straight into dest.
    _dl("-l", NEUTRON_LIB, "-i", *nuclides, "-d", str(dest), "--no-overwrite")

    # S(a,b) into a temp dir, then copy the .h5 into dest.
    with tempfile.TemporaryDirectory() as tmp:
        _dl("-l", SAB_LIB, "-s", *SAB_TABLES, "-d", tmp)
        for h5 in pathlib.Path(tmp).glob("*.h5"):
            (dest / h5.name).write_bytes(h5.read_bytes())

    # One unified cross_sections.xml from every .h5 present.
    lib = DataLibrary()
    for h5 in sorted(dest.glob("*.h5")):
        lib.register_file(str(h5))
    xml = dest / "cross_sections.xml"
    lib.export_to_xml(str(xml))

    # Ship the data attribution/terms alongside the library.
    notice = pathlib.Path(__file__).resolve().parent.parent / "packaging" / "DATA_NOTICE"
    if notice.exists():
        (dest / "NOTICE").write_text(notice.read_text())

    print(f"Wrote {xml} with {len(lib.libraries)} entries")
    return xml


if __name__ == "__main__":
    argv = [a for a in sys.argv[1:] if a != "--extended"]
    extended = "--extended" in sys.argv[1:]
    dest = pathlib.Path(argv[0] if argv else "data").resolve()
    build(dest, extended=extended)
