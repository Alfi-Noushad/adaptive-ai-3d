from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from mesh.materials.recommendations import (
    MATERIAL_RECOMMENDATIONS,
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
    if category not in MATERIAL_RECOMMENDATIONS:
        supported = sorted(MATERIAL_RECOMMENDATIONS)
        raise HTTPException(
            status_code=400,
            detail=f"Unsupported object category '{category}'. Supported: {supported}",
        )

    return success_response(
        {
            "object_category": category,
            "recommendations": get_material_recommendations(category),
        },
        "Material recommendations generated",
    )
