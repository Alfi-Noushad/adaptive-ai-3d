import json
from pathlib import Path

import numpy as np
import trimesh

from mesh.repair.self_healing import repair_mesh
from mesh.utils.storage import STORAGE_ROOT


DEFAULT_MIN_WALL_MM = 1.0


def _edge_counts(mesh: trimesh.Trimesh) -> tuple[int, int]:
    edges = np.sort(mesh.edges, axis=1)
    _, counts = np.unique(edges, axis=0, return_counts=True)
    return int(np.sum(counts == 1)), int(np.sum(counts > 2))


def _wall_thickness(mesh: trimesh.Trimesh, sample_count: int = 256) -> dict:
    if not mesh.is_watertight or len(mesh.faces) == 0:
        return {
            "minimum_mm": None,
            "average_mm": None,
            "percentile_95_mm": None,
            "samples": 0,
            "measured": False,
            "method": "inward ray sampling",
        }

    face_centroids = np.asarray(mesh.triangles_center)
    face_normals = np.asarray(mesh.face_normals)
    finite = np.isfinite(face_centroids).all(axis=1) & np.isfinite(face_normals).all(axis=1)
    face_centroids = face_centroids[finite]
    face_normals = face_normals[finite]
    normal_lengths = np.linalg.norm(face_normals, axis=1)
    valid = normal_lengths > 1e-12
    face_centroids = face_centroids[valid]
    face_normals = face_normals[valid] / normal_lengths[valid, None]

    if len(face_centroids) == 0:
        return {
            "minimum_mm": None,
            "average_mm": None,
            "percentile_95_mm": None,
            "samples": 0,
            "measured": False,
            "method": "inward ray sampling",
        }

    rng = np.random.default_rng(2024)
    count = min(sample_count, len(face_centroids))
    indices = rng.choice(len(face_centroids), size=count, replace=False)
    origins = face_centroids[indices] - face_normals[indices] * 1e-6
    directions = -face_normals[indices]

    triangles = np.asarray(mesh.triangles)
    v0 = triangles[:, 0]
    edge1 = triangles[:, 1] - v0
    edge2 = triangles[:, 2] - v0

    distances = []
    epsilon = 1e-8
    for origin, direction in zip(origins, directions):
        pvec = np.cross(direction, edge2)
        determinant = np.sum(edge1 * pvec, axis=1)
        valid = np.abs(determinant) > epsilon

        if not np.any(valid):
            continue

        inverse_determinant = np.zeros(len(triangles), dtype=np.float64)
        inverse_determinant[valid] = 1.0 / determinant[valid]
        tvec = origin - v0
        u = np.sum(tvec * pvec, axis=1) * inverse_determinant
        qvec = np.cross(tvec, edge1)
        v = np.sum(direction * qvec, axis=1) * inverse_determinant
        t = np.sum(edge2 * qvec, axis=1) * inverse_determinant

        hits = valid & (u >= 0.0) & (v >= 0.0) & (u + v <= 1.0)
        hits &= (t > 1e-6)
        if np.any(hits):
            distances.append(float(np.min(t[hits])))

    distances = np.asarray(distances, dtype=np.float64)

    if len(distances) == 0:
        return {
            "minimum_mm": None,
            "average_mm": None,
            "percentile_95_mm": None,
            "samples": 0,
            "measured": False,
            "method": "inward ray sampling",
        }

    return {
        "minimum_mm": round(float(np.min(distances)), 6),
        "average_mm": round(float(np.mean(distances)), 6),
        "percentile_95_mm": round(float(np.percentile(distances, 95)), 6),
        "samples": int(len(distances)),
        "measured": True,
        "method": "inward ray sampling",
    }


def analyze_printability(
    mesh_path: str,
    min_wall_mm: float = DEFAULT_MIN_WALL_MM,
) -> dict:
    source = Path(mesh_path)
    mesh = trimesh.load(source, force="mesh", process=False)
    source = source.resolve()

    before_boundary, before_non_manifold = _edge_counts(mesh)
    source_watertight = bool(mesh.is_watertight)

    repair_output = source.with_name(f"{source.stem}_printable.stl")
    repair_result = repair_mesh(str(source), str(repair_output))
    printable_mesh = trimesh.load(repair_output, force="mesh", process=False)
    printable_mesh.merge_vertices()

    boundary_edges, non_manifold_edges = _edge_counts(printable_mesh)
    watertight = bool(printable_mesh.is_watertight)
    winding_consistent = bool(printable_mesh.is_winding_consistent)
    normals_outward = bool(watertight and winding_consistent and printable_mesh.volume > 0)
    wall = _wall_thickness(printable_mesh)
    wall_ok = bool(
        wall["measured"]
        and wall["minimum_mm"] is not None
        and wall["minimum_mm"] >= min_wall_mm
    )

    manifold = watertight and boundary_edges == 0 and non_manifold_edges == 0
    printable = manifold and normals_outward and wall_ok

    relative_stl = repair_output.relative_to(STORAGE_ROOT).as_posix()
    report_path = repair_output.with_name(
        f"{repair_output.stem}_printability_report.json"
    )
    report = {
        "printable": printable,
        "source_mesh_path": source.relative_to(STORAGE_ROOT).as_posix(),
        "printable_stl_path": relative_stl,
        "minimum_wall_mm": float(min_wall_mm),
        "checks": {
            "watertight": watertight,
            "manifold": manifold,
            "boundary_edges": boundary_edges,
            "non_manifold_edges": non_manifold_edges,
            "normals_consistent": winding_consistent,
            "normals_outward": normals_outward,
            "wall_thickness": wall_ok,
        },
        "wall_thickness": wall,
        "source": {
            "watertight": source_watertight,
            "boundary_edges": before_boundary,
            "non_manifold_edges": before_non_manifold,
        },
        "repair": repair_result,
    }
    report_path.write_text(json.dumps(report, indent=2), encoding="utf-8")

    return {
        "printable": printable,
        "printable_stl_path": relative_stl,
        "report_reference": report_path.relative_to(STORAGE_ROOT).as_posix(),
        "checks": report["checks"],
        "wall_thickness": wall,
        "source": report["source"],
        "repair": repair_result,
    }
