from __future__ import annotations

import json
import os
import re
from datetime import datetime
from typing import Any
from urllib.parse import urlparse

from adapters.base import CrawlArtifacts, ImageCandidate
from browser.cdp_client import CdpConnectionError, ChromeLaunchError, DirectCdpBrowser
from text_utils import clean_text, parse_price


SMARTSTORE_PRODUCT_RE = re.compile(r"^/([^/]+)/products/(\d+)")
PRODUCT_API_RE = re.compile(r"/i/v2/channels/[^/]+/products/(\d+)(?:\?|$)")


PRELOADED_STATE_EXPRESSION = r"""
(() => {
  const state = window.__PRELOADED_STATE__;
  if (!state || typeof state !== 'object') {
    return { found: false, reason: 'missing_window_preloaded_state' };
  }
  const channel = state.channel || {};
  const common = state.commonSetting || {};
  const product = state.simpleProductForDetailPage || {};
  const epInfo = product.epInfo || {};
  const category = product.category || product.categoryInfo || {};
  const images = []
    .concat(product.productImages || [])
    .concat(product.images || [])
    .concat(product.representativeImage ? [product.representativeImage] : []);
  return {
    found: true,
    store_slug: channel.url || null,
    brand_url: channel.brandUrl || null,
    channel_name: channel.channelName || null,
    channel_no: common.channelNo || channel.id || product.channel?.channelNo || null,
    account_no: channel.accountNo || product.channel?.accountNo || null,
    product_id: product.id != null ? String(product.id) : null,
    sync_nv_mid: epInfo.syncNvMid != null ? String(epInfo.syncNvMid) : null,
    server_location_path: state.serverLocationPath || null,
    product_name: product.name || product.productName || null,
    sale_price: product.salePrice || product.discountedSalePrice || product.mobileDiscountedSalePrice || null,
    original_price: product.originProduct?.salePrice || product.salePrice || null,
    category:
      category.wholeCategoryName ||
      product.wholeCategoryName ||
      product.categoryName ||
      null,
    images: images.map((item) => typeof item === 'string' ? item : (item.url || item.imageUrl || item.src)).filter(Boolean)
  };
})()
"""


DOM_EXTRACT_EXPRESSION = r"""
(() => {
  const text = (selector) => {
    const el = document.querySelector(selector);
    return el ? el.textContent.trim() : null;
  };
  const attr = (selector, name) => {
    const el = document.querySelector(selector);
    return el ? el.getAttribute(name) : null;
  };
  const imgs = Array.from(document.querySelectorAll(
    '[class*=thumbnail] img, [class*=Thumbnail] img, [class*=se-main-container] img, [class*=detail] img'
  )).map((el) => ({
    src: el.currentSrc || el.src || el.getAttribute('src') || el.getAttribute('data-src'),
    width: el.naturalWidth || el.width || 0,
    height: el.naturalHeight || el.height || 0,
    cls: el.className || ''
  })).filter((item) => item.src && !item.src.startsWith('data:'));
  return {
    title: document.title || null,
    og_title: attr('meta[property="og:title"]', 'content'),
    og_image: attr('meta[property="og:image"]', 'content'),
    canonical_url: attr('link[rel="canonical"]', 'href'),
    product_name: text('h3.top_product_info_title, h3[class*=title], [class*=product_title]'),
    seller_name: text('[class*=seller_info] strong, a[class*=seller_name]'),
    price_text: text('[class*=lowestPrice] strong, [class*=price] strong, [class*=sale_price]'),
    category: Array.from(document.querySelectorAll('[class*=breadcrumb] a, [class*=Breadcrumb] a'))
      .map((el) => el.textContent.trim())
      .filter(Boolean)
      .join(' > ') || null,
    images: imgs
  };
})()
"""


