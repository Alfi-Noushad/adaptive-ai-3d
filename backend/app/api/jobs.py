from fastapi import APIRouter, HTTPException

from app.core.response import api_response
from app.jobs.queue import get_job_status

router = APIRouter(tags=["Pipeline jobs"])


@router.get(
    "/jobs/{job_id}",
    summary="Get pipeline progress",
    description="Returns job status, current stage, percentage, estimated remaining seconds, and progress logs.",
)
def job_status(job_id: str):
    job = get_job_status(job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="Job not found in this backend process.")
    return api_response(status="success", message="Pipeline job status retrieved", data=job)
