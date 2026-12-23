from fastapi import APIRouter
from pydantic import BaseModel

from mesh.ar.ar_prep import prepare_ar_mesh
from mesh.utils.response import success_response
from mesh.utils.storage import resolve_mesh_path

router = APIRouter()


class ARRequest(BaseModel):
    mesh_path: str


@router.post("/ar")
def prepare_ar(req: ARRequest):
    source_path = resolve_mesh_path(req.mesh_path)
    result = prepare_ar_mesh(source_path)
    return success_response(result, "AR-ready GLB generated")
