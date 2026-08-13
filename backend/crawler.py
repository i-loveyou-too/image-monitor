from __future__ import annotations

import hashlib
import io
import os
import shutil
import tempfile
from datetime import datetime

import imagehash
import requests
from PIL import Image
from sqlalchemy.orm import Session

import models
from adapters.registry import get_adapter_for_url
from crawl_detection import detect_blocked_page
from seller_meta import apply_scraped_meta, import_source_metadata_if_needed
from smartstore_slug_cache import (
    extract_product_id,
    resolve_smartstore_url,
    save_slug_cache_from_debug,
)
from storage_naming import (
    resolve_job_storage_dir,
    resolve_seller_storage_dir,
    write_metadata_json,
)

STORAGE_DIR = os.path.join(os.path.dirname(__file__), "storage")
_SCREENSHOT_FILENAME = "page_full.png"
HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/124.0.0.0 Safari/537.36"
    )
}


def run_crawl(db: Session, seller: models.Seller) -> models.CrawlJob:
    if import_source_metadata_if_needed(seller):
        db.commit()
        db.refresh(seller)

    job = models.CrawlJob(
        seller_id=seller.id,
        status="running",
        started_at=datetime.utcnow(),
    )
    db.add(job)
    db.commit()
    db.refresh(job)

    os.makedirs(STORAGE_DIR, exist_ok=True)
    tmp_dir = tempfile.mkdtemp(prefix="_crawl_tmp_", dir=STORAGE_DIR)
    job_dir = None

    try:
        adapter = get_adapter_for_url(seller.product_url)
        crawl_url = seller.product_url
        requested_product_id = extract_product_id(seller.product_url)
        seller_lookup_name = (
            seller.source_seller_name
            or seller.scraped_seller_name
            or seller.seller_name
        )
        smartstore_resolution = None
        if hasattr(adapter, "crawl_seller"):
            smartstore_resolution = resolve_smartstore_url(
                db,
                seller.product_url,
                seller_name=seller_lookup_name,
            )
            crawl_url = smartstore_resolution.resolved_url
        # Adapter visits the URL once and both extracts page meta and takes the
        # screenshot in that same browser session; the screenshot lands in tmp_dir
        # since we don't know the final storage folder name until after scraped_*
        # is updated below.
        if hasattr(adapter, "crawl_seller"):
            artifacts = adapter.crawl_seller(
                crawl_url,
                artifact_dir=tmp_dir,
                seller_name=seller_lookup_name,
                product_id=requested_product_id,
            )
            artifacts.debug["smartstore_slug_resolution"] = (
                smartstore_resolution.__dict__ if smartstore_resolution else None
            )
        else:
            artifacts = adapter.crawl(seller.product_url, artifact_dir=tmp_dir)

        job.final_page_url = artifacts.final_page_url
        _attach_artifact_metadata(job, artifacts, main_count=0, detail_count=0)
        learned_cache = None
        if hasattr(adapter, "crawl_seller"):
            learned_cache = save_slug_cache_from_debug(
                db,
                debug=artifacts.debug,
                requested_product_id=requested_product_id,
                expected_seller_name=seller_lookup_name,
                final_url=artifacts.final_page_url,
            )
            if learned_cache is not None:
                artifacts.debug["smartstore_slug_cache_saved"] = True
                db.commit()
            else:
                artifacts.debug["smartstore_slug_cache_saved"] = False

        # An adapter can set artifacts.status_reason when it already knows
        # precisely why it's blocked (e.g. a Cloudflare challenge that never
        # cleared, or a Naver login/captcha redirect it waited out itself).
        # No existing adapter populates this field, so this is a no-op for
        # them; detect_blocked_page() remains the sole decision-maker there.
        adapter_reason = artifacts.status_reason
        detected_blocked_reason = detect_blocked_page(
            artifacts.final_page_url,
            artifacts.page_title,
            artifacts.page_content,
        )
        blocked_reason = detected_blocked_reason
        if adapter_reason and not _is_product_dom_failure(adapter_reason):
            blocked_reason = adapter_reason

        if not blocked_reason and apply_scraped_meta(seller, artifacts):
            db.commit()
            db.refresh(seller)

        # Folder name is resolved AFTER scraped_* so a successful extraction is
        # reflected immediately; on a blocked/failed run scraped_* is untouched and
        # resolve_seller_storage_dir naturally falls back to source_*/URL-derived
        # values instead.
        seller_dir = resolve_seller_storage_dir(STORAGE_DIR, seller)
        job_dir = resolve_job_storage_dir(seller_dir, job.started_at or datetime.utcnow())
        images_dir = os.path.join(job_dir, "images")
        os.makedirs(images_dir, exist_ok=True)
        job.screenshot_path = _relocate_screenshot(artifacts.screenshot_path, job_dir)

        if blocked_reason:
            job.status = "blocked"
            job.status_reason = blocked_reason
            job.finished_at = datetime.utcnow()
            _attach_artifact_metadata(job, artifacts, main_count=0, detail_count=0)
            write_metadata_json(job_dir, seller=seller, job=job)
            db.commit()
            db.refresh(job)
            return job

        if adapter_reason:
            job.status = "failed"
            job.status_reason = adapter_reason
            job.finished_at = datetime.utcnow()
            _attach_artifact_metadata(job, artifacts, main_count=0, detail_count=0)
            write_metadata_json(job_dir, seller=seller, job=job)
            db.commit()
            db.refresh(job)
            return job

        saved_count = 0
        role_counters: dict[str, int] = {}
        detail_entries: list[tuple[int, str]] = []
        for idx, image in enumerate(artifacts.images):
            if _looks_like_non_product_image(image.url):
                continue
            try:
                resp = requests.get(image.url, headers=HEADERS, timeout=30)
                resp.raise_for_status()
                content = resp.content

                img = Image.open(io.BytesIO(content))
                width, height = img.size
                if width <= 1 or height <= 1:
                    continue

                phash = str(imagehash.phash(img))
                sha256_hash = hashlib.sha256(content).hexdigest()

                role = image.role or "unknown"
                ext = _guess_ext(image.url, img.format)
                role_counters[role] = role_counters.get(role, 0) + 1
                filename = f"{role}_{role_counters[role]:03d}{ext}"
                filepath = os.path.join(images_dir, filename)
                with open(filepath, "wb") as f:
                    f.write(content)

                display_order = idx + 1
                record = models.CollectedImage(
                    crawl_job_id=job.id,
                    seller_id=seller.id,
                    source_image_url=image.url,
                    storage_path=filepath,
                    image_hash=phash,
                    sha256_hash=sha256_hash,
                    image_role=role,
                    width=width,
                    height=height,
                    display_order=display_order,
                )
                db.add(record)
                saved_count += 1
                if role == "detail":
                    detail_entries.append((display_order, filepath))
            except Exception:
                continue

        job.finished_at = datetime.utcnow()
        main_count = role_counters.get("main", 0)
        detail_count = role_counters.get("detail", 0)
        _attach_artifact_metadata(job, artifacts, main_count=main_count, detail_count=detail_count)

        if saved_count > 0:
            job.status = "success"
            job.status_reason = f"saved_valid_images:{saved_count}"
        else:
            job.status = "no_images"
            job.status_reason = "no_valid_product_images_detected"

        if len(detail_entries) >= 2:
            detail_entries.sort(key=lambda entry: entry[0])
            _build_detail_merged_image(
                [path for _, path in detail_entries],
                os.path.join(job_dir, "detail_merged.png"),
            )

        write_metadata_json(job_dir, seller=seller, job=job)
        db.commit()

    except Exception as e:
        job.status = "failed"
        job.error_message = str(e)
        job.status_reason = "crawl_exception"
        job.finished_at = datetime.utcnow()
        if job_dir is None:
            # Failed before a folder was resolved (e.g. adapter.crawl() itself
            # raised): fall back to whatever seller fields are currently set
            # (source_*/existing/URL, since scraped_* was never reached).
            try:
                seller_dir = resolve_seller_storage_dir(STORAGE_DIR, seller)
                job_dir = resolve_job_storage_dir(seller_dir, job.started_at or datetime.utcnow())
            except Exception:
                job_dir = None
        if job_dir and not job.screenshot_path:
            # Salvage a screenshot that made it to tmp_dir before the failure.
            leftover = os.path.join(tmp_dir, _SCREENSHOT_FILENAME)
            job.screenshot_path = _relocate_screenshot(leftover, job_dir)
        if job_dir and (job.screenshot_path or job.final_page_url):
            write_metadata_json(job_dir, seller=seller, job=job)
        db.commit()
    finally:
        shutil.rmtree(tmp_dir, ignore_errors=True)

    db.refresh(job)
    return job


