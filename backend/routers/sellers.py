import os
import threading
from datetime import datetime, timedelta
from urllib.parse import urlparse

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

import models
import schemas
from database import get_db
from crawler import run_crawl
from evidence_files import detail_merged_url, image_url, metadata_url, page_full_url
from seller_meta import import_source_metadata_if_needed
from storage_naming import (
    delete_seller_storage,
    delete_storage_paths,
    resolve_display,
    resolve_display_price,
)

router = APIRouter(prefix="/sellers", tags=["sellers"])

MARKETPLACE_CLOUDFLARE_REASONS = {
    "auction": "auction_cloudflare_challenge",
    "gmarket": "gmarket_cloudflare_challenge",
}
MARKETPLACE_RETRY_COOLDOWN_MINUTES = 15
MARKETPLACE_MIN_INTERVAL_SECONDS = 60
_MARKETPLACE_RUN_LOCKS = {
    "auction": threading.Lock(),
    "gmarket": threading.Lock(),
}


def _seller_to_out(seller: models.Seller) -> schemas.SellerOut:
    out = schemas.SellerOut.model_validate(seller)
    out.display_platform = resolve_display(seller, "platform")
    out.display_category = resolve_display(seller, "category")
    out.display_seller_name = resolve_display(seller, "seller_name")
    out.display_product_name = resolve_display(seller, "product_name")
    out.display_price = resolve_display_price(seller)
    return out


def _job_to_out(job: models.CrawlJob) -> schemas.CrawlJobOut:
    out = schemas.CrawlJobOut.model_validate(job)
    out.screenshot_path = None
    out.page_full_url = page_full_url(job)
    out.detail_merged_url = detail_merged_url(job)
    out.metadata_url = metadata_url(job)
    return out


def _image_to_out(image: models.CollectedImage) -> schemas.CollectedImageOut:
    out = schemas.CollectedImageOut.model_validate(image)
    out.storage_path = None
    out.image_url = image_url(image)
    return out


@router.post("", response_model=schemas.SellerOut)
def create_seller(payload: schemas.SellerCreate, db: Session = Depends(get_db)):
    seller = models.Seller(**payload.model_dump())
    db.add(seller)
    db.commit()
    db.refresh(seller)
    if import_source_metadata_if_needed(seller):
        db.commit()
        db.refresh(seller)
    return _seller_to_out(seller)


@router.get("", response_model=list[schemas.SellerOut])
def list_sellers(db: Session = Depends(get_db)):
    sellers = db.query(models.Seller).order_by(models.Seller.created_at.desc()).all()
    return [_seller_to_out(seller) for seller in sellers]


@router.get("/{seller_id}", response_model=schemas.SellerOut)
def get_seller(seller_id: str, db: Session = Depends(get_db)):
    seller = db.query(models.Seller).filter(models.Seller.id == seller_id).first()
    if not seller:
        raise HTTPException(status_code=404, detail="Seller not found")
    return _seller_to_out(seller)


@router.delete("/{seller_id}")
def delete_seller(seller_id: str, db: Session = Depends(get_db)):
    seller = db.query(models.Seller).filter(models.Seller.id == seller_id).first()
    if not seller:
        raise HTTPException(status_code=404, detail="Seller not found")
    image_paths = [
        row[0]
        for row in db.query(models.CollectedImage.storage_path)
        .filter(models.CollectedImage.seller_id == seller_id)
        .all()
    ]
    screenshot_paths = [
        row[0]
        for row in db.query(models.CrawlJob.screenshot_path)
        .filter(models.CrawlJob.seller_id == seller_id)
        .all()
        if row[0]
    ]
    db.delete(seller)
    db.commit()
    delete_storage_paths(image_paths + screenshot_paths)
    storage_root = os.path.join(os.path.dirname(__file__), "..", "storage")
    delete_seller_storage(os.path.abspath(storage_root), seller_id)
    return {"ok": True}


@router.post("/{seller_id}/crawl", response_model=schemas.CrawlJobOut)
def trigger_crawl(seller_id: str, db: Session = Depends(get_db)):
    seller = db.query(models.Seller).filter(models.Seller.id == seller_id).first()
    if not seller:
        raise HTTPException(status_code=404, detail="Seller not found")
    platform = _marketplace_platform(seller.product_url)
    run_lock = _MARKETPLACE_RUN_LOCKS.get(platform) if platform else None
    if run_lock is not None and not run_lock.acquire(blocking=False):
        raise HTTPException(
            status_code=429,
            detail=f"{platform.title()} crawl is already running. Retry later.",
            headers={"Retry-After": str(MARKETPLACE_MIN_INTERVAL_SECONDS)},
        )
    try:
        _raise_if_marketplace_retry_blocked(db, seller)
        job = run_crawl(db, seller)
        return _job_to_out(job)
    finally:
        if run_lock is not None:
            run_lock.release()


