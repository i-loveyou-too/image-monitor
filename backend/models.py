import uuid
from datetime import datetime

from sqlalchemy import Column, String, DateTime, ForeignKey, Integer, Text
from sqlalchemy.orm import relationship

from database import Base


def gen_uuid():
    return str(uuid.uuid4())


class Seller(Base):
    __tablename__ = "sellers"

    id = Column(String, primary_key=True, default=gen_uuid)
    platform = Column(String, nullable=False)  # naver_smartstore / coupang / 11st / etc
    seller_name = Column(String, nullable=True)
    product_url = Column(Text, nullable=False)
    status = Column(String, default="pending")  # pending / active / archived
    memo = Column(Text, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)

    # Excel row matched by product_url, imported once and preserved as-is.
    source_platform_name = Column(String, nullable=True)
    source_category = Column(String, nullable=True)
    source_seller_name = Column(String, nullable=True)
    source_product_name = Column(String, nullable=True)
    source_image_url = Column(Text, nullable=True)
    source_detection = Column(String, nullable=True)
    source_price = Column(Integer, nullable=True)
    upload_batch_id = Column(String, ForeignKey("upload_batches.id"), nullable=True)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    # Extracted from the live product page DOM on each successful crawl.
    scraped_platform = Column(String, nullable=True)
    scraped_category = Column(String, nullable=True)
    scraped_seller_name = Column(String, nullable=True)
    seller_name_source = Column(String, nullable=True)
    scraped_product_name = Column(String, nullable=True)
    scraped_price = Column(Integer, nullable=True)
    scraped_at = Column(DateTime, nullable=True)

    crawl_jobs = relationship(
        "CrawlJob", back_populates="seller", cascade="all, delete-orphan"
    )
    images = relationship(
        "CollectedImage", back_populates="seller", cascade="all, delete-orphan"
    )
    upload_batch = relationship("UploadBatch", back_populates="sellers")


class UploadBatch(Base):
    __tablename__ = "upload_batches"

    id = Column(String, primary_key=True, default=gen_uuid)
    original_filename = Column(String, nullable=False)
    total_rows = Column(Integer, default=0, nullable=False)
    valid_rows = Column(Integer, default=0, nullable=False)
    duplicate_rows = Column(Integer, default=0, nullable=False)
    invalid_rows = Column(Integer, default=0, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow)

    sellers = relationship("Seller", back_populates="upload_batch")


class CrawlBatch(Base):
    __tablename__ = "crawl_batches"

    id = Column(String, primary_key=True, default=gen_uuid)
    status = Column(String, default="queued", nullable=False)
    total_count = Column(Integer, default=0, nullable=False)
    success_count = Column(Integer, default=0, nullable=False)
    failed_count = Column(Integer, default=0, nullable=False)
    pending_count = Column(Integer, default=0, nullable=False)
    running_count = Column(Integer, default=0, nullable=False)
    started_at = Column(DateTime, nullable=True)
    finished_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)

    items = relationship(
        "CrawlBatchItem",
        back_populates="batch",
        cascade="all, delete-orphan",
        order_by="CrawlBatchItem.order_index",
    )


class CrawlBatchItem(Base):
    __tablename__ = "crawl_batch_items"

    id = Column(String, primary_key=True, default=gen_uuid)
    batch_id = Column(String, ForeignKey("crawl_batches.id"), nullable=False)
    target_id = Column(String, ForeignKey("sellers.id"), nullable=False)
    order_index = Column(Integer, nullable=False)
    status = Column(String, default="pending", nullable=False)
    status_reason = Column(Text, nullable=True)
    crawl_job_id = Column(String, ForeignKey("crawl_jobs.id"), nullable=True)
    started_at = Column(DateTime, nullable=True)
    finished_at = Column(DateTime, nullable=True)

    batch = relationship("CrawlBatch", back_populates="items")
    target = relationship("Seller")
    crawl_job = relationship("CrawlJob")


class CrawlJob(Base):
    __tablename__ = "crawl_jobs"

    id = Column(String, primary_key=True, default=gen_uuid)
    seller_id = Column(String, ForeignKey("sellers.id"), nullable=False)
    status = Column(String, default="pending")
    started_at = Column(DateTime, nullable=True)
    finished_at = Column(DateTime, nullable=True)
    error_message = Column(Text, nullable=True)
    final_page_url = Column(Text, nullable=True)
    screenshot_path = Column(Text, nullable=True)
    status_reason = Column(Text, nullable=True)

    seller = relationship("Seller", back_populates="crawl_jobs")
    images = relationship(
        "CollectedImage", back_populates="crawl_job", cascade="all, delete-orphan"
    )


class CollectedImage(Base):
    __tablename__ = "collected_images"

    id = Column(String, primary_key=True, default=gen_uuid)
    crawl_job_id = Column(String, ForeignKey("crawl_jobs.id"), nullable=False)
    seller_id = Column(String, ForeignKey("sellers.id"), nullable=False)
    source_image_url = Column(Text, nullable=False)
    storage_path = Column(Text, nullable=False)
    image_hash = Column(String, nullable=True)
    sha256_hash = Column(String, nullable=True)
    image_role = Column(String, nullable=True, default="unknown")
    width = Column(Integer, nullable=True)
    height = Column(Integer, nullable=True)
    display_order = Column(Integer, nullable=True)
    collected_at = Column(DateTime, default=datetime.utcnow)

    seller = relationship("Seller", back_populates="images")
    crawl_job = relationship("CrawlJob", back_populates="images")


class SmartstoreSlugCache(Base):
    __tablename__ = "smartstore_slug_cache"

    id = Column(String, primary_key=True, default=gen_uuid)
    platform = Column(String, default="naver_smartstore", nullable=False)
    store_slug = Column(String, nullable=False)
    seller_name = Column(String, nullable=True)
    channel_name = Column(String, nullable=True)
    channel_no = Column(Integer, nullable=True)
    account_no = Column(Integer, nullable=True)
    verified_product_id = Column(String, nullable=True)
    verified_url = Column(Text, nullable=True)
    source = Column(String, default="preloaded_state", nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow)
