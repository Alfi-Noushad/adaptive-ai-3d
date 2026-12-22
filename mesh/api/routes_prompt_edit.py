from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from mesh.editing.prompt_editor import edit_mesh_from_prompt
from mesh.utils.response import success_response
from mesh.utils.storage import resolve_mesh_path

router = APIRouter()


class PromptEditRequest(BaseModel):
    mesh_path: str
    prompt: str = Field(min_length=1, max_length=500)


@router.post("/prompt-edit")
def prompt_edit(req: PromptEditRequest):
    path = resolve_mesh_path(req.mesh_path)
    try:
        result = edit_mesh_from_prompt(path, req.prompt)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return success_response(result, "Mesh prompt edit complete")
