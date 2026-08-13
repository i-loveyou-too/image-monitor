from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import datetime
from urllib.parse import urlparse

from sqlalchemy.orm import Session

import models
from text_utils import clean_text

logger = logging.getLogger(__name__)

SMARTSTORE_HOST = "smartstore.naver.com"
PLATFORM = "naver_smartstore"


@dataclass
class SmartstoreResolution:
    input_url: str
    product_id: str | None
    seller_name: str | None
    cache_hit: bool
    cached_slug: str | None
    resolved_url: str
    lookup_key: str | None = None


def extract_product_id(url: str | None) -> str | None:
    if not url:
        return None
    try:
        parsed = urlparse(url)
    except ValueError:
        return None
    parts = [part for part in parsed.path.split("/") if part]
    if len(parts) >= 3 and parts[-2] == "products" and parts[-1].isdigit():
        return parts[-1]
    return None


def is_smartstore_main_product_url(url: str | None) -> bool:
    if not url:
        return False
    try:
        parsed = urlparse(url)
    except ValueError:
        return False
    parts = [part for part in parsed.path.split("/") if part]
    return (
        (parsed.hostname or "").lower() == SMARTSTORE_HOST
        and len(parts) == 3
        and parts[0] == "main"
        and parts[1] == "products"
        and parts[2].isdigit()
    )


def canonical_url(store_slug: str, product_id: str) -> str:
    return f"https://{SMARTSTORE_HOST}/{store_slug}/products/{product_id}"


def resolve_smartstore_url(
    db: Session, product_url: str, *, seller_name: str | None, channel_no: int | None = None
) -> SmartstoreResolution:
    product_id = extract_product_id(product_url)
    clean_seller = clean_text(seller_name)
    if not is_smartstore_main_product_url(product_url) or not product_id:
        return SmartstoreResolution(
            input_url=product_url,
            product_id=product_id,
            seller_name=clean_seller,
            cache_hit=False,
            cached_slug=None,
            resolved_url=product_url,
        )

    cache = lookup_slug_cache(db, seller_name=clean_seller, channel_no=channel_no)
    if cache and cache.store_slug:
        resolved = canonical_url(cache.store_slug, product_id)
        logger.info(
            "smartstore slug cache hit: product_id=%s seller_name=%r lookup=%s slug=%s resolved_url=%s",
            product_id,
            clean_seller,
            "channel_no" if channel_no else "seller_name",
            cache.store_slug,
            resolved,
        )
        return SmartstoreResolution(
            input_url=product_url,
            product_id=product_id,
            seller_name=clean_seller,
            cache_hit=True,
            cached_slug=cache.store_slug,
            resolved_url=resolved,
            lookup_key="channel_no" if channel_no else "seller_name",
        )

    logger.info(
        "smartstore slug cache miss: product_id=%s seller_name=%r input_url=%s",
        product_id,
        clean_seller,
        product_url,
    )
    return SmartstoreResolution(
        input_url=product_url,
        product_id=product_id,
        seller_name=clean_seller,
        cache_hit=False,
        cached_slug=None,
        resolved_url=product_url,
        lookup_key="channel_no" if channel_no else "seller_name",
    )


def lookup_slug_cache(
    db: Session, *, seller_name: str | None = None, channel_no: int | None = None
) -> models.SmartstoreSlugCache | None:
    if channel_no is not None:
        hit = (
            db.query(models.SmartstoreSlugCache)
            .filter(
                models.SmartstoreSlugCache.platform == PLATFORM,
                models.SmartstoreSlugCache.channel_no == channel_no,
            )
            .order_by(models.SmartstoreSlugCache.updated_at.desc())
            .first()
        )
        if hit:
            return hit

    clean_seller = clean_text(seller_name)
    if clean_seller:
        return (
            db.query(models.SmartstoreSlugCache)
            .filter(
                models.SmartstoreSlugCache.platform == PLATFORM,
                models.SmartstoreSlugCache.seller_name == clean_seller,
            )
            .order_by(models.SmartstoreSlugCache.updated_at.desc())
            .first()
        )
    return None


def save_slug_cache_from_debug(
    db: Session,
    *,
    debug: dict[str, object] | None,
    requested_product_id: str | None,
    expected_seller_name: str | None,
    final_url: str | None,
) -> models.SmartstoreSlugCache | None:
    state = (debug or {}).get("smartstore_preloaded_state")
    if not isinstance(state, dict):
        logger.info("smartstore preloaded state not found; slug cache not updated")
        return None

    slug = clean_text(state.get("store_slug")) or clean_text(state.get("brand_url"))
    channel_name = clean_text(state.get("channel_name"))
    product_id = clean_text(state.get("product_id"))
    channel_no = _as_int(state.get("channel_no"))
    account_no = _as_int(state.get("account_no"))
    server_location_path = clean_text(state.get("server_location_path"))
    clean_expected_seller = clean_text(expected_seller_name)

    if not slug or not product_id:
        logger.info(
            "smartstore slug cache skipped: missing slug/product_id slug=%r product_id=%r",
            slug,
            product_id,
        )
        return None
    if requested_product_id and product_id != requested_product_id:
        logger.warning(
            "smartstore slug cache skipped: product mismatch requested=%s page=%s",
            requested_product_id,
            product_id,
        )
        return None
    if clean_expected_seller and channel_name and clean_expected_seller != channel_name:
        logger.warning(
            "smartstore slug cache skipped: seller mismatch expected=%r channel=%r",
            clean_expected_seller,
            channel_name,
        )
        return None
    if final_url and f"/{slug}/products/{product_id}" not in final_url:
        logger.warning(
            "smartstore slug cache skipped: final URL mismatch slug=%s product_id=%s final_url=%s",
            slug,
            product_id,
            final_url,
        )
        return None
    if server_location_path and f"/{slug}/products/{product_id}" not in server_location_path:
        logger.warning(
            "smartstore slug cache skipped: serverLocationPath mismatch path=%s slug=%s product_id=%s",
            server_location_path,
            slug,
            product_id,
        )
        return None

    cache = lookup_slug_cache(db, seller_name=channel_name or clean_expected_seller, channel_no=channel_no)
    if cache is None:
        cache = models.SmartstoreSlugCache(
            platform=PLATFORM,
            created_at=datetime.utcnow(),
        )
        db.add(cache)

    cache.store_slug = slug
    cache.seller_name = clean_expected_seller or channel_name
    cache.channel_name = channel_name
    cache.channel_no = channel_no
    cache.account_no = account_no
    cache.verified_product_id = product_id
    cache.verified_url = final_url
    cache.source = "preloaded_state"
    cache.updated_at = datetime.utcnow()
    logger.info(
        "smartstore slug cache saved: slug=%s seller_name=%r channel_name=%r channel_no=%s product_id=%s",
        slug,
        cache.seller_name,
        channel_name,
        channel_no,
        product_id,
    )
    return cache


def _as_int(value) -> int | None:
    if value is None or value == "":
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        return None
