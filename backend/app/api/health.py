from fastapi import APIRouter, HTTPException
from app.schemas.response import APIResponse
from app.services.mesh_client import MeshServiceError, mesh_client

router = APIRouter(tags=["Health"])

@router.get("/health", response_model=APIResponse)
async def health_check():
    return APIResponse(
        status="success",
        message="Backend service is operational",
        data={"service": "2d-to-3d-converter-backend"}
    )


@router.get("/mesh/capabilities", response_model=APIResponse)
async def mesh_capabilities():
    try:
        capabilities = await mesh_client.capabilities()
    except MeshServiceError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc

    return APIResponse(
        status="success",
        message="Mesh capabilities retrieved",
        data=capabilities,
    )
