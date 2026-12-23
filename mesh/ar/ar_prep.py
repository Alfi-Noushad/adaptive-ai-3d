import os
from pathlib import Path

import trimesh

from mesh.optimizer.mesh_optimizer import optimize_mesh
from mesh.utils.storage import STORAGE_ROOT


AR_TARGET_FACES = 50_000


def prepare_ar_mesh(mesh_path: str) -> dict:
    source = Path(mesh_path).resolve()
    optimized_ply = source.with_name(f"{source.stem}_ar_optimized.ply")
    ar_glb = source.with_name(f"{source.stem}_ar.glb")

    optimization = optimize_mesh(
        str(source),
        str(optimized_ply),
        target_faces=AR_TARGET_FACES,
    )

    mesh = trimesh.load(optimized_ply, force="mesh")
    mesh.export(ar_glb, file_type="glb")

    verified = ar_glb.is_file() and ar_glb.stat().st_size > 0
    if not verified:
        raise RuntimeError("AR GLB export was not created")

    check = trimesh.load(ar_glb, force="mesh")
    face_count = int(len(check.faces))
    return {
        "glb_path": ar_glb.relative_to(STORAGE_ROOT).as_posix(),
        "optimized_mesh_path": optimized_ply.relative_to(STORAGE_ROOT).as_posix(),
        "format": "glb",
        "size_bytes": int(os.path.getsize(ar_glb)),
        "faces": face_count,
        "verified": face_count == int(optimization["faces"]["after"]),
        "optimization": optimization,
        "usdz": {
            "available": False,
            "reason": "USDZ tooling is not installed on this server",
        },
    }
