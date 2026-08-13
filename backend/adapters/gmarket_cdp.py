from __future__ import annotations

import json
import os
import re
from datetime import datetime
from typing import Any
from urllib.parse import parse_qs, urlencode, urlparse

from adapters.base import CrawlArtifacts, ImageCandidate
from browser.gmarket_cdp_client import GmarketCdpError, GmarketCdpPage, GmarketDirectCdpBrowser
from text_utils import clean_text, parse_price


GMARKET_CDP_BLOCKED_REASON = "gmarket_cloudflare_challenge"
GATE_HOST = "link.gmarket.co.kr"
ITEM_HOST = "item.gmarket.co.kr"
CHALLENGE_TOKENS = [
    "just a moment",
    "please wait",
    "cf-turnstile",
    "challenges.cloudflare.com",
    "cdn-cgi/challenge-platform",
    "captcha",
    "bot",
    "비정상",
    "사람인지",
]
NON_PRODUCT_IMAGE_TOKENS = ["logo", "icon", "sprite", "blank", "spacer", "banner", "ad."]


GMARKET_DOM_EXPRESSION = r"""
(() => {
  const attr = (selector, name) => {
    const el = document.querySelector(selector);
    return el ? el.getAttribute(name) : null;
  };
  const text = (selector) => {
    const el = document.querySelector(selector);
    return el ? el.textContent.trim() : null;
  };
  const cssUrl = (value) => {
    const m = String(value || '').match(/url\(["']?([^"')]+)["']?\)/);
    return m ? m[1] : null;
  };
  const imgs = Array.from(document.querySelectorAll('img')).map((el) => ({
    src: el.currentSrc || el.src || el.getAttribute('src') || el.getAttribute('data-src') || el.getAttribute('data-original'),
    srcset: el.getAttribute('srcset'),
    alt: el.getAttribute('alt'),
    width: el.naturalWidth || el.width || 0,
    height: el.naturalHeight || el.height || 0,
    className: el.className || ''
  })).filter((item) => item.src);
  const bgData = Array.from(document.querySelectorAll('[style]')).map((el) => cssUrl(el.style.backgroundImage)).filter(Boolean);
  return {
    final_url: location.href,
    title: document.title,
    canonical_url: attr('link[rel="canonical"]', 'href'),
    og_title: attr('meta[property="og:title"]', 'content'),
    og_image: attr('meta[property="og:image"]', 'content'),
    product_name: text('h1, [class*=itemtit], [class*=ItemTitle], [class*=box__item-title]'),
    seller_name: text('[class*=seller] a, [class*=Seller] a, [class*=shop] a'),
    price_text: text('[class*=price] strong, [class*=Price] strong, .price, .price_real'),
    price_texts: Array.from(document.querySelectorAll(
      '[class*=price] strong, [class*=Price] strong, .price, .price_real, [class*=price], [class*=Price], meta[property="product:price:amount"]'
    )).map((el) => el.getAttribute ? (el.getAttribute('content') || el.textContent || '') : '')
      .map((text) => text.trim()).filter(Boolean).slice(0, 80),
    category: Array.from(document.querySelectorAll('[class*=location] a, [class*=breadcrumb] a, .cate_list a'))
      .map((a) => a.textContent.trim()).filter(Boolean).join(' > ') || null,
    images: imgs,
    background_images: bgData,
    json_ld: Array.from(document.querySelectorAll('script[type="application/ld+json"]')).map((s) => s.textContent),
    frame_urls: Array.from(document.querySelectorAll('iframe')).map((f) => f.src).filter(Boolean)
  };
})()
"""


