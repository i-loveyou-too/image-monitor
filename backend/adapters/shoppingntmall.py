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
    is used for images instead. The page's ".price" elements are repeated
    for every item in an unrelated "recommended products" rail; only the
    one occurring outside ".prd-info" (that rail's card class) belongs to
    the product itself. Playwright headless is only used for the mandatory
    page_full.png screenshot."""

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

        if soup is not None:
            actions.append("requests_fetch_ok")
            title_tag = soup.find("title")
            product_name = clean_text(title_tag.text) if title_tag else None

            price = self._extract_own_price(soup)

            detail_root = soup.select_one(".prd-detail-wrap")
            if detail_root:
                for i, img in enumerate(detail_root.find_all("img")):
                    src = img.get("src") or img.get("data-src")
                    if not src:
                        continue
                    images.append(
                        ImageCandidate(url=self._strip_cdn_transform(urljoin(final_url, src)), role="main" if i == 0 else "detail")
                    )
                actions.append("extracted_prd_detail_wrap_images")

        page_title, screenshot_path = self._screenshot(final_url, artifact_dir)
        actions.append("playwright_headless_screenshot")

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

    def _screenshot(self, url: str, artifact_dir: str) -> tuple[str | None, str | None]:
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
                screenshot_path = f"{artifact_dir}\\page_full.png"
                page.screenshot(path=screenshot_path, full_page=True)
                browser.close()
                return title, screenshot_path
        except Exception:
            return None, None