class SmartstoreCdpAdapter:
    def crawl(
        self,
        url: str,
        artifact_dir: str,
        *,
        expected_seller_name: str | None = None,
        requested_product_id: str | None = None,
    ) -> CrawlArtifacts:
        debug: dict[str, Any] = {
            "actions": ["direct_cdp_chrome_launch", f"input_url:{url}"],
            "detected_at": None,
        }
        if requested_product_id:
            debug["actions"].append(f"requested_product_id:{requested_product_id}")
        try:
            with DirectCdpBrowser() as browser:
                debug["actions"].append("prewarm_naver_main")
                browser.navigate("https://www.naver.com/")
                page = browser.navigate(url)
                debug.update(
                    {
                        "navigator_webdriver": page.navigator_webdriver,
                        "user_agent": page.user_agent,
                        "document_responses": _document_responses(page.network),
                        "final_document_status": _final_document_status(page.network),
                        "network_summary": _network_summary(page.network),
                    }
                )
                screenshot_path = browser.save_screenshot(os.path.join(artifact_dir, "page_full.png"))
                preloaded = browser.evaluate(PRELOADED_STATE_EXPRESSION, timeout=6)
                dom = browser.evaluate(DOM_EXTRACT_EXPRESSION, timeout=6)
                product_api = _load_product_api_body(browser, page.network, requested_product_id)
        except ChromeLaunchError as exc:
            return _failed_artifacts(url, "chrome_start_failed", str(exc), debug)
        except CdpConnectionError as exc:
            return _failed_artifacts(url, "cdp_connect_failed", str(exc), debug)
        except TimeoutError as exc:
            return _failed_artifacts(url, "timeout", str(exc), debug)
        except Exception as exc:
            return _failed_artifacts(url, "unknown", str(exc), debug)

        preloaded_state = parse_preloaded_state(preloaded)
        dom_data = dom if isinstance(dom, dict) else {}
        api_data = product_api if isinstance(product_api, dict) else {}
        debug["smartstore_preloaded_state"] = preloaded_state
        debug["smartstore_product_api_found"] = bool(api_data)
        if api_data:
            debug["smartstore_product_api_keys"] = sorted(api_data.keys())[:40]

        blocked_reason = classify_failure(
            final_url=page.final_url,
            title=page.title,
            html=page.html,
            network=page.network,
            preloaded_state=preloaded_state,
            requested_product_id=requested_product_id,
        )
        if blocked_reason:
            debug["actions"].append(blocked_reason)
            debug["detected_at"] = datetime.utcnow().isoformat()
            return CrawlArtifacts(
                final_page_url=page.final_url or url,
                page_title=page.title,
                page_content=page.html,
                screenshot_path=screenshot_path,
                status_reason=blocked_reason,
                images=[],
                platform="smartstore",
                debug=debug,
            )

        parsed = parse_product_detail(preloaded_state, dom_data, api_data, page.final_url, page.title)
        images = [ImageCandidate(url=image_url, role=role) for image_url, role in parsed["images"]]
        debug["actions"].append("direct_cdp_product_page_reached")
        debug["actions"].append("found_preloaded_state")
        if parsed.get("store_slug"):
            debug["actions"].append(f"extracted_channel_url:{parsed['store_slug']}")
        if parsed.get("channel_name"):
            debug["actions"].append(f"extracted_channel_name:{parsed['channel_name']}")
        if parsed.get("channel_no"):
            debug["actions"].append(f"extracted_channel_no:{parsed['channel_no']}")

        return CrawlArtifacts(
            final_page_url=page.final_url or url,
            page_title=page.title,
            page_content=page.html,
            screenshot_path=screenshot_path,
            images=images,
            platform="smartstore",
            category=parsed.get("category"),
            seller_name=parsed.get("channel_name") or clean_text(expected_seller_name),
            seller_name_source="preloaded_state",
            product_name=parsed.get("product_name"),
            price=parsed.get("price"),
            debug=debug,
        )


