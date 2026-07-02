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


def _load_mesh(path):
    import trimesh

    return trimesh.load(path, force="mesh")          # concatenate any multi-body STL


def _whole_watertight(path) -> bool:
    """Watertightness of the file as a whole — the reliable signal (a per-submesh check
    from ``split`` misreports, and ``split`` also silently fills holes)."""
    return bool(_load_mesh(path).is_watertight)


def _stl_solids(path):
    """The STL's connected-component solids, PRESERVING the file's own triangles (no
    silent hole-filling), in a stable centroid order so inspect / tessellate / generate
    all agree on which solid is which."""
    import numpy as np
    import trimesh

    whole = _load_mesh(path)
    if len(whole.faces) <= 1:
        parts = [whole]
    else:
        labels = trimesh.graph.connected_component_labels(
            whole.face_adjacency, node_count=len(whole.faces))
        parts = [whole.submesh([np.where(labels == lbl)[0]], append=True, repair=False)
                 for lbl in sorted(set(labels))]
    return sorted(parts, key=lambda p: tuple(round(c, 6) for c in p.centroid))


def _repair_mesh(mesh):
    """Best-effort watertight repair: weld coincident vertices, drop duplicate/degenerate
    faces, fill holes, make normals consistent + outward. Each step is defensive so one
    failure doesn't abort the rest."""
    import trimesh

    m = mesh.copy()
    for op in (
        m.merge_vertices,                                    # STL splits shared edges
        lambda: m.update_faces(m.unique_faces()),
        lambda: m.update_faces(m.nondegenerate_faces()),
        m.remove_unreferenced_vertices,
        lambda: trimesh.repair.fill_holes(m),
        lambda: trimesh.repair.fix_normals(m),
    ):
        try:
            op()
        except Exception:  # noqa: BLE001 — repair is best-effort; keep going
            pass
    return m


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
            print("RESULT:" + json.dumps({
                "n_solids": len(parts), "extent": extent,
                "watertight": _whole_watertight(path)}))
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

    elif mode == "repair":
        # Repair the whole mesh (preserving the real geometry, holes and all), then
        # report the honest post-repair watertightness by reloading the output.
        fixed = _repair_mesh(_load_mesh(path))
        fixed.export(job["out"])
        print("RESULT:" + json.dumps({
            "path": job["out"], "watertight": _whole_watertight(job["out"])}))

    else:
        raise SystemExit(f"unknown mode: {mode}")


if __name__ == "__main__":
    main()
