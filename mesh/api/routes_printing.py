from fastapi import APIRouter
from pydantic import BaseModel

from mesh.printing.printability import analyze_printability
from mesh.utils.response import success_response
from mesh.utils.storage import resolve_mesh_path

router = APIRouter()


class PrintingRequest(BaseModel):
    mesh_path: str


@router.post("/printing")
def printing(req: PrintingRequest):
    source_path = resolve_mesh_path(req.mesh_path)
    result = analyze_printability(source_path)
    return success_response(
        result,
        "Printability report generated",
    )
