import json
import time
from urllib.parse import urlparse

import requests
from bs4 import BeautifulSoup
from playwright.sync_api import sync_playwright

from adapters.base import CrawlArtifacts, ImageCandidate, PlatformAdapter
from text_utils import clean_text

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
    ),
    "Accept-Language": "ko-KR,ko;q=0.9",
}


class CroketAdapter(PlatformAdapter):
    """croket.co.kr (crossborder resale marketplace) embeds a complete
    schema.org Product block (name/image list/price) directly in the
    server-rendered HTML, so `requests` alone gets full metadata with no
    bot defenses observed. No separate in-page "detail description"
    container was found distinct from the listing photos, so the JSON-LD
    image list is used for both main and detail roles. Playwright headless
    is only used for the mandatory page_full.png screenshot."""

    def match_url(self, url: str) -> bool:
        host = (urlparse(url).hostname or "").lower()
        return "croket.co.kr" in host

    def crawl(self, url: str, artifact_dir: str) -> CrawlArtifacts:
        actions: list[str] = []
        resp = self._get(url)
        final_url = resp.url if resp is not None else url
        soup = BeautifulSoup(resp.text, "html.parser") if resp is not None else None

        product = self._extract_json_ld_product(soup) if soup is not None else None
        if product:
            actions.append("parsed_json_ld_product")

        product_name = clean_text((product or {}).get("name"))
        offers = (product or {}).get("offers") or {}
        price = offers.get("price") if isinstance(offers, dict) else None
        price = int(price) if isinstance(price, (int, float)) else None

        ld_images = (product or {}).get("image") or []
        if isinstance(ld_images, str):
            ld_images = [ld_images]
        ld_images = [src for src in ld_images if src and src.startswith("http")]

        page_title, screenshot_path = self._screenshot(final_url, artifact_dir)
        actions.append("playwright_headless_screenshot")

        images: list[ImageCandidate] = []
        for i, src in enumerate(dict.fromkeys(ld_images)):
            images.append(ImageCandidate(url=src, role="main" if i == 0 else "detail"))

        # croket's own page loads a "cdnjs.cloudflare.com" script (an ordinary
        # CDN reference, not a Cloudflare challenge) within the first 5000
        # chars crawler.py's shared detect_blocked_page() scans for the
        # "cloudflare" token, which would otherwise false-positive a
        # confirmed-good crawl as blocked. Only hand it real page content
        # when the JSON-LD parse actually failed, so it still has something
        # to diagnose on a genuine failure.
        crawl_succeeded = bool(product_name and images)

        return CrawlArtifacts(
            final_page_url=final_url,
            page_title=page_title or (soup.find("title").text.strip() if soup and soup.find("title") else None),
            page_content=None if crawl_succeeded else (resp.text if resp is not None else None),
            screenshot_path=screenshot_path,
            images=images,
            platform="croket",
            category=None,
            seller_name="크로켓",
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

    def _extract_json_ld_product(self, soup: BeautifulSoup) -> dict | None:
        for script in soup.find_all("script", attrs={"type": "application/ld+json"}):
            try:
                data = json.loads(script.string or script.text or "")
            except (ValueError, TypeError):
                continue
            items = data if isinstance(data, list) else [data]
            for item in items:
                if isinstance(item, dict) and "Product" in str(item.get("@type", "")):
                    return item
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
