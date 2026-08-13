import os

from sqlalchemy import create_engine, inspect
from sqlalchemy.orm import sessionmaker, declarative_base

try:
    from dotenv import load_dotenv
except ImportError:
    load_dotenv = None

if load_dotenv:
    load_dotenv()

DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///./image_monitor.db")

connect_args = {"check_same_thread": False} if DATABASE_URL.startswith("sqlite") else {}
engine = create_engine(DATABASE_URL, connect_args=connect_args)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()


def init_database():
    from models import CrawlBatch, CrawlBatchItem, CrawlJob, CollectedImage, Seller, SmartstoreSlugCache, UploadBatch  # noqa: F401

    Base.metadata.create_all(bind=engine)
    with engine.begin() as conn:
        _ensure_column(conn, "crawl_jobs", "final_page_url", "TEXT")
        _ensure_column(conn, "crawl_jobs", "screenshot_path", "TEXT")
        _ensure_column(conn, "crawl_jobs", "status_reason", "TEXT")
        _ensure_column(conn, "collected_images", "sha256_hash", "VARCHAR")
        _ensure_column(conn, "collected_images", "image_role", "VARCHAR")
        _ensure_column(conn, "collected_images", "display_order", "INTEGER")
        _ensure_column(conn, "sellers", "source_platform_name", "VARCHAR")
        _ensure_column(conn, "sellers", "source_category", "VARCHAR")
        _ensure_column(conn, "sellers", "source_seller_name", "VARCHAR")
        _ensure_column(conn, "sellers", "source_product_name", "VARCHAR")
        _ensure_column(conn, "sellers", "source_image_url", "TEXT")
        _ensure_column(conn, "sellers", "source_detection", "VARCHAR")
        _ensure_column(conn, "sellers", "source_price", "INTEGER")
        _ensure_column(conn, "sellers", "upload_batch_id", "VARCHAR")
        _ensure_column(conn, "sellers", "updated_at", "DATETIME")
        _ensure_column(conn, "sellers", "scraped_platform", "VARCHAR")
        _ensure_column(conn, "sellers", "scraped_category", "VARCHAR")
        _ensure_column(conn, "sellers", "scraped_seller_name", "VARCHAR")
        _ensure_column(conn, "sellers", "seller_name_source", "VARCHAR")
        _ensure_column(conn, "sellers", "scraped_product_name", "VARCHAR")
        _ensure_column(conn, "sellers", "scraped_price", "INTEGER")
        _ensure_column(conn, "sellers", "scraped_at", "DATETIME")
        _ensure_column(conn, "smartstore_slug_cache", "platform", "VARCHAR")
        _ensure_column(conn, "smartstore_slug_cache", "store_slug", "VARCHAR")
        _ensure_column(conn, "smartstore_slug_cache", "seller_name", "VARCHAR")
        _ensure_column(conn, "smartstore_slug_cache", "channel_name", "VARCHAR")
        _ensure_column(conn, "smartstore_slug_cache", "channel_no", "INTEGER")
        _ensure_column(conn, "smartstore_slug_cache", "account_no", "INTEGER")
        _ensure_column(conn, "smartstore_slug_cache", "verified_product_id", "VARCHAR")
        _ensure_column(conn, "smartstore_slug_cache", "verified_url", "TEXT")
        _ensure_column(conn, "smartstore_slug_cache", "source", "VARCHAR")
        _ensure_column(conn, "smartstore_slug_cache", "created_at", "DATETIME")
        _ensure_column(conn, "smartstore_slug_cache", "updated_at", "DATETIME")


def _ensure_column(conn, table_name: str, column_name: str, column_type: str):
    if conn.dialect.name == "sqlite":
        rows = conn.exec_driver_sql(f"PRAGMA table_info({table_name})").fetchall()
        existing = {row[1] for row in rows}
    else:
        existing = {col["name"] for col in inspect(conn).get_columns(table_name)}
    if column_name in existing:
        return
    sql_type = "TIMESTAMP" if conn.dialect.name == "postgresql" and column_type == "DATETIME" else column_type
    conn.exec_driver_sql(
        f"ALTER TABLE {table_name} ADD COLUMN {column_name} {sql_type}"
    )


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