def _relocate_screenshot(tmp_path: str | None, job_dir: str) -> str | None:
    if not tmp_path or not os.path.isfile(tmp_path):
        return None
    final_path = os.path.join(job_dir, _SCREENSHOT_FILENAME)
    try:
        shutil.move(tmp_path, final_path)
        return final_path
    except OSError:
        return None


def _guess_ext(url: str, pil_format: str | None) -> str:
    for ext in [".jpg", ".jpeg", ".png", ".webp", ".gif"]:
        if url.lower().split("?")[0].endswith(ext):
            return ext
    if pil_format:
        return "." + pil_format.lower()
    return ".jpg"


def _build_detail_merged_image(image_paths: list[str], output_path: str) -> str | None:
    """Vertically stack detail images in display order. Animated GIF/WebP sources
    contribute only their first frame; the original files on disk are untouched."""
    frames = []
    try:
        for path in image_paths:
            with Image.open(path) as im:
                im.seek(0)
                frames.append(im.convert("RGBA"))
        if len(frames) < 2:
            return None
        max_width = max(f.width for f in frames)
        total_height = sum(f.height for f in frames)
        canvas = Image.new("RGBA", (max_width, total_height), (255, 255, 255, 255))
        y = 0
        for frame in frames:
            canvas.paste(frame, (0, y), frame)
            y += frame.height
        canvas.convert("RGB").save(output_path, "PNG")
        return output_path
    except Exception:
        return None


def _looks_like_non_product_image(url: str) -> bool:
    lowered = url.lower()
    blocked_tokens = [
        "logo",
        "icon",
        "qr",
        "captcha",
        "spacer",
        "blank",
        "1x1",
    ]
    return any(token in lowered for token in blocked_tokens)


def _is_product_dom_failure(reason: str) -> bool:
    return reason == "product_dom_not_found" or reason.endswith("_product_dom_not_confirmed")


def _attach_artifact_metadata(job, artifacts, *, main_count: int, detail_count: int) -> None:
    job.page_title = artifacts.page_title
    job.detected_at = (artifacts.debug or {}).get("detected_at")
    challenge = (artifacts.debug or {}).get("challenge") or {}
    job.challenge_token = challenge.get("token") if isinstance(challenge, dict) else None
    job.http_status = (artifacts.debug or {}).get("final_document_status")
    job.document_responses = (artifacts.debug or {}).get("document_responses")
    job.main_count = main_count
    job.detail_count = detail_count
