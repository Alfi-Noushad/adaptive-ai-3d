import uuid
import asyncio
import math
import copy
from datetime import datetime, timezone
from typing import Dict, Any, Optional
from concurrent.futures import ThreadPoolExecutor
from threading import RLock

from app.database.session import SessionLocal
from app.models.entities import Project, GeneratedMesh, AIEvaluationReport, MeshQualityReport
from app.services.ai_client import ai_client
from app.services.mesh_client import mesh_client

executor = ThreadPoolExecutor(max_workers=1)
_JOB_REGISTRY: Dict[str, Dict[str, Any]] = {}
_JOB_REGISTRY_LOCK = RLock()


def _remaining_seconds(job: Dict[str, Any]) -> Optional[int]:
    percentage = job["percentage"]
    if job["status"] != "Running" or percentage <= 0 or percentage >= 100:
        return None

    started_at = job.get("started_at")
    if not started_at:
        return None

    start_time = datetime.fromisoformat(started_at)
    elapsed = max(0.0, (datetime.now(timezone.utc) - start_time).total_seconds())
    if elapsed < 1:
        return None
    return max(1, math.ceil(elapsed * (100 - percentage) / percentage))


def _update_job_progress(
    job_id: str,
    stage: str,
    percentage: int,
    message: str,
    *,
    status: Optional[str] = None,
    level: str = "INFO",
) -> None:
    if not 0 <= percentage <= 100:
        raise ValueError("Job progress percentage must be between 0 and 100")

    with _JOB_REGISTRY_LOCK:
        job = _JOB_REGISTRY[job_id]
        if percentage < job["percentage"]:
            raise ValueError("Job progress percentage cannot move backwards")

        now = datetime.now(timezone.utc).isoformat()
        if status == "Running" and job["status"] != "Running":
            job["started_at"] = now
        job["current_stage"] = stage
        job["percentage"] = percentage
        if status is not None:
            job["status"] = status
        job["updated_at"] = now
        job["estimated_time_remaining_seconds"] = _remaining_seconds(job)
        job["logs"].append({
            "timestamp": now,
            "level": level,
            "stage": stage,
            "message": message,
        })


def create_job(job_type: str, metadata: Optional[Dict[str, Any]] = None) -> str:
    job_id = str(uuid.uuid4())
    now = datetime.now(timezone.utc).isoformat()
    with _JOB_REGISTRY_LOCK:
        _JOB_REGISTRY[job_id] = {
            "job_id": job_id,
            "job_type": job_type,
            "status": "Queued",
            "current_stage": "Queued",
            "percentage": 0,
            "estimated_time_remaining_seconds": None,
            "logs": [{
                "timestamp": now,
                "level": "INFO",
                "stage": "Queued",
                "message": "Job queued",
            }],
            "metadata": metadata or {},
            "created_at": now,
            "started_at": None,
            "updated_at": now,
            "result": None,
            "error": None
        }
    return job_id

def get_job_status(job_id: str) -> Optional[Dict[str, Any]]:
    with _JOB_REGISTRY_LOCK:
        job = _JOB_REGISTRY.get(job_id)
        return copy.deepcopy(job) if job is not None else None

def _execute_pipeline_sync(job_id: str, project_id: int, image_path: str, model_id: Optional[str]):
    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)
    try:
        loop.run_until_complete(_pipeline_orchestration(job_id, project_id, image_path, model_id))
    finally:
        loop.close()

