import json
import os
import sys
import shutil
import tempfile
import time
from pathlib import Path
from threading import Lock
from typing import Any
from fastapi import APIRouter, HTTPException, UploadFile, File, Form
import httpx
from pydantic import BaseModel, Field

from app.core.response import api_response

router = APIRouter(prefix="/benchmark", tags=["Development Benchmarking"])
RUN_LOCK = Lock()
RUN_STATUS: dict[str, Any] = {
    "status": "idle",
    "phase": "idle",
    "completed": 0,
    "total": 0,
    "percent": 0,
    "message": "No benchmark run started",
}


class BenchmarkRequest(BaseModel):
    manifest_path: str = Field(..., description="Absolute or repository-relative benchmark manifest JSON")
    repeats: int = Field(1, ge=1, le=10)
    seed: int = Field(42, ge=0)


@router.post("/run")
def run_benchmark(request: BenchmarkRequest):
    project_root = Path(__file__).resolve().parents[3]
    manifest = Path(request.manifest_path)
    if not manifest.is_absolute():
        manifest = (project_root / manifest).resolve()
    if not manifest.is_file():
        raise HTTPException(status_code=400, detail="Benchmark manifest does not exist.")

    output_dir = project_root / "benchmark-results"
    ai_dir = project_root / "AI"
    sys.path.insert(0, str(ai_dir))
    try:
        from benchmark_runner import BenchmarkRunner
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Could not load benchmark runner: {exc}") from exc

    if RUN_LOCK.locked():
        raise HTTPException(status_code=409, detail="A benchmark run is already in progress.")
    RUN_STATUS.update({
        "status": "running",
        "phase": "starting",
        "completed": 0,
        "total": 0,
        "percent": 0,
        "message": "Loading benchmark manifest",
    })

    def update_status(progress: dict[str, Any]) -> None:
        RUN_STATUS.update(progress)

    with RUN_LOCK:
        try:
            report = BenchmarkRunner(str(output_dir)).run(
                str(manifest),
                repeats=request.repeats,
                seed=request.seed,
                progress=update_status,
            )
        except Exception as exc:
            RUN_STATUS.update({
                "status": "failed",
                "phase": "failed",
                "percent": 100,
                "message": f"Benchmark run failed: {exc}",
            })
            raise HTTPException(status_code=500, detail=f"Benchmark run failed: {exc}") from exc

    return api_response(
        status="success",
        message="Benchmark run completed",
        data={
            "report": report,
            "report_path": str((output_dir / "benchmark-report.json").resolve()),
            "router_path": str((output_dir / "learned-router.json").resolve()),
        },
    )


@router.get("/status")
def benchmark_status():
    return api_response(
        status="success",
        message="Benchmark status retrieved",
        data=dict(RUN_STATUS),
    )


@router.get("/models")
async def reconstruction_model_availability():
    ai_url = os.getenv("AI_SERVICE_URL", "http://127.0.0.1:8001").rstrip("/")
    try:
        async with httpx.AsyncClient(timeout=10) as client:
            response = await client.get(f"{ai_url}/models/availability")
            response.raise_for_status()
            payload = response.json()
    except httpx.HTTPError as exc:
        raise HTTPException(
            status_code=503,
            detail=f"Cannot reach the AI service to inspect model availability: {exc}",
        ) from exc
    if payload.get("status") != "success":
        raise HTTPException(status_code=502, detail="AI service returned an invalid availability report.")
    return api_response(
        status="success",
        message="Reconstruction model availability retrieved",
        data=payload["data"],
    )


@router.post("/compare-meshes")
async def compare_meshes(
    predicted_mesh: UploadFile = File(...),
    reference_mesh: UploadFile | None = File(None),
):
    project_root = Path(__file__).resolve().parents[3]
    ai_dir = project_root / "AI"
    sys.path.insert(0, str(ai_dir))
    from benchmark_metrics import chamfer_fscore_iou
    from mesh.analysis.mesh_analysis import analyze_mesh
    from mesh.analysis.mesh_quality import evaluate_mesh_quality

    suffix = Path(predicted_mesh.filename or "predicted.glb").suffix or ".glb"
    with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as predicted_file:
        shutil.copyfileobj(predicted_mesh.file, predicted_file)
        predicted_path = predicted_file.name

    reference_path: str | None = None
    try:
        if reference_mesh is not None:
            reference_suffix = Path(reference_mesh.filename or "reference.obj").suffix or ".obj"
            with tempfile.NamedTemporaryFile(delete=False, suffix=reference_suffix) as reference_file:
                shutil.copyfileobj(reference_mesh.file, reference_file)
                reference_path = reference_file.name

        structural = analyze_mesh(predicted_path)
        quality = evaluate_mesh_quality(predicted_path)
        geometry = None
        if reference_path:
            geometry = chamfer_fscore_iou(
                predicted_path,
                reference_path,
                sample_count=5000,
            ).to_dict()

        result = {
            "predicted_filename": predicted_mesh.filename,
            "reference_filename": reference_mesh.filename if reference_mesh else None,
            "structural": structural,
            "mesh_quality": quality,
            "geometry": geometry,
            "availability": {
                "runtime_mesh_validity": True,
                "reference_geometry_required": reference_mesh is not None,
            },
        }
        return api_response(
            status="success",
            message="Mesh comparison completed",
            data=result,
        )
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Could not compare the meshes: {exc}") from exc
    finally:
        for temporary in (predicted_path, reference_path):
            if temporary:
                try:
                    Path(temporary).unlink(missing_ok=True)
                except OSError:
                    pass


@router.get("/report")
def get_benchmark_report():
    project_root = Path(__file__).resolve().parents[3]
    report_path = project_root / "benchmark-results" / "benchmark-report.json"
    if not report_path.is_file():
        raise HTTPException(status_code=404, detail="No benchmark report exists yet.")
    try:
        report = json.loads(report_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise HTTPException(status_code=500, detail="The benchmark report is invalid JSON.") from exc
    return api_response(
        status="success",
        message="Benchmark report retrieved",
        data=report,
    )
