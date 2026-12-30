import mimetypes
import os
import logging
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.database.session import engine, Base
from app.core.response import api_response
import app.models.entities
from app.api.health import router as health_router
from app.api.auth import router as auth_router
from app.api.analyze import router as analyze_router
from app.api.upload import router as upload_router
from app.api.projects import router as projects_router
from app.api.jobs import router as jobs_router
from app.api.benchmark import router as benchmark_router

Base.metadata.create_all(bind=engine)
logger = logging.getLogger(__name__)

app = FastAPI(
    title="Adaptive AI Framework for Intelligent Multi-Model 2D-to-3D Asset Generation, Optimization and Visualization",
    description="Backend service for 2D image ingestion, 3D mesh generation, and quality evaluation.",
    version="0.2.0",
)


@app.exception_handler(StarletteHTTPException)
async def http_exception_handler(request: Request, exc: StarletteHTTPException):
    message = exc.detail if isinstance(exc.detail, str) else "Request failed"
    return JSONResponse(
        status_code=exc.status_code,
        content=api_response(status="error", message=message, error=exc.detail),
        headers=exc.headers,
    )


@app.exception_handler(RequestValidationError)
async def validation_exception_handler(request: Request, exc: RequestValidationError):
    errors = jsonable_encoder(exc.errors())
    return JSONResponse(
        status_code=422,
        content=api_response(
            status="error",
            message="Request validation failed",
            error=errors,
        ),
    )


@app.exception_handler(Exception)
async def unhandled_exception_handler(request: Request, exc: Exception):
    logger.exception("Unhandled backend error for %s %s", request.method, request.url.path)
    return JSONResponse(
        status_code=500,
        content=api_response(
            status="error",
            message="Internal server error",
            error="Internal server error",
        ),
    )


app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(health_router)
app.include_router(auth_router)
app.include_router(upload_router)
app.include_router(projects_router)
app.include_router(jobs_router)
app.include_router(analyze_router)
app.include_router(benchmark_router)

# Register glTF MIME types so StaticFiles does not fall back to text/plain,
# which causes Android Scene Viewer to reject .glb downloads.
mimetypes.add_type("model/gltf-binary", ".glb")
mimetypes.add_type("model/gltf+json", ".gltf")


class _MeshAssetStaticFiles(StaticFiles):
    async def get_response(self, path: str, scope):
        response = await super().get_response(path, scope)
        response.headers.setdefault("Access-Control-Allow-Origin", "*")
        return response


# Mesh and backend containers share this directory through the compose volume.
# Locally it resolves to the repository's storage directory, also used by Mesh.
mesh_storage_root = Path(
    os.getenv("MESH_STORAGE_ROOT", str(Path(__file__).resolve().parents[2] / "storage"))
).resolve()
mesh_storage_root.mkdir(parents=True, exist_ok=True)
app.mount("/mesh-assets", _MeshAssetStaticFiles(directory=str(mesh_storage_root)), name="mesh-assets")