async def _pipeline_orchestration(job_id: str, project_id: int, image_path: str, model_id: Optional[str]):
    if get_job_status(job_id) is None:
        return

    _update_job_progress(
        job_id,
        "AI reconstruction",
        10,
        "AI classification, quality assessment, model selection, and reconstruction started",
        status="Running",
    )

    db = SessionLocal()
    try:
        # 1. AI Layer: Classification & Selection
        ai_res = await ai_client.classify_and_select(image_path, project_id, model_id)
        _update_job_progress(
            job_id,
            "Mesh evaluation and optimization",
            50,
            "AI reconstruction completed; Mesh evaluation and optimization started",
        )
        pipeline_report = ai_res.get("pipeline_report") if isinstance(ai_res.get("pipeline_report"), dict) else {}
        confidence_report = {
            "confidence_prediction": ai_res.get("confidence_scores"),
            "image_quality": pipeline_report.get("image_quality"),
            "features": pipeline_report.get("features"),
            "model_selection": pipeline_report.get("model_selection"),
            "pipeline_policy": pipeline_report.get("pipeline_policy"),
        }
        ai_rep = AIEvaluationReport(
            project_id=project_id,
            classification=ai_res.get("classification"),
            quality_score=ai_res.get("quality_score"),
            selected_model=ai_res.get("selected_model"),
            reasoning_xai=ai_res.get("reasoning_xai"),
            confidence_scores=confidence_report
        )
        db.add(ai_rep)

        # The AI/reconstruction layer must provide a path inside the shared mesh volume.
        mesh_path = (
            ai_res.get("generated_mesh_path")
            or ai_res.get("mesh_path")
            or ai_res.get("mesh_reference")
        )
        if not isinstance(mesh_path, str) or not mesh_path.strip():
            raise RuntimeError("AI pipeline completed without returning a generated mesh path.")

        # 3. Mesh Layer: evaluate, conditionally repair, then optimize.
        mesh_res = await mesh_client.evaluate_repair_optimize(mesh_path)
        _update_job_progress(
            job_id,
            "Preview export",
            85,
            "Mesh evaluation and optimization completed; browser preview export started",
        )
        preview_export = await mesh_client.export_mesh(
            mesh_res.get("optimized_mesh_path", mesh_path), "glb"
        )
        initial_geometry = mesh_res.get("initial_analysis", {}).get("mesh", {})
        optimized_geometry = mesh_res.get("optimized_analysis", {}).get("mesh", {})
        mesh_record = GeneratedMesh(
            project_id=project_id,
            mesh_type="initial",
            version=1,
            storage_path=mesh_path,
            vertex_count=initial_geometry.get("vertices"),
            face_count=initial_geometry.get("faces"),
        )
        db.add(mesh_record)

        optimized_path = mesh_res.get("optimized_mesh_path")
        if optimized_path and optimized_path != mesh_path:
            db.add(GeneratedMesh(
                project_id=project_id,
                mesh_type="optimized",
                version=2,
                storage_path=optimized_path,
                vertex_count=optimized_geometry.get("vertices"),
                face_count=optimized_geometry.get("faces"),
            ))

        mesh_rep = MeshQualityReport(
            project_id=project_id,
            topology_grade=mesh_res.get("topology_grade"),
            defect_list=mesh_res.get("defect_list"),
            repair_actions_taken=mesh_res.get("repair_actions_taken"),
            optimization_stats={
                **(mesh_res.get("optimization_stats") if isinstance(mesh_res.get("optimization_stats"), dict) else {}),
                "evaluation": {
                    "scores": mesh_res.get("quality_scores"),
                    "initial_analysis": mesh_res.get("initial_analysis"),
                    "texture_report": mesh_res.get("texture_report"),
                    "optimized_analysis": mesh_res.get("optimized_analysis"),
                    "defect_report": mesh_res.get("defect_report"),
                },
            }
        )
        db.add(mesh_rep)

        # 4. Update Project Status to Completed
        project = db.query(Project).filter(Project.id == project_id).first()
        if project:
            project.status = "completed"

        db.commit()

        # 5. Complete Job
        with _JOB_REGISTRY_LOCK:
            _JOB_REGISTRY[job_id]["result"] = {
                "project_id": project_id,
                "selected_model": ai_res.get("selected_model"),
                "mesh_path": mesh_path,
                "topology_grade": mesh_res.get("topology_grade"),
                "optimized_mesh_path": mesh_res.get("optimized_mesh_path"),
                "preview_mesh_path": preview_export.get("export_path"),
                "status": "ready"
            }
        _update_job_progress(
            job_id,
            "Completed",
            100,
            "Reconstruction pipeline completed",
            status="Completed",
        )
    except Exception as e:
        db.rollback()
        project = db.query(Project).filter(Project.id == project_id).first()
        if project:
            project.status = "failed"
            db.commit()
        with _JOB_REGISTRY_LOCK:
            _JOB_REGISTRY[job_id]["error"] = str(e)
            percentage = _JOB_REGISTRY[job_id]["percentage"]
        _update_job_progress(
            job_id,
            "Failed",
            percentage,
            f"Reconstruction pipeline failed: {e}",
            status="Failed",
            level="ERROR",
        )
    finally:
        db.close()
        with _JOB_REGISTRY_LOCK:
            _JOB_REGISTRY[job_id]["updated_at"] = datetime.now(timezone.utc).isoformat()

def dispatch_pipeline(job_id: str, project_id: int, image_path: str, model_id: Optional[str] = None):
    executor.submit(_execute_pipeline_sync, job_id, project_id, image_path, model_id)
