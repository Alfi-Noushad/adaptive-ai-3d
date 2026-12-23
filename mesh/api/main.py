from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from mesh.utils.response import success_response, error_response
from mesh.api.routes_analysis import router as analysis_router
from mesh.api.routes_repair import router as repair_router
from mesh.api.routes_optimize import router as optimize_router
from mesh.api.routes_export import router as export_router
from mesh.api.routes_report import router as report_router
from mesh.api.routes_textures import router as textures_router
from mesh.api.routes_materials import router as materials_router
from mesh.api.routes_prompt_edit import router as prompt_edit_router
from mesh.api.routes_blender import router as blender_router
from mesh.api.routes_printing import router as printing_router
from mesh.api.routes_ar import router as ar_router


app = FastAPI(title="Mesh Layer", version="0.1.0")

app.include_router(analysis_router)
app.include_router(repair_router)
app.include_router(optimize_router)
app.include_router(export_router)
app.include_router(report_router)
app.include_router(textures_router)
app.include_router(materials_router)
app.include_router(prompt_edit_router)
app.include_router(blender_router)
app.include_router(printing_router)
app.include_router(ar_router)


@app.exception_handler(RequestValidationError)
async def validation_handler(request: Request, exc: RequestValidationError):
    return JSONResponse(
        status_code=422,
        content=error_response("Invalid request", error=exc.errors()),
    )


@app.exception_handler(StarletteHTTPException)
async def http_handler(request: Request, exc: StarletteHTTPException):
    return JSONResponse(
        status_code=exc.status_code,
        content=error_response(str(exc.detail)),
    )


@app.exception_handler(Exception)
async def unhandled_handler(request: Request, exc: Exception):
    return JSONResponse(
        status_code=500,
        content=error_response("Internal mesh service error", error=str(exc)),
    )


@app.get("/health")
def health():
    return success_response({"service": "mesh"}, "Mesh layer is up")