class GmarketCdpAdapter:
    def crawl(self, url: str, artifact_dir: str) -> CrawlArtifacts:
        actions = ["gmarket_direct_cdp", f"input_url:{url}"]
        target_url = resolve_gmarket_url(url)
        if target_url != url:
            actions.append("resolved_gate_url_locally")
        try:
            with GmarketDirectCdpBrowser() as browser:
                direct_page = browser.navigate(target_url)
                status_reason = classify_gmarket_page(direct_page)
                if status_reason in {"gmarket_system_error", "gmarket_product_dom_not_confirmed"}:
                    actions.append("prewarm_gmarket_main")
                    browser.navigate("https://www.gmarket.co.kr/", settle_seconds=1.5)
                    page = browser.navigate(target_url)
                    status_reason = classify_gmarket_page(page)
                else:
                    page = direct_page
                dom = browser.evaluate(GMARKET_DOM_EXPRESSION, timeout=8)
                screenshot_path = browser.screenshot(os.path.join(artifact_dir, "page_full.png"))
        except (GmarketCdpError, TimeoutError) as exc:
            return failed_gmarket_artifacts(target_url, "gmarket_cdp_failed", actions, str(exc))
        except Exception as exc:
            return failed_gmarket_artifacts(target_url, "gmarket_unknown", actions, str(exc))

        dom_data = dom if isinstance(dom, dict) else {}
        parsed = parse_gmarket_product(dom_data, page)
        debug = {
            "actions": actions,
            "navigator_webdriver": page.navigator_webdriver,
            "user_agent": page.user_agent,
            "document_responses": document_responses(page.network),
            "final_document_status": final_document_status(page.network),
            "network_summary": network_summary(page.network),
            "frame_tree": page.frames,
            "frame_urls": dom_data.get("frame_urls") or [],
            "gmarket_initial_state_found": bool(dom_data.get("json_ld")),
        }
        if status_reason:
            debug["actions"].append(status_reason)
            debug["detected_at"] = datetime.utcnow().isoformat()
            return CrawlArtifacts(
                final_page_url=page.final_url or target_url,
                page_title=page.title,
                page_content=page.html,
                screenshot_path=screenshot_path,
                status_reason=status_reason,
                images=[],
                platform="gmarket",
                debug=debug,
            )

        images = [ImageCandidate(url=normalize_url(image_url), role=role) for image_url, role in parsed["images"]]
        unique = list(dict.fromkeys((image.url, image.role) for image in images))
        return CrawlArtifacts(
            final_page_url=page.final_url or target_url,
            page_title=page.title,
            page_content=page.html,
            screenshot_path=screenshot_path,
            images=[ImageCandidate(url=image_url, role=role) for image_url, role in unique],
            platform="gmarket",
            category=parsed.get("category"),
            seller_name=parsed.get("seller_name"),
            product_name=parsed.get("product_name"),
            price=parsed.get("price"),
            debug=debug,
        )


def resolve_gmarket_url(url: str) -> str:
    parsed = urlparse(url)
    if (parsed.hostname or "").lower() != GATE_HOST:
        return url
    query = parse_qs(parsed.query)
    item_no = query.get("item-no", [None])[0]
    if not item_no:
        return url
    params = {"goodscode": item_no}
    lcd = query.get("lcd", [None])[0]
    if lcd:
        params["lcd"] = lcd
    return f"https://{ITEM_HOST}/Item?" + urlencode(params)


def parse_gmarket_product(dom: dict[str, Any], page: GmarketCdpPage | None = None) -> dict[str, Any]:
    ld_product = find_json_ld_product(dom.get("json_ld") or [])
    product_name = clean_text((ld_product or {}).get("name")) or clean_text(dom.get("product_name")) or title_without_store(dom.get("og_title") or dom.get("title"))
    seller_name = clean_text(dom.get("seller_name"))
    price = extract_price(dom.get("price_texts") or [dom.get("price_text")])
    offers = (ld_product or {}).get("offers")
    if price is None and isinstance(offers, dict):
        price = parse_price(offers.get("price"))
    category = normalize_category(dom.get("category"))
    image_urls: list[str] = []
    ld_image = (ld_product or {}).get("image")
    if isinstance(ld_image, list):
        image_urls.extend([item for item in ld_image if isinstance(item, str)])
    elif isinstance(ld_image, str):
        image_urls.append(ld_image)
    if dom.get("og_image"):
        image_urls.append(dom["og_image"])
    for item in dom.get("images") or []:
        src = pick_image_src(item)
        if src and useful_gmarket_image(src, item):
            image_urls.append(src)
    for bg in dom.get("background_images") or []:
        if useful_gmarket_image(bg, {}):
            image_urls.append(bg)
    unique: list[tuple[str, str]] = []
    seen = set()
    for idx, image_url in enumerate(image_urls):
        if image_url in seen:
            continue
        seen.add(image_url)
        unique.append((image_url, "main" if idx == 0 else "detail"))
    return {
        "product_id": gmarket_product_id(dom.get("final_url") or (page.final_url if page else "")),
        "product_name": product_name,
        "seller_name": seller_name,
        "price": price,
        "category": category,
        "canonical_url": dom.get("canonical_url"),
        "images": unique,
    }


