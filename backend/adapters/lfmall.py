import json
import time
from urllib.parse import urlparse

from playwright.sync_api import sync_playwright

from adapters.base import CrawlArtifacts, ImageCandidate, PlatformAdapter
from text_utils import clean_text

USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
)


class LfmallAdapter(PlatformAdapter):
    """lfmall.co.kr is a client-rendered (Next.js) storefront - the raw HTML
    `requests` gets back has no product data at all (confirmed: no og tags,
    empty meta), so Playwright headless (which executes the JS) is used as
    the primary and only fetch method here, not a requests-first design.
    Once rendered, the page embeds a complete schema.org Product JSON-LD
    block (name/price/category/image) plus a CSS-module detail content div
    whose exact class hash can rotate across deploys, so it's matched by a
    stable prefix instead of the full class name."""

    def match_url(self, url: str) -> bool:
        host = (urlparse(url).hostname or "").lower()
        return "lfmall.co.kr" in host

    def crawl(self, url: str, artifact_dir: str) -> CrawlArtifacts:
        actions: list[str] = []
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            page = browser.new_context(
                viewport={"width": 1440, "height": 2200}, user_agent=USER_AGENT
            ).new_page()
            page.goto(url, wait_until="domcontentloaded", timeout=30000)
            time.sleep(2)
            for _ in range(6):
                page.mouse.wheel(0, 1800)
                time.sleep(0.4)
            actions.append("playwright_headless_rendered")

            final_url = page.url
            page_title = page.title()
            page_content = page.content()
            screenshot_path = f"{artifact_dir}\\page_full.png"
            page.screenshot(path=screenshot_path, full_page=True)

            product = self._extract_json_ld_product(page)
            if product:
                actions.append("parsed_json_ld_product")

            detail_raw = page.evaluate(
                """() => Array.from(document.querySelectorAll('[class*=ProductDetail_detailContent] img')).map(el => ({
                    src: el.getAttribute('src') || el.getAttribute('data-src'),
                    w: el.naturalWidth || el.width,
                    h: el.naturalHeight || el.height
                }))"""
            )
            if detail_raw:
                actions.append("extracted_detail_content_images")

            browser.close()

        product_name = clean_text((product or {}).get("name"))
        category = clean_text((product or {}).get("category")) if product else None
        offers = (product or {}).get("offers") or {}
        price = offers.get("price") if isinstance(offers, dict) else None
        price = int(price) if isinstance(price, (int, float)) else None

        ld_images = (product or {}).get("image") or []
        if isinstance(ld_images, str):
            ld_images = [ld_images]

        images: list[ImageCandidate] = [ImageCandidate(url=src, role="main") for src in ld_images if src]
        for item in detail_raw:
            src = item.get("src")
            width, height = int(item.get("w") or 0), int(item.get("h") or 0)
            if not src or src.startswith("data:") or width <= 1 or height <= 1:
                continue
            images.append(ImageCandidate(url=src, role="detail"))

        unique_images = list(dict.fromkeys((img.url, img.role) for img in images))

        return CrawlArtifacts(
            final_page_url=final_url,
            page_title=page_title,
            page_content=page_content,
            screenshot_path=screenshot_path,
            images=[ImageCandidate(url=u, role=role) for u, role in unique_images],
            platform="lfmall",
            category=category,
            seller_name="LF몰",
            seller_name_source="platform_fallback",
            product_name=product_name,
            price=price,
            debug={"actions": actions},
        )

    def extract_images(self, url: str) -> list[str]:
        artifacts = self.crawl(url, artifact_dir=".")
        return [img.url for img in artifacts.images]

    def extract_meta(self, url: str) -> dict:
        return {}

    def _extract_json_ld_product(self, page) -> dict | None:
        try:
            blocks = page.evaluate(
                "() => Array.from(document.querySelectorAll('script[type=\"application/ld+json\"]'))"
                ".map(s => s.textContent)"
            )
        except Exception:
            return None
        for block in blocks or []:
            try:
                data = json.loads(block)
            except (ValueError, TypeError):
                continue
            items = data if isinstance(data, list) else [data]
            for item in items:
                if isinstance(item, dict) and "Product" in str(item.get("@type", "")):
                    return item
        return None
