import json
import os
from typing import Any

from fastapi import HTTPException
from fastapi.responses import FileResponse

import models

STORAGE_ROOT = os.path.realpath(os.path.join(os.path.dirname(__file__), "storage"))


def page_full_url(job: models.CrawlJob) -> str | None:
    return f"/evidence/files/{job.id}/page-full" if _is_existing_storage_file(job.screenshot_path) else None


def detail_merged_url(job: models.CrawlJob) -> str | None:
    path = detail_merged_path(job)
    return f"/evidence/files/{job.id}/detail-merged" if _is_existing_storage_file(path) else None


def metadata_url(job: models.CrawlJob) -> str | None:
    path = metadata_path(job)
    return f"/jobs/{job.id}/metadata" if _is_existing_storage_file(path) else None


def image_url(image: models.CollectedImage) -> str | None:
    if not _is_existing_storage_file(image.storage_path):
        return None
    return f"/evidence/files/{image.crawl_job_id}/images/{image.id}"


def detail_merged_path(job: models.CrawlJob) -> str | None:
    job_dir = job_storage_dir(job)
    return os.path.join(job_dir, "detail_merged.png") if job_dir else None


def metadata_path(job: models.CrawlJob) -> str | None:
    job_dir = job_storage_dir(job)
    return os.path.join(job_dir, "metadata.json") if job_dir else None


def job_storage_dir(job: models.CrawlJob) -> str | None:
    if job.screenshot_path:
        return os.path.dirname(job.screenshot_path)
    for image in getattr(job, "images", []) or []:
        if image.storage_path:
            return os.path.dirname(os.path.dirname(image.storage_path))
    return None


def file_response(path: str | None) -> FileResponse:
    safe_path = require_existing_storage_file(path)
    return FileResponse(safe_path)


def read_metadata(path: str | None) -> dict[str, Any]:
    safe_path = require_existing_storage_file(path)
    try:
        with open(safe_path, "r", encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, ValueError):
        raise HTTPException(status_code=404, detail="Metadata not found")
    if not isinstance(data, dict):
        raise HTTPException(status_code=404, detail="Metadata not found")
    return data


def require_existing_storage_file(path: str | None) -> str:
    if not _is_existing_storage_file(path):
        raise HTTPException(status_code=404, detail="Evidence file not found")
    return os.path.realpath(path or "")


def _is_existing_storage_file(path: str | None) -> bool:
    if not path:
        return False
    real_path = os.path.realpath(path)
    try:
        common = os.path.commonpath([STORAGE_ROOT, real_path])
    except ValueError:
        return False
    return common == STORAGE_ROOT and os.path.isfile(real_path)
