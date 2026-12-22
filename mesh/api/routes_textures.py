from pathlib import Path

from fastapi import APIRouter, HTTPException

from mesh.analysis.texture_analysis import (
    SUPPORTED_MESH_SUFFIXES,
    analyze_texture_assets,
)
from mesh.api.routes_analysis import MeshPathRequest
from mesh.utils.response import success_response
from mesh.utils.storage import resolve_mesh_path

router = APIRouter()


@router.post("/textures")
def textures(req: MeshPathRequest):
    suffix = Path(req.mesh_path).suffix.lower()
    if suffix not in SUPPORTED_MESH_SUFFIXES:
        raise HTTPException(
            status_code=400,
            detail=f"Texture analysis does not support '{suffix or 'this'}' mesh format",
        )
    path = resolve_mesh_path(req.mesh_path)
    try:
        result = analyze_texture_assets(path)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return success_response(result, "Texture analysis complete")
