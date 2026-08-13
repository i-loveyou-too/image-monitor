from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

import schemas
from batch_crawler import (
    create_crawl_batch,
    get_active_batch,
    get_latest_batch,
    load_batch,
    retry_failed_batch,
    serialize_batch,
    start_batch_worker,
)
from database import get_db

router = APIRouter(prefix="/crawl-batches", tags=["crawl-batches"])


@router.post("", response_model=schemas.CrawlBatchOut)
def create_batch(payload: schemas.CrawlBatchCreate, db: Session = Depends(get_db)):
    try:
        batch = create_crawl_batch(db, payload.target_ids)
    except RuntimeError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    start_batch_worker(batch.id)
    batch = load_batch(db, batch.id) or batch
    return serialize_batch(batch)


@router.get("/active", response_model=schemas.CrawlBatchOut | None)
def get_active(db: Session = Depends(get_db)):
    batch = get_active_batch(db)
    if batch is None:
        return None
    loaded = load_batch(db, batch.id)
    return serialize_batch(loaded or batch)


@router.get("/latest", response_model=schemas.CrawlBatchOut | None)
def get_latest(db: Session = Depends(get_db)):
    batch = get_latest_batch(db)
    if batch is None:
        return None
    loaded = load_batch(db, batch.id)
    return serialize_batch(loaded or batch)


@router.get("/{batch_id}", response_model=schemas.CrawlBatchOut)
def get_batch(batch_id: str, db: Session = Depends(get_db)):
    batch = load_batch(db, batch_id)
    if batch is None:
        raise HTTPException(status_code=404, detail="Batch not found")
    return serialize_batch(batch)


@router.post("/{batch_id}/retry-failed", response_model=schemas.CrawlBatchOut)
def retry_failed(batch_id: str, db: Session = Depends(get_db)):
    try:
        batch = retry_failed_batch(db, batch_id)
    except RuntimeError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    start_batch_worker(batch.id)
    loaded = load_batch(db, batch.id)
    return serialize_batch(loaded or batch)
