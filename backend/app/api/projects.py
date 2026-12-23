import json
import os
from pathlib import Path
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from typing import Optional, List
from pydantic import BaseModel
from urllib.parse import quote

from app.services.mesh_client import mesh_client, MeshServiceError

from app.database.session import get_db
from app.models.entities import (
    Project, Image, GeneratedMesh, AIEvaluationReport,
    MeshQualityReport, Recommendation, Feedback, PromptEdit, ExportJob, Log
)
from app.core.response import api_response

router = APIRouter(tags=["Projects & Pipeline Contract"])

class PromptEditRequest(BaseModel):
    mesh_id: Optional[int] = None
    project_id: Optional[int] = None
    prompt: str

class FeedbackRequest(BaseModel):
    project_id: int
    rating: int
    comment: Optional[str] = None
    user_id: Optional[int] = None

@router.get("/projects")
def list_projects(db: Session = Depends(get_db)):
    projects = db.query(Project).all()
    results = [
        {
            "id": p.id,
            "title": p.title,
            "status": p.status,
            "created_at": p.created_at.isoformat() if p.created_at else None
        }
        for p in projects
    ]
    return api_response(
        status="success",
        message="Projects retrieved successfully",
        data=results
    )

@router.get("/projects/{project_id}")
def get_project(project_id: int, db: Session = Depends(get_db)):
    project = db.query(Project).filter(Project.id == project_id).first()
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")

    return api_response(
        status="success",
        message="Project details retrieved",
        data={
            "id": project.id,
            "title": project.title,
            "status": project.status,
            "user_id": project.user_id,
            "created_at": project.created_at.isoformat() if project.created_at else None
        }
    )

@router.get("/projects/{project_id}/report")
def get_merged_project_report(project_id: int, db: Session = Depends(get_db)):
    project = db.query(Project).filter(Project.id == project_id).first()
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")

    ai_report = db.query(AIEvaluationReport).filter(AIEvaluationReport.project_id == project_id).first()
    mesh_report = db.query(MeshQualityReport).filter(MeshQualityReport.project_id == project_id).first()
    source_image = db.query(Image).filter(Image.project_id == project_id).first()
    mesh_versions = db.query(GeneratedMesh).filter(
        GeneratedMesh.project_id == project_id
    ).order_by(GeneratedMesh.version.asc()).all()
    preview_mesh = next(
        (
            item
            for item in reversed(mesh_versions)
            if item.mesh_type in {"edited", "optimized"}
        ),
        mesh_versions[-1] if mesh_versions else None,
    )
    preview_path = (
        f"/mesh-assets/{quote(preview_mesh.storage_path.rsplit('.', 1)[0] + '.glb', safe='/')}"
        if preview_mesh else None
    )
    if preview_mesh:
        storage_root = Path(os.getenv(
            "MESH_STORAGE_ROOT", str(Path(__file__).resolve().parents[3] / "storage")
        )).resolve()
        glb_path = (storage_root / (preview_mesh.storage_path.rsplit('.', 1)[0] + ".glb")).resolve()
        if not glb_path.is_relative_to(storage_root) or not glb_path.is_file():
            preview_path = None

    original_image_url = None
    if source_image:
        storage_root = Path(os.getenv(
            "MESH_STORAGE_ROOT", str(Path(__file__).resolve().parents[3] / "storage")
        )).resolve()
        stored_image = Path(source_image.storage_path)
        if stored_image.is_absolute():
            try:
                image_relative = stored_image.resolve().relative_to(storage_root)
            except ValueError:
                image_relative = None
        elif stored_image.parts and stored_image.parts[0] == storage_root.name:
            image_relative = Path(*stored_image.parts[1:])
        else:
            image_relative = stored_image
        if image_relative is not None:
            image_file = (storage_root / image_relative).resolve()
            if image_file.is_relative_to(storage_root) and image_file.is_file():
                original_image_url = f"/mesh-assets/{quote(image_relative.as_posix(), safe='/')}"

    merged_report = {
        "project_id": project_id,
        "project": {"id": project.id, "title": project.title, "status": project.status},
        "original_image_url": original_image_url,
        "optimized_mesh_url": preview_path,
        "ai_evaluation_report": {
            "classification": ai_report.classification if ai_report else None,
            "quality_score": ai_report.quality_score if ai_report else None,
            "selected_model": ai_report.selected_model if ai_report else None,
            "reasoning_xai": ai_report.reasoning_xai if ai_report else None,
            "confidence_scores": ai_report.confidence_scores if ai_report else None
        },
        "mesh_quality_report": ({
            "topology_grade": mesh_report.topology_grade,
            "defect_list": mesh_report.defect_list,
            "repair_actions_taken": mesh_report.repair_actions_taken,
            "optimization_stats": mesh_report.optimization_stats
        } if mesh_report else None),
        "generated_meshes": [
            {
                "mesh_type": item.mesh_type,
                "version": item.version,
                "storage_path": item.storage_path,
                "vertex_count": item.vertex_count,
                "face_count": item.face_count,
            }
            for item in mesh_versions
        ],
    }

    return api_response(
        status="success",
        message="Merged AI and Mesh evaluation reports retrieved",
        data=merged_report
    )