@router.get("/{seller_id}/images", response_model=list[schemas.CollectedImageOut])
def list_images(seller_id: str, db: Session = Depends(get_db)):
    images = (
        db.query(models.CollectedImage)
        .filter(models.CollectedImage.seller_id == seller_id)
        .order_by(models.CollectedImage.collected_at.desc())
        .all()
    )
    return [_image_to_out(image) for image in images]


@router.get("/{seller_id}/jobs", response_model=list[schemas.CrawlJobSummary])
def list_seller_jobs(seller_id: str, db: Session = Depends(get_db)):
    seller = db.query(models.Seller).filter(models.Seller.id == seller_id).first()
    if not seller:
        raise HTTPException(status_code=404, detail="Seller not found")
    jobs = (
        db.query(models.CrawlJob)
        .filter(models.CrawlJob.seller_id == seller_id)
        .order_by(models.CrawlJob.started_at.desc())
        .all()
    )
    results = []
    for job in jobs:
        images = (
            db.query(models.CollectedImage.image_role)
            .filter(models.CollectedImage.crawl_job_id == job.id)
            .all()
        )
        roles = [row[0] or "unknown" for row in images]
        results.append(
            schemas.CrawlJobSummary(
                id=job.id,
                seller_id=job.seller_id,
                status=job.status,
                status_reason=job.status_reason,
                started_at=job.started_at,
                finished_at=job.finished_at,
                final_page_url=job.final_page_url,
                screenshot_path=None,
                page_full_url=page_full_url(job),
                detail_merged_url=detail_merged_url(job),
                metadata_url=metadata_url(job),
                collected_image_count=len(roles),
                main_image_count=sum(1 for role in roles if role == "main"),
                detail_image_count=sum(1 for role in roles if role == "detail"),
            )
        )
    return results


def _raise_if_marketplace_retry_blocked(db: Session, seller: models.Seller) -> None:
    platform = _marketplace_platform(seller.product_url)
    if platform is None:
        return

    now = datetime.utcnow()
    cutoff = now - timedelta(minutes=MARKETPLACE_RETRY_COOLDOWN_MINUTES)
    latest_same_seller = (
        db.query(models.CrawlJob)
        .filter(models.CrawlJob.seller_id == seller.id)
        .order_by(models.CrawlJob.started_at.desc())
        .first()
    )
    if _is_recent_marketplace_challenge(latest_same_seller, platform, cutoff):
        raise HTTPException(
            status_code=429,
            detail=(
                f"{platform.title()} Cloudflare challenge was detected recently for this URL. "
                f"Retry after {MARKETPLACE_RETRY_COOLDOWN_MINUTES} minutes."
            ),
            headers={"Retry-After": str(MARKETPLACE_RETRY_COOLDOWN_MINUTES * 60)},
        )

    host_token = "auction.co.kr" if platform == "auction" else "gmarket.co.kr"
    recent_jobs = (
        db.query(models.CrawlJob)
        .join(models.Seller, models.Seller.id == models.CrawlJob.seller_id)
        .filter(models.CrawlJob.started_at >= cutoff)
        .filter(models.Seller.product_url.ilike(f"%{host_token}%"))
        .order_by(models.CrawlJob.started_at.desc())
        .limit(2)
        .all()
    )
    if len(recent_jobs) == 2 and all(
        _is_recent_marketplace_challenge(job, platform, cutoff) for job in recent_jobs
    ):
        raise HTTPException(
            status_code=429,
            detail=(
                f"{platform.title()} jobs are consecutively blocked by Cloudflare. "
                f"Retry after {MARKETPLACE_RETRY_COOLDOWN_MINUTES} minutes."
            ),
            headers={"Retry-After": str(MARKETPLACE_RETRY_COOLDOWN_MINUTES * 60)},
        )

    latest_platform_job = recent_jobs[0] if recent_jobs else None
    if latest_platform_job and latest_platform_job.started_at:
        elapsed = (now - latest_platform_job.started_at).total_seconds()
        if elapsed < MARKETPLACE_MIN_INTERVAL_SECONDS:
            retry_after = max(1, int(MARKETPLACE_MIN_INTERVAL_SECONDS - elapsed))
            raise HTTPException(
                status_code=429,
                detail=f"{platform.title()} requests are rate-limited. Retry later.",
                headers={"Retry-After": str(retry_after)},
            )


def _is_recent_marketplace_challenge(
    job: models.CrawlJob | None, platform: str, cutoff: datetime
) -> bool:
    return bool(
        job
        and job.started_at
        and job.started_at >= cutoff
        and job.status == "blocked"
        and job.status_reason == MARKETPLACE_CLOUDFLARE_REASONS[platform]
    )


def _marketplace_platform(url: str | None) -> str | None:
    host = (urlparse(url or "").hostname or "").lower()
    if "auction.co.kr" in host:
        return "auction"
    if "gmarket.co.kr" in host:
        return "gmarket"
    return None
