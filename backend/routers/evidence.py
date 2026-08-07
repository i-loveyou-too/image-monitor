from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

import models
from database import get_db
from evidence_files import detail_merged_path, file_response

router = APIRouter(prefix="/evidence", tags=["evidence"])


@router.get("/files/{job_id}/page-full", response_class=FileResponse)
def get_page_full(job_id: str, db: Session = Depends(get_db)):
    job = _get_job(db, job_id)
    return file_response(job.screenshot_path)


@router.get("/files/{job_id}/detail-merged", response_class=FileResponse)
def get_detail_merged(job_id: str, db: Session = Depends(get_db)):
    job = _get_job(db, job_id)
    return file_response(detail_merged_path(job))


@router.get("/files/{job_id}/images/{image_id}", response_class=FileResponse)
def get_collected_image(job_id: str, image_id: str, db: Session = Depends(get_db)):
    image = (
        db.query(models.CollectedImage)
        .filter(
            models.CollectedImage.id == image_id,
            models.CollectedImage.crawl_job_id == job_id,
        )
        .first()
    )
    if not image:
        raise HTTPException(status_code=404, detail="Image not found")
    return file_response(image.storage_path)


def _get_job(db: Session, job_id: str) -> models.CrawlJob:
    job = db.query(models.CrawlJob).filter(models.CrawlJob.id == job_id).first()
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")
    return job