def parse_preloaded_state(value: Any) -> dict[str, Any]:
    if not isinstance(value, dict) or not value.get("found"):
        return {"found": False, "reason": value.get("reason") if isinstance(value, dict) else "missing_window_preloaded_state"}
    return {
        "found": True,
        "store_slug": clean_text(value.get("store_slug")) or clean_text(value.get("brand_url")),
        "brand_url": clean_text(value.get("brand_url")),
        "channel_name": clean_text(value.get("channel_name")),
        "channel_no": _as_int(value.get("channel_no")),
        "account_no": _as_int(value.get("account_no")),
        "product_id": clean_text(value.get("product_id")),
        "sync_nv_mid": clean_text(value.get("sync_nv_mid")),
        "server_location_path": clean_text(value.get("server_location_path")),
        "product_name": clean_text(value.get("product_name")),
        "sale_price": _as_int(value.get("sale_price")),
        "original_price": _as_int(value.get("original_price")),
        "category": clean_text(value.get("category")),
        "images": _string_list(value.get("images")),
    }


def parse_product_detail(
    preloaded: dict[str, Any],
    dom: dict[str, Any],
    api_data: dict[str, Any],
    final_url: str,
    page_title: str,
) -> dict[str, Any]:
    api_product = _find_product_object(api_data)
    product_name = (
        preloaded.get("product_name")
        or clean_text(api_product.get("name"))
        or clean_text(api_product.get("productName"))
        or clean_text(dom.get("product_name"))
        or _title_without_store(dom.get("og_title") or page_title)
    )
    price = (
        preloaded.get("sale_price")
        or _as_int(api_product.get("salePrice"))
        or _as_int(api_product.get("discountedSalePrice"))
        or parse_price(dom.get("price_text"))
    )
    category = (
        preloaded.get("category")
        or clean_text(api_product.get("wholeCategoryName"))
        or clean_text(api_product.get("categoryName"))
        or clean_text(dom.get("category"))
    )
    image_urls = []
    image_urls.extend(preloaded.get("images") or [])
    image_urls.extend(_extract_api_images(api_product))
    if dom.get("og_image"):
        image_urls.append(dom["og_image"])
    for item in dom.get("images") or []:
        if isinstance(item, dict) and item.get("src"):
            image_urls.append(item["src"])

    unique: list[tuple[str, str]] = []
    seen = set()
    for idx, image_url in enumerate(image_urls):
        if not image_url or image_url in seen:
            continue
        seen.add(image_url)
        unique.append((image_url, "main" if idx == 0 else "detail"))

    slug, product_id = _slug_product_from_url(final_url)
    return {
        "store_slug": preloaded.get("store_slug") or slug,
        "brand_url": preloaded.get("brand_url"),
        "channel_name": preloaded.get("channel_name"),
        "channel_no": preloaded.get("channel_no"),
        "account_no": preloaded.get("account_no"),
        "product_id": preloaded.get("product_id") or product_id,
        "sync_nv_mid": preloaded.get("sync_nv_mid"),
        "product_name": product_name,
        "price": price,
        "category": category,
        "images": unique,
    }


def classify_failure(
    *,
    final_url: str,
    title: str,
    html: str,
    network: list[dict[str, Any]],
    preloaded_state: dict[str, Any],
    requested_product_id: str | None,
) -> str | None:
    host = (urlparse(final_url).hostname or "").lower()
    haystack = " ".join([final_url or "", title or "", (html or "")[:12000]]).lower()
    statuses = {item.get("status") for item in network}
    if host == "nid.naver.com":
        return "login_required"
    if "adult" in haystack or "성인 인증" in haystack:
        return "adult_verification_required"
    if "captcha" in haystack or "ncaptcha" in haystack:
        return "captcha_detected"
    if "보안 확인" in haystack or "비정상" in haystack or "접근이 제한" in haystack:
        return "human_verification_detected"
    if 418 in statuses or 403 in statuses:
        return "access_blocked"
    if not preloaded_state.get("found"):
        return "preloaded_state_missing"
    if requested_product_id and preloaded_state.get("product_id") != requested_product_id:
        return "invalid_product_page"
    if host != "smartstore.naver.com" or not preloaded_state.get("product_id"):
        return "invalid_product_page"
    if "상품이 존재하지" in haystack or "판매중지" in haystack:
        return "product_not_found"
    return None


