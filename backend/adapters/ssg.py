import os
import time
from urllib.parse import urlparse

from playwright.sync_api import sync_playwright

from adapters.base import CrawlArtifacts, ImageCandidate, PlatformAdapter
from text_utils import clean_text

USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
)
HEADED_PROFILE_DIR = r"C:\image-monitor\chrome-profile-ssg"

# Confirmed once via diagnosis: a headless/fresh-session request gets a
# generic ~2.5KB SSG.COM homepage shell instead of the product page - a WAF
# block, not a slow-loading real page. A real product page is always far
# larger than this.
BLOCKED_CONTENT_LENGTH_THRESHOLD = 5000


class SsgAdapter(PlatformAdapter):
    """emart.ssg.com blocks Playwright headless outright (confirmed on two
    real product URLs: both returned a generic ~2.4KB homepage shell instead
    of product content, regardless of itemId). A headful, persistent Chrome
    context does get through. Only og:title/og:image were verified live
    before this profile also started getting blocked under repeated testing
    in the same session - price/category/seller extraction is therefore
    best-effort DOM scanning, not confirmed against SSG's real markup, and
    should be re-validated once this can be re-tested cleanly."""

    def match_url(self, url: str) -> bool:
        host = (urlparse(url).hostname or "").lower()
        return "ssg.com" in host

    def crawl(self, url: str, artifact_dir: str) -> CrawlArtifacts:
        actions: list[str] = []
        result = self._crawl_with(url, artifact_dir, headless=True)
        if self._looks_blocked(result):
            actions.append("headless_blocked_falling_back_to_headed")
            result = self._crawl_with(url, artifact_dir, headless=False)
        else:
            actions.append("headless_succeeded")
        result["debug"] = {"actions": actions}
        return CrawlArtifacts(
            final_page_url=result["final_url"],
            page_title=result["title"],
            page_content=result["content"],
            screenshot_path=result["screenshot_path"],
            status_reason="ssg_waf_blocked" if self._looks_blocked(result) else None,
            images=result["images"],
            platform="ssg",
            category=result["category"],
            seller_name="이마트몰",
            seller_name_source="platform_fallback",
            product_name=result["product_name"],
            price=result["price"],
            debug=result["debug"],
        )

    def extract_images(self, url: str) -> list[str]:
        artifacts = self.crawl(url, artifact_dir=".")
        return [img.url for img in artifacts.images]

    def extract_meta(self, url: str) -> dict:
        return {}

    def _looks_blocked(self, result: dict) -> bool:
        return result["content_len"] < BLOCKED_CONTENT_LENGTH_THRESHOLD or not result["product_name"]

    def _crawl_with(self, url: str, artifact_dir: str, headless: bool) -> dict:
        if headless:
            with sync_playwright() as p:
                browser = p.chromium.launch(headless=True)
                page = browser.new_context(viewport={"width": 1440, "height": 2200}, user_agent=USER_AGENT).new_page()
                data = self._run_page(page, url, artifact_dir)
                browser.close()
                return data
        else:
            os.makedirs(HEADED_PROFILE_DIR, exist_ok=True)
            with sync_playwright() as p:
                context = p.chromium.launch_persistent_context(
                    user_data_dir=HEADED_PROFILE_DIR,
                    headless=False,
                    viewport={"width": 1440, "height": 1000},
                    args=["--start-maximized"],
                    channel="chrome",
                )
                page = context.new_page()
                data = self._run_page(page, url, artifact_dir)
                context.close()
                return data

    def _run_page(self, page, url: str, artifact_dir: str) -> dict:
        page.goto(url, wait_until="domcontentloaded", timeout=30000)
        time.sleep(2)
        for _ in range(6):
            page.mouse.wheel(0, 1800)
            time.sleep(0.4)

        final_url = page.url
        title = page.title()
        content = page.content()
        screenshot_path = f"{artifact_dir}\\page_full.png"
        page.screenshot(path=screenshot_path, full_page=True)

        og_title = page.evaluate(
            "() => { const e = document.querySelector('meta[property=\"og:title\"]'); return e ? e.getAttribute('content') : null; }"
        )
        og_image = page.evaluate(
            "() => { const e = document.querySelector('meta[property=\"og:image\"]'); return e ? e.getAttribute('content') : null; }"
        )
        product_name = clean_text(og_title)

        price = self._extract_price(page)
        category = self._extract_category(page)
        detail_images = self._extract_detail_images(page)

        images: list[ImageCandidate] = []
        if og_image:
            images.append(ImageCandidate(url=og_image, role="main"))
        for src in detail_images:
            images.append(ImageCandidate(url=src, role="detail"))
        unique_images = list(dict.fromkeys((img.url, img.role) for img in images))

        return {
            "final_url": final_url,
            "title": title,
            "content": content,
            "content_len": len(content or ""),
            "screenshot_path": screenshot_path,
            "product_name": product_name,
            "price": price,
            "category": category,
            "images": [ImageCandidate(url=u, role=role) for u, role in unique_images],
        }

    def _extract_price(self, page) -> int | None:
        from text_utils import parse_price

        try:
            texts = page.evaluate(
                """() => Array.from(document.querySelectorAll('[class*=price], [id*=price]')).map(el => el.innerText.trim()).filter(t => /[0-9]{3,}/.test(t) && t.length < 40)"""
            )
        except Exception:
            return None
        for text in texts or []:
            price = parse_price(text)
            if price:
                return price
        return None

    def _extract_category(self, page) -> str | None:
        try:
            segments = page.evaluate(
                """() => Array.from(document.querySelectorAll('[class*=location] a, [class*=Location] a, .cate_list a')).map(a => a.innerText.trim()).filter(Boolean)"""
            )
        except Exception:
            return None
        return " > ".join(segments) if segments else None

    def _extract_detail_images(self, page) -> list[str]:
        try:
            raw = page.evaluate(
                """() => Array.from(document.querySelectorAll('[class*=detail] img, [id*=detail] img')).map(el => ({
                    src: el.getAttribute('src') || el.getAttribute('data-src'),
                    w: el.naturalWidth || el.width,
                    h: el.naturalHeight || el.height
                }))"""
            )
        except Exception:
            return []
        out = []
        for item in raw or []:
            src = item.get("src")
            width, height = int(item.get("w") or 0), int(item.get("h") or 0)
            if not src or src.startswith("data:") or width < 200 or height < 200:
                continue
            out.append(src)
        return out