@router.get("/history")
def get_project_history(db: Session = Depends(get_db)):
    projects = db.query(Project).order_by(Project.created_at.desc()).all()
    history = [
        {
            "project_id": p.id,
            "title": p.title,
            "status": p.status,
            "created_at": p.created_at.isoformat() if p.created_at else None
        }
        for p in projects
    ]
    return api_response(
        status="success",
        message="History log retrieved",
        data=history
    )

@router.post("/prompt-edit")
async def submit_prompt_edit(edit: PromptEditRequest, db: Session = Depends(get_db)):
    if (edit.mesh_id is None) == (edit.project_id is None):
        raise HTTPException(
            status_code=422,
            detail="Provide exactly one of mesh_id or project_id",
        )
    if not edit.prompt.strip():
        raise HTTPException(status_code=422, detail="prompt must not be empty")

    if edit.mesh_id is not None:
        source_mesh = db.query(GeneratedMesh).filter(
            GeneratedMesh.id == edit.mesh_id
        ).first()
        if not source_mesh:
            raise HTTPException(status_code=404, detail="Mesh not found")
    else:
        project = db.query(Project).filter(Project.id == edit.project_id).first()
        if not project:
            raise HTTPException(status_code=404, detail="Project not found")
        source_mesh = db.query(GeneratedMesh).filter(
            GeneratedMesh.project_id == project.id
        ).order_by(GeneratedMesh.version.desc()).first()
        if not source_mesh:
            raise HTTPException(
                status_code=409,
                detail="This project does not have a generated mesh yet.",
            )

    prompt_record = PromptEdit(
        project_id=source_mesh.project_id,
        prompt_text=edit.prompt,
        edit_status="applying",
    )
    db.add(prompt_record)
    db.commit()
    db.refresh(prompt_record)

    try:
        result = await mesh_client.prompt_edit(source_mesh.storage_path, edit.prompt)
    except MeshServiceError as exc:
        prompt_record.edit_status = "failed"
        db.commit()
        status_code = (
            exc.status_code
            if exc.status_code is not None and 400 <= exc.status_code < 500
            else 502
        )
        raise HTTPException(status_code=status_code, detail=str(exc)) from exc

    latest_mesh = db.query(GeneratedMesh).filter(
        GeneratedMesh.project_id == source_mesh.project_id
    ).order_by(GeneratedMesh.version.desc()).first()
    edited_mesh = GeneratedMesh(
        project_id=source_mesh.project_id,
        mesh_type="edited",
        version=(latest_mesh.version if latest_mesh else 0) + 1,
        storage_path=result["edited_mesh_path"],
        vertex_count=result.get("vertices"),
        face_count=result.get("faces", {}).get("after")
        if isinstance(result.get("faces"), dict)
        else None,
    )
    db.add(edited_mesh)
    db.flush()
    prompt_record.edit_status = "completed"
    prompt_record.result_mesh_path = result["edited_mesh_path"]
    db.commit()
    db.refresh(edited_mesh)

    return api_response(
        status="success",
        message="Prompt edit completed",
        data={
            "edit_id": prompt_record.id,
            "project_id": source_mesh.project_id,
            "source_mesh_id": source_mesh.id,
            "mesh_id": edited_mesh.id,
            "edited_mesh_path": result["edited_mesh_path"],
            "prompt": edit.prompt,
            "status": prompt_record.edit_status,
            "summary": result["summary"],
            "message": result["summary"],
        },
    )