def _load_product_api_body(browser: DirectCdpBrowser, network: list[dict[str, Any]], product_id: str | None) -> dict[str, Any]:
    for item in network:
        url = item.get("response_url") or item.get("url") or ""
        if not item.get("loading_finished") or item.get("status") != 200:
            continue
        match = PRODUCT_API_RE.search(url)
        if not match:
            continue
        if product_id and match.group(1) != product_id:
            continue
        try:
            body_result = browser.get_response_body(item["request_id"], timeout=4)
            body = body_result.get("body") or ""
            return json.loads(body)
        except Exception:
            return {}
    return {}


def _find_product_object(api_data: Any) -> dict[str, Any]:
    if not isinstance(api_data, dict):
        return {}
    for key in ("product", "simpleProduct", "simpleProductForDetailPage", "data"):
        value = api_data.get(key)
        if isinstance(value, dict):
            nested = _find_product_object(value)
            return nested or value
    if any(key in api_data for key in ("id", "name", "productName", "salePrice")):
        return api_data
    return {}


def _extract_api_images(product: dict[str, Any]) -> list[str]:
    images: list[str] = []
    for key in ("productImages", "images", "representativeImages"):
        for item in product.get(key) or []:
            if isinstance(item, str):
                images.append(item)
            elif isinstance(item, dict):
                for image_key in ("url", "imageUrl", "src"):
                    if item.get(image_key):
                        images.append(item[image_key])
                        break
    for key in ("representativeImage", "imageUrl", "mainImageUrl"):
        value = product.get(key)
        if isinstance(value, str):
            images.append(value)
        elif isinstance(value, dict):
            images.extend(_extract_api_images(value))
    return images


def _document_responses(network: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [
        {"url": item.get("response_url") or item.get("url"), "status": item.get("status")}
        for item in network
        if item.get("resource_type") == "Document"
    ]


def _final_document_status(network: list[dict[str, Any]]) -> int | None:
    docs = _document_responses(network)
    return docs[-1]["status"] if docs else None


def _network_summary(network: list[dict[str, Any]]) -> list[dict[str, Any]]:
    selected = []
    for item in network:
        resource_type = item.get("resource_type")
        mime_type = (item.get("mime_type") or "").lower()
        url = item.get("response_url") or item.get("url") or ""
        if resource_type in {"Document", "XHR", "Fetch"} or "json" in mime_type:
            selected.append(
                {
                    "resource_type": resource_type,
                    "status": item.get("status"),
                    "mime_type": item.get("mime_type"),
                    "url": url,
                }
            )
    return selected[:80]


def _failed_artifacts(url: str, reason: str, error: str, debug: dict[str, Any]) -> CrawlArtifacts:
    debug["actions"].append(reason)
    debug["error"] = error
    debug["detected_at"] = datetime.utcnow().isoformat()
    return CrawlArtifacts(
        final_page_url=url,
        page_title=None,
        page_content=None,
        status_reason=reason,
        images=[],
        platform="smartstore",
        debug=debug,
    )


def _slug_product_from_url(url: str) -> tuple[str | None, str | None]:
    parsed = urlparse(url)
    match = SMARTSTORE_PRODUCT_RE.match(parsed.path or "")
    if not match:
        return None, None
    return match.group(1), match.group(2)


def _title_without_store(title: str | None) -> str | None:
    title = clean_text(title)
    if not title:
        return None
    return clean_text(title.split(" : ")[0])


def _string_list(value: Any) -> list[str]:
    if not isinstance(value, list):
        return []
    return [item for item in value if isinstance(item, str) and item]


def _as_int(value: Any) -> int | None:
    if value is None or value == "":
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        return parse_price(str(value))
