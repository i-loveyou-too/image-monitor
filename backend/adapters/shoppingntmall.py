import time
from urllib.parse import urljoin, urlparse

import requests
from bs4 import BeautifulSoup
from playwright.sync_api import sync_playwright

from adapters.base import CrawlArtifacts, ImageCandidate, PlatformAdapter
from text_utils import clean_text, parse_price

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
    ),
    "Accept-Language": "ko-KR,ko;q=0.9",
}


class ShoppingntmallAdapter(PlatformAdapter):
    """shoppingntmall.com server-renders the product's own <title> and
    og:image with no bot defenses observed, so `requests` is tried first.
    Its og:title meta tag is a sitewide constant (not per-product - a bug
    in their own template), so product name comes from <title> instead.
    ".detail-wrap" mixes in customer review photos, so ".prd-detail-wrap"
    is used for the main photo instead. The page's ".price" elements are
    repeated for every item in an unrelated "recommended products" rail;
    only the one occurring outside ".prd-info" (that rail's card class)
    belongs to the product itself.

    Confirmed live: ".prd-detail-wrap" only ever holds the main photo (plus
    a duplicate thumbnail of it and static shipping-benefit icons) - the
    real detail description renders inside a same-origin iframe
    (/goods/detail/goodsDetailM2Describe/{goods_code}) whose own HTML ships
    with an empty <body> and jQuery/swiper <script> tags; the images are
    injected client-side, so a plain `requests` fetch of that iframe URL
    gets nothing. Playwright headless (already used for the mandatory
    page_full.png screenshot) renders that iframe as a side effect of
    loading the parent page, so detail images are read from it there
    instead of re-guessing a static selector."""

    def match_url(self, url: str) -> bool:
        host = (urlparse(url).hostname or "").lower()
        return "shoppingntmall.com" in host

    def crawl(self, url: str, artifact_dir: str) -> CrawlArtifacts:
        actions: list[str] = []
        resp = self._get(url)
        final_url = resp.url if resp is not None else url
        soup = BeautifulSoup(resp.text, "html.parser") if resp is not None else None

        product_name = None
        price = None
        images: list[ImageCandidate] = []
        main_image_url: str | None = None

        if soup is not None:
            actions.append("requests_fetch_ok")
            title_tag = soup.find("title")
            product_name = clean_text(title_tag.text) if title_tag else None

            price = self._extract_own_price(soup)

            detail_root = soup.select_one(".prd-detail-wrap")
            if detail_root:
                img = detail_root.find("img")
                src = img.get("src") or img.get("data-src") if img else None
                if src:
                    main_image_url = self._strip_cdn_transform(urljoin(final_url, src))
                    images.append(ImageCandidate(url=main_image_url, role="main"))
                actions.append("extracted_main_image_from_prd_detail_wrap")

        page_title, screenshot_path, iframe_detail_images = self._render_page(final_url, artifact_dir)
        actions.append("playwright_headless_rendered")
        if iframe_detail_images:
            actions.append("extracted_detail_images_from_describe_iframe")
        for src in iframe_detail_images:
            normalized = self._strip_cdn_transform(src)
            if normalized == main_image_url:
                continue
            images.append(ImageCandidate(url=normalized, role="detail"))

        unique_images = list(dict.fromkeys((img.url, img.role) for img in images))

        return CrawlArtifacts(
            final_page_url=final_url,
            page_title=page_title or (soup.find("title").text.strip() if soup and soup.find("title") else None),
            page_content=resp.text if resp is not None else None,
            screenshot_path=screenshot_path,
            images=[ImageCandidate(url=u, role=role) for u, role in unique_images],
            platform="shoppingntmall",
            category=None,
            seller_name="쇼핑엔티",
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

    def _get(self, url: str) -> requests.Response | None:
        try:
            resp = requests.get(url, headers=HEADERS, timeout=30, allow_redirects=True)
            resp.raise_for_status()
            return resp
        except Exception:
            return None

    def _strip_cdn_transform(self, url: str) -> str:
        """Their image CDN's "/dims/format/avif;fallback=webp/optimize" path
        suffix serves genuine AVIF bytes to a plain HTTP client (no
        Accept-based negotiation), which Pillow can't decode - stripping it
        falls back to the plain, Pillow-readable original (JPEG)."""
        idx = url.find("/dims/")
        return url[:idx] if idx != -1 else url

    def _extract_own_price(self, soup: BeautifulSoup) -> int | None:
        for el in soup.select("[class*=price]"):
            if el.find_parent(class_="prd-info"):
                continue
            text = el.get_text(strip=True)
            if text and len(text) < 60:
                price = parse_price(text)
                if price:
                    return price
        return None

    def _render_page(self, url: str, artifact_dir: str) -> tuple[str | None, str | None, list[str]]:
        try:
            with sync_playwright() as p:
                browser = p.chromium.launch(headless=True)
                page = browser.new_context(
                    viewport={"width": 1440, "height": 2200}, user_agent=HEADERS["User-Agent"]
                ).new_page()
                page.goto(url, wait_until="domcontentloaded", timeout=30000)
                time.sleep(2)
                for _ in range(6):
                    page.mouse.wheel(0, 1800)
                    time.sleep(0.4)
                title = page.title()
                detail_images = self._extract_describe_iframe_images(page)
                screenshot_path = f"{artifact_dir}\\page_full.png"
                page.screenshot(path=screenshot_path, full_page=True)
                browser.close()
                return title, screenshot_path, detail_images
        except Exception:
            return None, None, []

    def _extract_describe_iframe_images(self, page) -> list[str]:
        frame = next((f for f in page.frames if "goodsDetailM2Describe" in f.url), None)
        if frame is None:
            return []
        raw = None
        for _ in range(6):
            try:
                raw = frame.evaluate(
                    """() => Array.from(document.querySelectorAll('img')).map(function(el) {
                        return {
                            src: el.getAttribute('src') || el.getAttribute('data-src'),
                            w: el.naturalWidth || el.width,
                            h: el.naturalHeight || el.height
                        };
                    });"""
                )
            except Exception:
                raw = None
            if raw:
                break
            time.sleep(0.5)
        results = []
        for item in raw or []:
            src = item.get("src")
            width, height = int(item.get("w") or 0), int(item.get("h") or 0)
            if not src or src.startswith("data:") or width <= 1 or height <= 1:
                continue
            results.append(urljoin(frame.url, src))
        return list(dict.fromkeys(results))