@router.post("/feedback")
def submit_feedback(fb: FeedbackRequest, db: Session = Depends(get_db)):
    feedback_record = Feedback(
        project_id=fb.project_id,
        user_id=fb.user_id,
        rating=fb.rating,
        comment=fb.comment
    )
    db.add(feedback_record)
    db.commit()
    db.refresh(feedback_record)

    return api_response(
        status="success",
        message="Feedback logged successfully",
        data={"feedback_id": feedback_record.id, "rating": feedback_record.rating}
    )

@router.get("/recommendations/{project_id}")
async def get_recommendations(project_id: int, db: Session = Depends(get_db)):
    project = db.query(Project).filter(Project.id == project_id).first()
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")

    recs = db.query(Recommendation).filter(Recommendation.project_id == project_id).all()
    had_saved_recommendations = bool(recs)
    ai_report = db.query(AIEvaluationReport).filter(
        AIEvaluationReport.project_id == project_id
    ).first()
    object_category = (
        " ".join(ai_report.classification.casefold().split())
        if ai_report and ai_report.classification
        else "object"
    )
    has_cached_materials = any(
        _stored_material_category(recommendation) == object_category
        for recommendation in recs
    )
    if not has_cached_materials:
        try:
            material_recommendations = await mesh_client.recommend_materials(
                object_category
            )
        except MeshServiceError as exc:
            raise HTTPException(status_code=502, detail=str(exc)) from exc

        new_recommendations = [
            Recommendation(
                project_id=project_id,
                category="material",
                suggestion_text=json.dumps(
                    recommendation, separators=(",", ":"), sort_keys=True
                ),
            )
            for recommendation in material_recommendations
        ]
        db.add_all(new_recommendations)
        db.flush()
        db.commit()
        recs.extend(new_recommendations)

    data = [_recommendation_response(recommendation) for recommendation in recs]
    if not had_saved_recommendations:
        data.append({
            "category": "topology",
            "suggestion": "Quad-dominant remeshing recommended for rigging.",
        })

    return api_response(
        status="success",
        message="Recommendations retrieved",
        data=data
    )


def _stored_material_category(recommendation: Recommendation) -> str | None:
    if recommendation.category != "material":
        return None
    try:
        stored = json.loads(recommendation.suggestion_text)
    except json.JSONDecodeError:
        return None
    if isinstance(stored, dict) and isinstance(stored.get("object_category"), str):
        return stored["object_category"]
    return None


def _recommendation_response(recommendation: Recommendation) -> dict:
    try:
        stored = json.loads(recommendation.suggestion_text)
    except json.JSONDecodeError:
        stored = None
    if (
        recommendation.category == "material"
        and isinstance(stored, dict)
        and all(
            field in stored
            for field in (
                "object_category",
                "material",
                "finish",
                "rank",
                "properties",
                "used_default",
                "reason",
            )
        )
    ):
        return {
            "id": recommendation.id,
            "category": recommendation.category,
            **stored,
            "suggestion": stored["reason"],
        }
    return {
        "id": recommendation.id,
        "category": recommendation.category,
        "suggestion": recommendation.suggestion_text,
    }


def _latest_project_mesh(project_id: int, db: Session) -> GeneratedMesh:
    project = db.query(Project).filter(Project.id == project_id).first()
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")

    mesh = db.query(GeneratedMesh).filter(
        GeneratedMesh.project_id == project_id
    ).order_by(GeneratedMesh.version.desc()).first()
    if not mesh:
        raise HTTPException(status_code=409, detail="This project does not have a generated mesh yet.")
    return mesh


