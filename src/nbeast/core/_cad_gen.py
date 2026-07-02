"""CAD-env worker (Phase 6, Stage E). Executed by the cad-arm64 env's Python, NOT
imported in the nbeast env. Reads a JSON job on stdin, prints a RESULT: line.

  inspect   : count the solids in a STEP/STL file (+ its extent)
  tessellate: export each solid to an STL for the 3-D preview
  generate  : build a watertight DAGMC .h5m with per-solid material tags

STEP files go through cadquery + cad_to_dagmc (B-rep meshing). STL files are already
triangulated surfaces — exactly what DAGMC consumes — so they skip meshing entirely:
trimesh splits the file into connected-component solids and cad_to_dagmc.vertices_to_h5m
writes those triangles straight to the .h5m (no remeshing, exact geometry preserved).
"""

import json
import os
import sys


def _is_stl(path) -> bool:
    return str(path).lower().endswith(".stl")


def _stl_solids(path):
    """The STL's connected-component solids, in a stable order (sorted by centroid so
    inspect / tessellate / generate all agree on which solid is which)."""
    import trimesh

    mesh = trimesh.load(path, force="mesh")          # concatenate any multi-body STL
    parts = list(mesh.split(only_watertight=False)) or [mesh]
    return sorted(parts, key=lambda p: tuple(round(c, 6) for c in p.centroid))


def main() -> None:
    job = json.load(sys.stdin)
    mode = job["mode"]
    path = job.get("path", job.get("step"))          # "step" kept for back-compat

    if mode == "inspect":
        if _is_stl(path):
            import numpy as np

            parts = _stl_solids(path)
            allv = np.vstack([p.vertices for p in parts]) if parts else np.zeros((0, 3))
            extent = float((allv.max(0) - allv.min(0)).max()) if len(allv) else None
            print("RESULT:" + json.dumps({"n_solids": len(parts), "extent": extent}))
            return
        import cadquery as cq

        result = cq.importers.importStep(path)
        solids = result.solids().vals()
        extent = None
        try:
            bb = cq.Compound.makeCompound(solids).BoundingBox()
            extent = max(bb.xlen, bb.ylen, bb.zlen)
        except Exception:  # noqa: BLE001 — bbox is a best-effort convenience
            pass
        print("RESULT:" + json.dumps({"n_solids": len(solids), "extent": extent}))

    elif mode == "tessellate":
        stls = []
        if _is_stl(path):
            for i, part in enumerate(_stl_solids(path)):   # already faceted — just split
                out = os.path.join(job["out_dir"], f"solid_{i}.stl")
                part.export(out)
                stls.append(out)
        else:
            import cadquery as cq

            result = cq.importers.importStep(path)
            for i, solid in enumerate(result.solids().vals()):
                out = os.path.join(job["out_dir"], f"solid_{i}.stl")
                cq.exporters.export(cq.Workplane(obj=solid), out, exportType="STL")
                stls.append(out)
        print("RESULT:" + json.dumps({"stls": stls}))

    elif mode == "generate":
        if _is_stl(path):
            from cad_to_dagmc import vertices_to_h5m

            vertices, triangles_by_solid = [], {}
            for i, part in enumerate(_stl_solids(path)):
                offset = len(vertices)
                vertices.extend(tuple(map(float, v)) for v in part.vertices)
                triangles_by_solid[i] = {
                    0: [[int(idx) + offset for idx in face] for face in part.faces]}
            vertices_to_h5m(
                vertices=vertices,
                triangles_by_solid_by_face=triangles_by_solid,
                material_tags=list(job["material_tags"]),
                h5m_filename=job["out"],
            )
        else:
            from cad_to_dagmc import CadToDagmc

            c = CadToDagmc()
            c.add_stp_file(path, material_tags=job["material_tags"])
            c.export_dagmc_h5m_file(
                filename=job["out"],
                max_mesh_size=job["max_mesh_size"],
                min_mesh_size=job["min_mesh_size"],
            )
        print("RESULT:" + json.dumps({"h5m": job["out"]}))

    else:
        raise SystemExit(f"unknown mode: {mode}")


if __name__ == "__main__":
    main()
