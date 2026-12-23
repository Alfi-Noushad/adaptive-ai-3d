from pathlib import Path

from fastapi import APIRouter, HTTPException

from mesh.api.routes_analysis import MeshPathRequest
from mesh.exports.blender_exporter import (
    BlenderUnavailableError,
    blender_available,
    export_blender_file,
)
from mesh.utils.response import success_response
from mesh.utils.storage import STORAGE_ROOT, resolve_mesh_path

router = APIRouter()


@router.get("/capabilities")
def capabilities():
    return success_response(
        {
            "blender_available": blender_available(),
            "usdz_available": False,
        },
        "Mesh capabilities retrieved",
    )


@router.post("/blender")
def export_blender(req: MeshPathRequest):
    mesh_path = Path(resolve_mesh_path(req.mesh_path))
    output_path = mesh_path.with_name(f"{mesh_path.stem}_blender.blend")

    if not blender_available():
        raise HTTPException(status_code=503, detail="Blender export unavailable")

    try:
        result = export_blender_file(str(mesh_path), str(output_path))
    except BlenderUnavailableError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    result["export_path"] = output_path.relative_to(STORAGE_ROOT).as_posix()
    return success_response(result, "Blender project generated")