@router.post(
    "/export/{format}",
    summary="Request a mesh export",
    description="Relays mesh format exports to the Mesh layer and tracks them in export_jobs. Blender project generation is on demand.",
)
async def request_mesh_export(format: str, project_id: int, db: Session = Depends(get_db)):
    export_format = format.lower()
    if export_format not in {"glb", "obj", "fbx", "ply", "stl", "blender"}:
        raise HTTPException(
            status_code=400,
            detail=(
                f"Unsupported format '{format}'. Backend export currently "
                "supports GLB, OBJ, FBX, PLY, STL, and Blender."
            ),
        )

    mesh = _latest_project_mesh(project_id, db)

    export_record = ExportJob(
        project_id=project_id,
        export_format=export_format.upper(),
        status="running"
    )
    db.add(export_record)
    db.commit()
    db.refresh(export_record)

    try:
        if export_format == "blender":
            result = await mesh_client.export_blender(mesh.storage_path)
        else:
            result = await mesh_client.export_mesh(mesh.storage_path, export_format)
    except MeshServiceError as exc:
        export_record.status = "failed"
        db.commit()
        status_code = (
            exc.status_code
            if exc.status_code is not None
            and (400 <= exc.status_code < 500 or exc.status_code == 503)
            else 502
        )
        unavailable_messages = {
            "blender": "Blender export unavailable",
            "fbx": "FBX export unavailable",
        }
        message = (
            unavailable_messages.get(export_format, str(exc))
            if status_code == 503
            else str(exc)
        )
        raise HTTPException(status_code=status_code, detail=message) from exc

    export_path = result.get("export_path")
    if not isinstance(export_path, str) or not export_path:
        export_record.status = "failed"
        db.commit()
        raise HTTPException(status_code=502, detail="Mesh service did not return an export_path")

    download_url = f"/mesh-assets/{quote(export_path, safe='/')}"
    export_record.status = "completed"
    export_record.download_url = download_url
    db.commit()
    return api_response(
        status="success",
        message=f"Mesh exported as {export_format.upper()}.",
        data={"job_id": str(export_record.id), "export_job_id": export_record.id, "format": export_format.upper(), "status": "Completed", "download_url": download_url, "export": result}
    )


@router.post(
    "/projects/{project_id}/printing",
    summary="Request a printability report",
    description="Relays a mesh reference to the Mesh layer and stores its report_reference in logs.context_data.",
)
async def request_printability_report(project_id: int, db: Session = Depends(get_db)):
    mesh = _latest_project_mesh(project_id, db)

    try:
        result = await mesh_client.prepare_for_printing(mesh.storage_path)
    except MeshServiceError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc

    report_reference = result.get("report_reference")
    if not isinstance(report_reference, str) or not report_reference.strip():
        raise HTTPException(
            status_code=502,
            detail="Mesh service did not return a report_reference",
        )

    db.add(Log(
        level="INFO",
        source="MESH",
        message="Printability report generated",
        context_data={
            "project_id": project_id,
            "mesh_id": mesh.id,
            "report_reference": report_reference,
        },
    ))
    db.commit()

    return api_response(
        status="success",
        message="Printability report generated",
        data={
            "project_id": project_id,
            "mesh_id": mesh.id,
            "report_reference": report_reference,
            "report": result,
        },
    )


@router.post(
    "/projects/{project_id}/ar",
    summary="Prepare an AR-ready mesh",
    description="Optimizes the latest project mesh and exports a verified GLB for AR.",
)
async def prepare_project_for_ar(
    project_id: int, db: Session = Depends(get_db)
):
    mesh = _latest_project_mesh(project_id, db)

    try:
        result = await mesh_client.prepare_for_ar(mesh.storage_path)
    except MeshServiceError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc

    glb_path = result.get("glb_path")
    if not isinstance(glb_path, str) or not glb_path.strip():
        raise HTTPException(
            status_code=502,
            detail="Mesh service did not return a glb_path",
        )

    db.add(Log(
        level="INFO",
        source="MESH",
        message="AR-ready GLB generated",
        context_data={
            "project_id": project_id,
            "mesh_id": mesh.id,
            "glb_path": glb_path,
        },
    ))
    db.commit()

    return api_response(
        status="success",
        message="AR-ready GLB generated",
        data={
            "project_id": project_id,
            "mesh_id": mesh.id,
            "glb_path": glb_path,
            "download_url": f"/mesh-assets/{quote(glb_path, safe='/')}",
            "report": result,
        },
    )


@router.get("/export/{job_id}/status")
def get_export_status(job_id: str, db: Session = Depends(get_db)):
    try:
        export_id = int(job_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail="Export job not found") from exc

    export_job = db.query(ExportJob).filter(ExportJob.id == export_id).first()
    if not export_job:
        raise HTTPException(status_code=404, detail="Export job not found")

    return api_response(
        status="success",
        message="Job status retrieved",
        data={
            "job_id": str(export_job.id),
            "project_id": export_job.project_id,
            "format": export_job.export_format,
            "status": export_job.status,
            "download_url": export_job.download_url,
        }
    )
