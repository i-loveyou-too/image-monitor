from __future__ import annotations

import threading
from datetime import datetime
from typing import Callable

from sqlalchemy.orm import Session, joinedload

import models
import schemas
from crawler import run_crawl
from database import SessionLocal
from storage_naming import resolve_display

ACTIVE_BATCH_STATUSES = {"queued", "running"}
TERMINAL_ITEM_STATUSES = {"success", "failed"}
CONCURRENCY = 1

_worker_lock = threading.Lock()


def create_crawl_batch(db: Session, target_ids: list[str]) -> models.CrawlBatch:
    unique_target_ids = list(dict.fromkeys(target_ids))
    if not unique_target_ids:
        raise ValueError("수집할 항목을 선택해주세요.")

    active = get_active_batch(db)
    if active is not None:
        raise RuntimeError("현재 수집 작업이 진행 중입니다. 완료 후 새 작업을 실행해주세요.")

    targets = db.query(models.Seller).filter(models.Seller.id.in_(unique_target_ids)).all()
    found = {target.id for target in targets}
    missing = [target_id for target_id in unique_target_ids if target_id not in found]
    if missing:
        raise ValueError("존재하지 않는 수집 대상이 포함되어 있습니다.")

    batch = models.CrawlBatch(
        status="queued",
        total_count=len(unique_target_ids),
        pending_count=len(unique_target_ids),
    )
    db.add(batch)
    db.flush()

    for index, target_id in enumerate(unique_target_ids, start=1):
        db.add(
            models.CrawlBatchItem(
                batch_id=batch.id,
                target_id=target_id,
                order_index=index,
                status="pending",
            )
        )
    db.commit()
    db.refresh(batch)
    return batch


def start_batch_worker(batch_id: str) -> None:
    thread = threading.Thread(target=run_batch_worker, args=(batch_id,), daemon=True)
    thread.start()


def run_batch_worker(
    batch_id: str,
    *,
    crawl_fn: Callable[[Session, models.Seller], models.CrawlJob] = run_crawl,
) -> None:
    if not _worker_lock.acquire(blocking=False):
        _mark_batch_failed(batch_id, "다른 batch worker가 이미 실행 중입니다.")
        return
    try:
        db = SessionLocal()
        try:
            _run_batch(db, batch_id, crawl_fn)
        finally:
            db.close()
    finally:
        _worker_lock.release()


def get_active_batch(db: Session) -> models.CrawlBatch | None:
    return (
        db.query(models.CrawlBatch)
        .filter(models.CrawlBatch.status.in_(ACTIVE_BATCH_STATUSES))
        .order_by(models.CrawlBatch.created_at.desc())
        .first()
    )


def get_latest_batch(db: Session) -> models.CrawlBatch | None:
    return (
        db.query(models.CrawlBatch)
        .order_by(models.CrawlBatch.created_at.desc())
        .first()
    )


def serialize_batch(batch: models.CrawlBatch) -> schemas.CrawlBatchOut:
    items = sorted(batch.items, key=lambda item: item.order_index)
    item_out = [_serialize_item(item) for item in items]
    current = next((item for item in item_out if item.status == "running"), None)
    completed = batch.success_count + batch.failed_count
    progress = int((completed / batch.total_count) * 100) if batch.total_count else 0
    return schemas.CrawlBatchOut(
        id=batch.id,
        status=batch.status,
        status_label=_batch_status_label(batch.status),
        total_count=batch.total_count,
        success_count=batch.success_count,
        failed_count=batch.failed_count,
        pending_count=batch.pending_count,
        running_count=batch.running_count,
        completed_count=completed,
        progress_percent=progress,
        started_at=batch.started_at,
        finished_at=batch.finished_at,
        created_at=batch.created_at,
        current_item=current,
        items=item_out,
    )


def load_batch(db: Session, batch_id: str) -> models.CrawlBatch | None:
    return (
        db.query(models.CrawlBatch)
        .options(joinedload(models.CrawlBatch.items).joinedload(models.CrawlBatchItem.target))
        .filter(models.CrawlBatch.id == batch_id)
        .first()
    )


def retry_failed_batch(db: Session, batch_id: str) -> models.CrawlBatch:
    batch = load_batch(db, batch_id)
    if batch is None:
        raise ValueError("Batch를 찾지 못했습니다.")
    failed_target_ids = [item.target_id for item in batch.items if item.status == "failed"]
    if not failed_target_ids:
        raise ValueError("다시 수집할 실패 항목이 없습니다.")
    return create_crawl_batch(db, failed_target_ids)


