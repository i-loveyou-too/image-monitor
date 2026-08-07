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


class HnsmallAdapter(PlatformAdapter):
    """hnsmall.com serves full product data (og:title/og:image, sale price)
    in the plain server-rendered HTML with no bot defenses observed, so a
    plain `requests` GET is tried first. The detail description lives in a
    separate iframe (image.hnsmall.com/.../describePage/{goods_code}) that is
    itself static HTML, so that's also fetched via `requests` rather than a
    browser. Playwright headless is only used for the mandatory page_full.png
    screenshot, never as the metadata source."""

    def match_url(self, url: str) -> bool:
        host = (urlparse(url).hostname or "").lower()
        return "hnsmall.com" in host

    def crawl(self, url: str, artifact_dir: str) -> CrawlArtifacts:
        actions: list[str] = []
        resp = self._get(url)
        final_url = resp.url if resp is not None else url
        soup = BeautifulSoup(resp.text, "html.parser") if resp is not None else None

        product_name = None
        price = None
        main_images: list[str] = []
        detail_images: list[str] = []

        if soup is not None:
            actions.append("requests_fetch_ok")
            og_title = soup.find("meta", attrs={"property": "og:title"})
            product_name = clean_text(og_title["content"]) if og_title and og_title.get("content") else None

            price_el = soup.select_one(".sellPrice int strong") or soup.select_one(".sellPrice strong")
            price = parse_price(price_el.get_text(strip=True)) if price_el else None

            og_image = soup.find("meta", attrs={"property": "og:image"})
            if og_image and og_image.get("content"):
                main_images.append(urljoin(final_url, og_image["content"]))

            detail_images = self._fetch_detail_iframe_images(soup, final_url)
            if detail_images:
                actions.append("fetched_detail_iframe_via_requests")

        page_title, screenshot_path = self._screenshot(final_url, artifact_dir)
        actions.append("playwright_headless_screenshot")

        images: list[ImageCandidate] = [ImageCandidate(url=u, role="main") for u in dict.fromkeys(main_images)]
        images += [ImageCandidate(url=u, role="detail") for u in dict.fromkeys(detail_images)]

        return CrawlArtifacts(
            final_page_url=final_url,
            page_title=page_title or (soup.find("title").text.strip() if soup and soup.find("title") else None),
            page_content=resp.text if resp is not None else None,
            screenshot_path=screenshot_path,
            images=images,
            platform="hnsmall",
            category=None,
            seller_name="HOME&SHOPPING",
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

    def _fetch_detail_iframe_images(self, soup: BeautifulSoup, base_url: str) -> list[str]:
        for iframe in soup.find_all("iframe"):
            src = iframe.get("src") or ""
            if "describePage" in src or "itemdesc" in src:
                iframe_url = urljoin(base_url, src)
                resp = self._get(iframe_url)
                if resp is None:
                    return []
                detail_soup = BeautifulSoup(resp.text, "html.parser")
                out = []
                for img in detail_soup.find_all("img"):
                    src = img.get("src") or img.get("data-src")
                    if src:
                        out.append(urljoin(iframe_url, src))
                return out
        return []

    def _screenshot(self, url: str, artifact_dir: str) -> tuple[str | None, str | None]:
        try:
            with sync_playwright() as p:
                browser = p.chromium.launch(headless=True)
                page = browser.new_context(
                    viewport={"width": 1440, "height": 2200}, user_agent=HEADERS["User-Agent"]
                ).new_page()
                page.goto(url, wait_until="domcontentloaded", timeout=30000)
                time.sleep(2)
                for _ in range(5):
                    page.mouse.wheel(0, 1600)
                    time.sleep(0.3)
                title = page.title()
                screenshot_path = f"{artifact_dir}\\page_full.png"
                page.screenshot(path=screenshot_path, full_page=True)
                browser.close()
                return title, screenshot_path
        except Exception:
            return None, None
