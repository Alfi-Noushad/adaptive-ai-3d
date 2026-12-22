from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from mesh.materials.recommendations import (
    get_material_recommendations,
    normalize_object_category,
)
from mesh.utils.response import success_response

router = APIRouter()


class MaterialRecommendationRequest(BaseModel):
    object_category: str


@router.post("/materials")
def recommend_materials(req: MaterialRecommendationRequest):
    category = normalize_object_category(req.object_category)
    if not category:
        raise HTTPException(status_code=422, detail="object_category must not be empty")
    return success_response(
        get_material_recommendations(category),
        "Material recommendations generated",
    )
