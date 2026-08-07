import json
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


class CokingtonAdapter(PlatformAdapter):
    """cokington.com is a standard Cafe24-hosted storefront (#prdDetail /
    .detailArea markup, JSON-LD Product block), fully server-rendered with
    no bot defenses observed - `requests` alone gets everything. The site's
    own JSON-LD "image" list contains a mix of valid https:// URLs and a
    handful with a double-scheme typo ("https:http://...") baked into their
    template, so the DOM's own #prdDetail images are used for detail role
    instead of trusting that list. Playwright headless is only used for the
    mandatory page_full.png screenshot."""

    def match_url(self, url: str) -> bool:
        host = (urlparse(url).hostname or "").lower()
        return "cokington.com" in host

    def crawl(self, url: str, artifact_dir: str) -> CrawlArtifacts:
        actions: list[str] = []
        resp = self._get(url)
        final_url = resp.url if resp is not None else url
        soup = BeautifulSoup(resp.text, "html.parser") if resp is not None else None

        product = self._extract_json_ld_product(soup) if soup is not None else None
        if product:
            actions.append("parsed_json_ld_product")

        product_name = clean_text((product or {}).get("name"))

        price = None
        if soup is not None:
            price_el = soup.select_one(".quantity_price")
            price = parse_price(price_el.get_text(strip=True)) if price_el else None
        if price is None:
            offers = (product or {}).get("offers")
            offer = offers[0] if isinstance(offers, list) and offers else offers if isinstance(offers, dict) else None
            if isinstance(offer, dict):
                price = parse_price(offer.get("price"))

        main_images: list[str] = []
        detail_images: list[str] = []
        if soup is not None:
            detail_root = soup.select_one("#prdDetail") or soup.select_one(".detailArea")
            if detail_root:
                for img in detail_root.find_all("img"):
                    # Cafe24's own lazy-load attribute; the plain `src` is
                    # often a shared placeholder (e.g. top_page.jpg) until JS
                    # swaps it in, so this is checked before `src`.
                    src = img.get("ec-data-src") or img.get("data-src") or img.get("data-original") or img.get("src")
                    if src:
                        detail_images.append(urljoin(final_url, src))
                actions.append("extracted_prdDetail_images")
            ld_images = (product or {}).get("image") or []
            if isinstance(ld_images, str):
                ld_images = [ld_images]
            for src in ld_images:
                if src and src.startswith("https://") and not src.startswith("https:http"):
                    main_images.append(src)
                    break

        page_title, screenshot_path = self._screenshot(final_url, artifact_dir)
        actions.append("playwright_headless_screenshot")

        images: list[ImageCandidate] = [ImageCandidate(url=u, role="main") for u in dict.fromkeys(main_images)]
        images += [ImageCandidate(url=u, role="detail") for u in dict.fromkeys(detail_images) if u not in main_images]

        return CrawlArtifacts(
            final_page_url=final_url,
            page_title=page_title or (soup.find("title").text.strip() if soup and soup.find("title") else None),
            page_content=resp.text if resp is not None else None,
            screenshot_path=screenshot_path,
            images=images,
            platform="cokington",
            category=None,
            seller_name="코킹턴",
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