def _run_batch(
    db: Session,
    batch_id: str,
    crawl_fn: Callable[[Session, models.Seller], models.CrawlJob],
) -> None:
    batch = db.query(models.CrawlBatch).filter(models.CrawlBatch.id == batch_id).first()
    if batch is None:
        return
    batch.status = "running"
    batch.started_at = datetime.utcnow()
    _recount(batch)
    db.commit()

    pending_items = (
        db.query(models.CrawlBatchItem)
        .filter(models.CrawlBatchItem.batch_id == batch_id)
        .order_by(models.CrawlBatchItem.order_index.asc())
        .all()
    )
    for item in pending_items:
        if item.status != "pending":
            continue
        item.status = "running"
        item.started_at = datetime.utcnow()
        item.status_reason = None
        _recount(batch)
        db.commit()

        try:
            seller = db.query(models.Seller).filter(models.Seller.id == item.target_id).first()
            if seller is None:
                raise RuntimeError("수집 대상을 찾지 못했습니다.")
            job = crawl_fn(db, seller)
            item.crawl_job_id = job.id
            item.finished_at = datetime.utcnow()
            item.status_reason = job.status_reason or job.error_message
            item.status = "success" if job.status == "success" else "failed"
        except Exception as exc:
            item.status = "failed"
            item.status_reason = _short_error(str(exc))
            item.finished_at = datetime.utcnow()
        _recount(batch)
        db.commit()

    batch.finished_at = datetime.utcnow()
    _recount(batch)
    if batch.failed_count == 0:
        batch.status = "completed"
    elif batch.success_count > 0:
        batch.status = "completed_with_errors"
    else:
        batch.status = "failed"
    db.commit()


def _mark_batch_failed(batch_id: str, reason: str) -> None:
    db = SessionLocal()
    try:
        batch = db.query(models.CrawlBatch).filter(models.CrawlBatch.id == batch_id).first()
        if batch is None:
            return
        batch.status = "failed"
        batch.finished_at = datetime.utcnow()
        for item in batch.items:
            if item.status in {"pending", "running"}:
                item.status = "failed"
                item.status_reason = reason
                item.finished_at = datetime.utcnow()
        _recount(batch)
        db.commit()
    finally:
        db.close()


def _recount(batch: models.CrawlBatch) -> None:
    items = list(batch.items)
    batch.total_count = len(items)
    batch.success_count = sum(1 for item in items if item.status == "success")
    batch.failed_count = sum(1 for item in items if item.status == "failed")
    batch.pending_count = sum(1 for item in items if item.status == "pending")
    batch.running_count = sum(1 for item in items if item.status == "running")


def _serialize_item(item: models.CrawlBatchItem) -> schemas.CrawlBatchItemOut:
    target = item.target
    target_out = None
    if target is not None:
        target_out = schemas.CrawlBatchTargetOut(
            id=target.id,
            platform=target.platform,
            product_url=target.product_url,
            seller_name=target.seller_name,
            display_platform=resolve_display(target, "platform"),
            display_seller_name=resolve_display(target, "seller_name"),
            display_product_name=resolve_display(target, "product_name"),
        )
    return schemas.CrawlBatchItemOut(
        id=item.id,
        batch_id=item.batch_id,
        target_id=item.target_id,
        order_index=item.order_index,
        status=item.status,
        status_reason=item.status_reason,
        status_label=_item_status_label(item.status),
        reason_label=humanize_batch_reason(item.status_reason),
        crawl_job_id=item.crawl_job_id,
        started_at=item.started_at,
        finished_at=item.finished_at,
        target=target_out,
    )


def humanize_batch_reason(reason: str | None) -> str | None:
    if not reason:
        return None
    lowered = reason.lower()
    if "login" in lowered or "nid" in lowered or "로그인" in reason:
        return "로그인 필요"
    if "captcha" in lowered or "challenge" in lowered or "cloudflare" in lowered:
        return "사람 확인 필요"
    if "blocked" in lowered or "waf" in lowered or "access denied" in lowered:
        return "접근 차단"
    if "not_found" in lowered or "404" in lowered:
        return "상품 없음"
    if "timeout" in lowered or "timed out" in lowered:
        return "시간 초과"
    if "no_valid_product_images" in lowered or "no_images" in lowered:
        return "이미지 없음"
    if "crawl_exception" in lowered:
        return "수집 실패"
    if reason.startswith("saved_valid_images:"):
        return "수집 완료"
    return _short_error(reason)


def _item_status_label(status: str) -> str:
    return {
        "pending": "수집 대기",
        "running": "수집 중",
        "success": "완료",
        "failed": "실패",
    }.get(status, status)


def _batch_status_label(status: str) -> str:
    return {
        "queued": "대기 중",
        "running": "수집 중",
        "completed": "수집 완료",
        "completed_with_errors": "일부 실패",
        "failed": "실패",
    }.get(status, status)


def _short_error(value: str) -> str:
    first_line = value.splitlines()[0].strip()
    return first_line[:160] if first_line else "수집 실패"