def classify_gmarket_page(page: GmarketCdpPage) -> str | None:
    host = (urlparse(page.final_url).hostname or "").lower()
    path = (urlparse(page.final_url).path or "").lower()
    haystack = " ".join([page.final_url, page.title, page.html[:8000]]).lower()
    statuses = {item.get("status") for item in page.network}
    if statuses.intersection({403, 429}) or any(token in haystack for token in CHALLENGE_TOKENS):
        return GMARKET_CDP_BLOCKED_REASON
    if "시스템오류" in page.title or "system error" in haystack:
        return "gmarket_system_error"
    if host != ITEM_HOST or not path.startswith("/item"):
        return "gmarket_invalid_product_page"
    if not ("og:title" in page.html or "application/ld+json" in page.html):
        return "gmarket_product_dom_not_confirmed"
    return None


def find_json_ld_product(blocks: list[str]) -> dict[str, Any] | None:
    for block in blocks:
        try:
            data = json.loads(block)
        except (TypeError, ValueError):
            continue
        for item in data if isinstance(data, list) else [data]:
            if isinstance(item, dict) and "Product" in str(item.get("@type", "")):
                return item
    return None


def pick_image_src(item: dict[str, Any]) -> str | None:
    src = item.get("src")
    if src:
        return src
    srcset = item.get("srcset")
    if srcset:
        return srcset.split(",")[0].strip().split(" ")[0]
    return None


def useful_gmarket_image(url: str, item: dict[str, Any]) -> bool:
    lowered = url.lower()
    if any(token in lowered for token in NON_PRODUCT_IMAGE_TOKENS):
        return False
    width, height = int(item.get("width") or 0), int(item.get("height") or 0)
    if width and height and (width <= 20 or height <= 20):
        return False
    return any(token in lowered for token in ["item", "goods", "image", "gdimg", "gmarket", "pics"])


def extract_price(candidates: list[Any]) -> int | None:
    for candidate in candidates:
        text = clean_text(candidate)
        if not text or "%" in text:
            continue
        matches = re.findall(r"\d{1,3}(?:,\d{3})+|\d{4,8}", text)
        for match in matches:
            value = parse_price(match)
            if value and 100 <= value <= 100_000_000:
                return value
    return None


def gmarket_product_id(url: str) -> str | None:
    return clean_text(parse_qs(urlparse(url).query).get("goodscode", [None])[0])


def normalize_url(url: str) -> str:
    return f"https:{url}" if url.startswith("//") else url


def title_without_store(title: str | None) -> str | None:
    title = clean_text(title)
    return clean_text(title.split(" - ")[0].split(" : ")[0]) if title else None


def normalize_category(value: str | None) -> str | None:
    text = clean_text(value)
    if not text:
        return None
    parts = [clean_text(part) for part in text.split(">")]
    parts = [part for part in parts if part and part not in {"홈", "열기", "더보기"}]
    if not parts:
        return None
    return " > ".join(parts[:4])


def document_responses(network: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [{"url": item.get("response_url") or item.get("url"), "status": item.get("status")} for item in network if item.get("resource_type") == "Document"]


def final_document_status(network: list[dict[str, Any]]) -> int | None:
    docs = document_responses(network)
    return docs[-1]["status"] if docs else None


def network_summary(network: list[dict[str, Any]]) -> list[dict[str, Any]]:
    selected = []
    for item in network:
        if item.get("resource_type") in {"Document", "XHR", "Fetch"} or "json" in (item.get("mime_type") or "").lower():
            selected.append({"resource_type": item.get("resource_type"), "status": item.get("status"), "mime_type": item.get("mime_type"), "url": item.get("response_url") or item.get("url")})
    return selected[:80]


def failed_gmarket_artifacts(url: str, reason: str, actions: list[str], error: str) -> CrawlArtifacts:
    return CrawlArtifacts(
        final_page_url=url,
        status_reason=reason,
        images=[],
        platform="gmarket",
        debug={"actions": actions + [reason], "error": error, "detected_at": datetime.utcnow().isoformat()},
    )
