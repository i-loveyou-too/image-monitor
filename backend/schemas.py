from datetime import datetime
from typing import Optional

from pydantic import BaseModel


class SellerCreate(BaseModel):
    platform: str
    product_url: str
    seller_name: Optional[str] = None
    memo: Optional[str] = None


class SellerOut(BaseModel):
    id: str
    platform: str
    product_url: str
    seller_name: Optional[str]
    status: str
    memo: Optional[str]
    created_at: datetime

    # Excel row matched by product_url, imported once and preserved as-is.
    source_platform_name: Optional[str] = None
    source_category: Optional[str] = None
    source_seller_name: Optional[str] = None
    source_product_name: Optional[str] = None
    source_image_url: Optional[str] = None
    source_detection: Optional[str] = None
    source_price: Optional[int] = None
    upload_batch_id: Optional[str] = None
    updated_at: Optional[datetime] = None

    # Extracted from the live product page DOM on the most recent successful crawl.
    scraped_platform: Optional[str] = None
    scraped_category: Optional[str] = None
    scraped_seller_name: Optional[str] = None
    seller_name_source: Optional[str] = None
    scraped_product_name: Optional[str] = None
    scraped_price: Optional[int] = None
    scraped_at: Optional[datetime] = None

    # Final display values: scraped_* if present, else source_* (falls back
    # further to existing seller fields / a URL-derived label where applicable).
    display_platform: Optional[str] = None
    display_category: Optional[str] = None
    display_seller_name: Optional[str] = None
    display_product_name: Optional[str] = None
    display_price: Optional[int] = None

    class Config:
        from_attributes = True


class ImportPreviewRow(BaseModel):
    row_number: int
    status: str
    status_label: str
    platform: Optional[str] = None
    seller_name: Optional[str] = None
    product_name: Optional[str] = None
    product_url: Optional[str] = None
    image_url: Optional[str] = None
    detection: Optional[str] = None
    price: Optional[int] = None
    source_platform_name: Optional[str] = None
    reason: Optional[str] = None


class ImportPreviewSummary(BaseModel):
    total_rows: int
    new_rows: int
    duplicate_rows: int
    invalid_rows: int


class ImportPreviewOut(BaseModel):
    original_filename: str
    summary: ImportPreviewSummary
    rows: list[ImportPreviewRow]


class ImportConfirmIn(BaseModel):
    original_filename: str
    rows: list[ImportPreviewRow]


class ImportConfirmOut(BaseModel):
    batch_id: str
    inserted_rows: int
    duplicate_rows: int
    invalid_rows: int
    sellers: list[SellerOut]


class CrawlBatchCreate(BaseModel):
    target_ids: list[str]


class CrawlBatchTargetOut(BaseModel):
    id: str
    platform: str
    product_url: str
    seller_name: Optional[str] = None
    display_platform: Optional[str] = None
    display_seller_name: Optional[str] = None
    display_product_name: Optional[str] = None


class CrawlBatchItemOut(BaseModel):
    id: str
    batch_id: str
    target_id: str
    order_index: int
    status: str
    status_reason: Optional[str] = None
    status_label: str
    reason_label: Optional[str] = None
    crawl_job_id: Optional[str] = None
    started_at: Optional[datetime] = None
    finished_at: Optional[datetime] = None
    target: Optional[CrawlBatchTargetOut] = None

    class Config:
        from_attributes = True


class CrawlBatchOut(BaseModel):
    id: str
    status: str
    status_label: str
    total_count: int
    success_count: int
    failed_count: int
    pending_count: int
    running_count: int
    completed_count: int
    progress_percent: int
    started_at: Optional[datetime] = None
    finished_at: Optional[datetime] = None
    created_at: datetime
    current_item: Optional[CrawlBatchItemOut] = None
    items: list[CrawlBatchItemOut]

    class Config:
        from_attributes = True


class CrawlJobOut(BaseModel):
    id: str
    seller_id: str
    status: str
    started_at: Optional[datetime]
    finished_at: Optional[datetime]
    error_message: Optional[str]
    final_page_url: Optional[str]
    screenshot_path: Optional[str]
    status_reason: Optional[str]
    page_full_url: Optional[str] = None
    detail_merged_url: Optional[str] = None
    metadata_url: Optional[str] = None

    class Config:
        from_attributes = True


class CrawlJobSummary(BaseModel):
    id: str
    seller_id: str
    status: str
    status_reason: Optional[str]
    started_at: Optional[datetime]
    finished_at: Optional[datetime]
    final_page_url: Optional[str]
    screenshot_path: Optional[str]
    page_full_url: Optional[str] = None
    detail_merged_url: Optional[str] = None
    metadata_url: Optional[str] = None
    collected_image_count: int
    main_image_count: int
    detail_image_count: int

    class Config:
        from_attributes = True


class CollectedImageOut(BaseModel):
    id: str
    source_image_url: str
    storage_path: Optional[str] = None
    image_url: Optional[str] = None
    image_hash: Optional[str]
    sha256_hash: Optional[str]
    image_role: Optional[str]
    width: Optional[int]
    height: Optional[int]
    display_order: Optional[int]
    collected_at: datetime

    class Config:
        from_attributes = True
