"""HTTP bridge from the backend to the existing AI model-selection pipeline."""
from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path
from threading import Lock

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel

PROJECT_ROOT = Path(os.getenv("AI_PROJECT_ROOT", Path(__file__).resolve().parents[1])).resolve()
AI_ROOT = Path(__file__).resolve().parent
STORAGE_ROOT = Path(os.getenv("MESH_STORAGE_ROOT", PROJECT_ROOT / "storage")).resolve()
RUN_LOCK = Lock()
app = FastAPI(title="Adaptive AI reconstruction service", version="1.0.0")


class ReconstructionRequest(BaseModel):
    image_path: str
    project_id: int
    model_id: str | None = None


@app.get("/health")
def health():
    return {"status": "success", "data": {"service": "ai", "storage_root": str(STORAGE_ROOT)}}


@app.get("/models/availability")
def model_availability():
    from reconstruction.official_adapters import all_official_adapters

    models = []
    for adapter in all_official_adapters():
        available, reason = adapter.availability()
        models.append({
            "model_id": adapter.model_id,
            "available": available,
            "reason": reason,
        })
    return {
        "status": "success",
        "data": {
            "models": models,
            "runnable_model_ids": [
                item["model_id"] for item in models if item["available"]
            ],
        },
    }


@app.post("/reconstruct")
def reconstruct(request: ReconstructionRequest):
    supplied = Path(request.image_path)
    image_path = supplied.resolve() if supplied.is_absolute() else (PROJECT_ROOT / supplied).resolve()
    if not image_path.is_relative_to(STORAGE_ROOT) or not image_path.is_file():
        raise HTTPException(status_code=400, detail="The image path must be an existing uploaded file in shared storage.")

    output_dir = STORAGE_ROOT / "projects" / str(request.project_id) / "ai"
    output_dir.mkdir(parents=True, exist_ok=True)
    command = [sys.executable, str(AI_ROOT / "run_tasks.py"), "run-everything", str(image_path),
               "--output-dir", str(output_dir)]
    if request.model_id:
        command.extend(["--model-id", request.model_id])
    if os.getenv("AI_PREVIEW_FALLBACK", "1").lower() not in {"0", "false", "no"}:
        command.append("--preview-fallback")

    try:
        # Only one GPU reconstruction at a time; this avoids multiple uploaded
        # projects loading separate model copies into WSL memory simultaneously.
        with RUN_LOCK:
            completed = subprocess.run(
                command, cwd=PROJECT_ROOT, text=True, capture_output=True,
                timeout=int(os.getenv("AI_RECONSTRUCTION_TIMEOUT", "5400")), check=False,
            )
    except subprocess.TimeoutExpired as exc:
        (output_dir / "ai-run.log").write_text(
            str(exc.stdout or "") + "\n--- stderr ---\n" + str(exc.stderr or ""), encoding="utf-8"
        )
        raise HTTPException(
            status_code=504,
            detail=f"AI reconstruction timed out; inspect {output_dir / 'ai-run.log'}.",
        ) from exc
    except OSError as exc:
        raise HTTPException(status_code=500, detail=f"Could not start the AI pipeline: {exc}") from exc

    result_file = output_dir / "pipeline-results.json"
    (output_dir / "ai-run.log").write_text(
        (completed.stdout or "") + "\n--- stderr ---\n" + (completed.stderr or ""),
        encoding="utf-8",
    )
    if completed.returncode != 0 or not result_file.is_file():
        detail = (completed.stderr or completed.stdout or "AI pipeline did not write its result report")[-4000:]
        raise HTTPException(status_code=500, detail=f"AI pipeline failed. {detail}")

    try:
        report = json.loads(result_file.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise HTTPException(status_code=500, detail=f"AI pipeline wrote an unreadable report: {exc}") from exc

    generated = report.get("mesh_generation", {})
    raw_mesh_path = generated.get("mesh_path")
    if not raw_mesh_path:
        raise HTTPException(status_code=500, detail=generated.get("error", "AI pipeline did not produce a mesh."))
    mesh_path = Path(raw_mesh_path).resolve()
    if not mesh_path.is_relative_to(STORAGE_ROOT) or not mesh_path.is_file() or mesh_path.stat().st_size == 0:
        raise HTTPException(status_code=500, detail="AI pipeline reported a mesh path that is missing or outside shared storage.")

    classification = report.get("classification", {})
    quality = report.get("image_quality", {})
    selection = report.get("model_selection", {})
    confidence = report.get("confidence_prediction", {})
    return {
        "classification": classification.get("category") if isinstance(classification, dict) else str(classification),
        "quality_score": quality.get("overall_score"),
        "selected_model": selection.get("model_id"),
        "reasoning_xai": selection.get("explanation"),
        "confidence_scores": confidence,
        "mesh_path": mesh_path.relative_to(STORAGE_ROOT).as_posix(),
        "generated_mesh_path": mesh_path.relative_to(STORAGE_ROOT).as_posix(),
        "mesh_generation": generated,
        "pipeline_report": report,
    }
