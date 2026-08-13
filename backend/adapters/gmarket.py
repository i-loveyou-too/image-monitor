import os
import time
from datetime import datetime
from urllib.parse import parse_qs, urlencode, urlparse

from adapters.base import CrawlArtifacts, ImageCandidate, PlatformAdapter
from marketplace_browser_session import (
    MarketplaceBrowserSessionManager,
    document_responses,
    final_document_status,
)
from text_utils import clean_text, parse_price

CLOUDFLARE_WAIT_SECONDS = 30
OVERALL_BUDGET_SECONDS = 60
NAV_TIMEOUT_MS = 30000
GMARKET_CLOUDFLARE_REASON = "gmarket_cloudflare_challenge"

# Verified against the live item URL: the response is HTTP 429 and the rendered
# document is a bot-confirmation page, not a product document.
CHALLENGE_TOKENS = [
    "just a moment",
    "please wait",
    "잠시만 기다리십시오",
    "잠시만 기다려",
    "원활한 서비스 이용을 위한 간단한 확인 안내",
    "사람인지 확인하십시오",
    "봇(bot)이란",
    "cf-turnstile",
    "challenges.cloudflare.com",
    "cdn-cgi/challenge-platform",
]

GATE_HOST = "link.gmarket.co.kr"
ITEM_HOST = "item.gmarket.co.kr"
ITEM_PATH_PREFIX = "/item"


class GmarketAdapter(PlatformAdapter):
    """Gmarket adapter using a serialized, persistent, headful Chrome session."""

    def match_url(self, url: str) -> bool:
        host = (urlparse(url).hostname or "").lower()
        return "gmarket.co.kr" in host

    def crawl(self, url: str, artifact_dir: str) -> CrawlArtifacts:
        manager = MarketplaceBrowserSessionManager.instance()
        artifacts = manager.run_task(
            lambda page: self._crawl_on_page(page, url, artifact_dir)
        )
        if artifacts.status_reason == GMARKET_CLOUDFLARE_REASON:
            manager.shutdown()
        return artifacts

    def _crawl_on_page(self, page, url: str, artifact_dir: str) -> CrawlArtifacts:
        actions: list[str] = []
        start = time.time()
        target_url = self._resolve_gate_url(url)
        if target_url != url:
            actions.append("resolved_gate_url_locally")
        page.goto(target_url, wait_until="domcontentloaded", timeout=NAV_TIMEOUT_MS)
        actions.append("navigated_to_product_url")

        challenge = self._detect_challenge(page)
        if challenge:
            actions.append("cloudflare_challenge_detected")
            return self._blocked_artifacts(page, artifact_dir, actions, challenge)

        resolved, failure_reason = self._wait_for_product_ready(page, actions)
        final_url = self._current_url(page)
        page_title = page.title()

        if not resolved:
            screenshot_path = self._screenshot(page, artifact_dir)
            return CrawlArtifacts(
                final_page_url=final_url,
                page_title=page_title,
                page_content=page.content(),
                screenshot_path=screenshot_path,
                status_reason=failure_reason,
                images=[],
                platform="gmarket",
                debug=self._debug(page, actions),
            )

        ld_product = self._extract_json_ld_product(page)
        og_image, og_title = self._extract_og_meta(page)
        main_image = self._main_image_from_ld(ld_product) or og_image
        if not self._success_prerequisites_met(page, main_image):
            screenshot_path = self._screenshot(page, artifact_dir)
            return CrawlArtifacts(
                final_page_url=self._current_url(page),
                page_title=page.title(),
                page_content=page.content(),
                screenshot_path=screenshot_path,
                status_reason="gmarket_product_dom_not_confirmed",
                images=[],
                platform="gmarket",
                debug=self._debug(page, actions),
            )

        seller_name = self._extract_seller_name(page)
        category = self._extract_category(page)
        price = self._extract_price(page, ld_product)
        product_name = (
            clean_text((ld_product or {}).get("name"))
            or clean_text(og_title)
            or clean_text(page.title())
        )

        # Gmarket's real product DOM has not yet been reached in a live run.
        # Detail extraction stays disabled until its actual description region
        # can be inspected and distinguished from recommendations and banners.
        actions.append("detail_extraction_deferred_until_dom_confirmed")
        self._scroll_to_bottom(page, actions, start)
        page_content = page.content()
        screenshot_path = self._screenshot(page, artifact_dir)

        images: list[ImageCandidate] = []
        if main_image:
            images.append(ImageCandidate(url=self._normalize(main_image), role="main"))
            actions.append("extracted_main_image")

        unique_images = list(dict.fromkeys((img.url, img.role) for img in images))

        return CrawlArtifacts(
            final_page_url=final_url,
            page_title=page_title,
            page_content=page_content,
            screenshot_path=screenshot_path,
            images=[ImageCandidate(url=u, role=role) for u, role in unique_images],
            platform="gmarket",
            category=category,
            seller_name=seller_name,
            product_name=product_name,
            price=price,
            debug=self._debug(page, actions),
        )

    def extract_images(self, url: str) -> list[str]:
        artifacts = self.crawl(url, artifact_dir=".")
        return [img.url for img in artifacts.images]

    def extract_meta(self, url: str) -> dict:
        return {}

    def _resolve_gate_url(self, url: str) -> str:
        parsed = urlparse(url)
        if (parsed.hostname or "").lower() != GATE_HOST:
            return url
        query = parse_qs(parsed.query)
        item_no = query.get("item-no", [None])[0]
        if not item_no:
            return url
        target_query = {"goodscode": item_no}
        lcd = query.get("lcd", [None])[0]
        if lcd:
            target_query["lcd"] = lcd
        return f"https://{ITEM_HOST}/Item?{urlencode(target_query)}"

    def _debug(self, page, actions: list[str], **extra) -> dict:
        return {
            "actions": actions,
            "document_responses": document_responses(page),
            "final_document_status": final_document_status(page),
            **extra,
        }

    def _current_url(self, page) -> str:
        # See adapters/auction.py: page.url can lag behind a client-side
        # redirect that a challenge intercepts; window.location.href is the
        # reliable source of truth.
        try:
            return page.evaluate("() => window.location.href")
        except Exception:
            return page.url

    def _time_left(self, start: float) -> float:
        return OVERALL_BUDGET_SECONDS - (time.time() - start)

    def _wait_for_product_ready(self, page, actions: list[str]) -> tuple[bool, str | None]:
        deadline = time.time() + CLOUDFLARE_WAIT_SECONDS
        while time.time() < deadline:
            if self._detect_challenge(page):
                actions.append("cloudflare_challenge_detected")
                return False, GMARKET_CLOUDFLARE_REASON
            if self._product_dom_ready(page):
                actions.append("product_dom_ready")
                return True, None
            time.sleep(1)
        return False, "product_dom_not_found"

    def _detect_challenge(self, page) -> dict | None:
        response_status = final_document_status(page)
        if response_status in {403, 429}:
            return {
                "reason": GMARKET_CLOUDFLARE_REASON,
                "token": f"http_{response_status}",
                "title": page.title() or "",
                "detected_at": datetime.utcnow().isoformat(),
            }
        try:
            title = page.title() or ""
            body_text = page.evaluate("() => document.body ? document.body.innerText : ''") or ""
            html = page.content() or ""
        except Exception:
            return None
        haystack = " ".join([title, body_text[:3000], html[:3000]]).lower()
        for token in CHALLENGE_TOKENS:
            if token.lower() in haystack:
                return {
                    "reason": GMARKET_CLOUDFLARE_REASON,
                    "token": token,
                    "title": title,
                    "detected_at": datetime.utcnow().isoformat(),
                }
        return None

    def _blocked_artifacts(
        self, page, artifact_dir: str, actions: list[str], challenge: dict
    ) -> CrawlArtifacts:
        screenshot_path = self._screenshot(page, artifact_dir)
        return CrawlArtifacts(
            final_page_url=self._current_url(page),
            page_title=page.title(),
            page_content=page.content(),
            screenshot_path=screenshot_path,
            status_reason=GMARKET_CLOUDFLARE_REASON,
            images=[],
            platform="gmarket",
            debug=self._debug(
                page,
                actions,
                challenge=challenge,
                title=challenge.get("title"),
                detected_at=challenge.get("detected_at"),
            ),
        )

    def _product_dom_ready(self, page) -> bool:
        # No confirmed CSS class names exist for Gmarket's real item page (every
        # live attempt in this session hit the bot-check page first - see the
        # completion report). Reading was deliberately kept to structured,
        # low-guesswork signals instead of an invented selector: a
        # schema.org Product block, or OpenGraph product meta, either of
        # which a real rendered item page is expected to carry.
        try:
            has_ld_product = page.evaluate(
                """() => Array.from(document.querySelectorAll('script[type="application/ld+json"]'))
                    .some(s => { try { const d = JSON.parse(s.textContent);
                        const items = Array.isArray(d) ? d : [d];
                        return items.some(i => i && i['@type'] === 'Product'); } catch (e) { return false; } })"""
            )
            has_og = page.evaluate(
                "() => !!(document.querySelector('meta[property=\"og:image\"]') && "
                "document.querySelector('meta[property=\"og:title\"]'))"
            )
            return bool(has_ld_product or has_og)
        except Exception:
            return False

    def _success_prerequisites_met(self, page, main_image: str | None) -> bool:
        if self._detect_challenge(page):
            return False
        current_url = self._current_url(page)
        host = (urlparse(current_url).hostname or "").lower()
        path = urlparse(current_url).path.lower()
        if host != ITEM_HOST or not path.startswith(ITEM_PATH_PREFIX):
            return False
        return self._product_dom_ready(page) and bool(main_image)

    def _scroll_to_bottom(self, page, actions: list[str], start: float, max_steps: int = 8) -> None:
        last_height = page.evaluate("() => document.body.scrollHeight")
        for step in range(1, max_steps + 1):
            if self._time_left(start) < 8:
                break
            page.evaluate("() => window.scrollBy(0, 1600)")
            actions.append(f"scrolled_step_{step}")
            time.sleep(0.6)
            new_height = page.evaluate("() => document.body.scrollHeight")
            at_bottom = page.evaluate(
                "() => (window.innerHeight + window.scrollY) >= document.body.scrollHeight - 50"
            )
            if at_bottom and new_height == last_height:
                break
            last_height = new_height
        actions.append("reached_page_bottom")
        time.sleep(1)  # let any lazy-loaded images finish requesting

    def _screenshot(self, page, artifact_dir: str) -> str:
        screenshot_path = os.path.join(artifact_dir, "page_full.png")
        page.screenshot(path=screenshot_path, full_page=True)
        return screenshot_path

    def _extract_json_ld_product(self, page) -> dict | None:
        import json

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
            except (TypeError, ValueError):
                continue
            candidates = data if isinstance(data, list) else [data]
            for item in candidates:
                if isinstance(item, dict) and item.get("@type") == "Product":
                    return item
        return None

    def _main_image_from_ld(self, ld_product: dict | None) -> str | None:
        main_image = (ld_product or {}).get("image")
        if isinstance(main_image, list):
            main_image = main_image[0] if main_image else None
        return main_image if isinstance(main_image, str) and main_image else None

    def _extract_og_meta(self, page) -> tuple[str | None, str | None]:
        try:
            og_image = page.evaluate(
                "() => { const e = document.querySelector('meta[property=\"og:image\"]'); "
                "return e ? e.getAttribute('content') : null; }"
            )
            og_title = page.evaluate(
                "() => { const e = document.querySelector('meta[property=\"og:title\"]'); "
                "return e ? e.getAttribute('content') : null; }"
            )
            return og_image, og_title
        except Exception:
            return None, None

    def _extract_seller_name(self, page) -> str | None:
        try:
            texts = page.evaluate(
                "() => Array.from(document.querySelectorAll('[class*=seller], [class*=Seller]'))"
                ".map(el => el.innerText)"
            )
        except Exception:
            return None
        for raw_text in texts or []:
            cleaned = clean_text(raw_text)
            if cleaned and len(cleaned) <= 30 and "\n" not in (raw_text or ""):
                return cleaned
        return None

    def _extract_category(self, page) -> str | None:
        try:
            segments = page.evaluate(
                "() => Array.from(document.querySelectorAll("
                "'[class*=location] a, [class*=Location] a, .cate_list a, [class*=breadcrumb] a'"
                ")).map(a => a.innerText.trim()).filter(Boolean)"
            )
        except Exception:
            return None
        return " > ".join(clean_text(s) for s in segments if clean_text(s)) if segments else None

    def _extract_price(self, page, ld_product: dict | None) -> int | None:
        try:
            texts = page.evaluate(
                "() => Array.from(document.querySelectorAll('[class*=price] strong, [class*=Price] strong'))"
                ".map(el => el.innerText)"
            )
        except Exception:
            texts = []
        for raw_text in texts or []:
            cleaned = (raw_text or "").replace("판매가", "").strip()
            price = parse_price(cleaned)
            if price:
                return price
        if ld_product:
            offers = ld_product.get("offers")
            if isinstance(offers, dict):
                price = parse_price(offers.get("price"))
                if price:
                    return price
            description = ld_product.get("description")
            price = parse_price(description)
            if price:
                return price
        return None

    def _normalize(self, url: str) -> str:
        return f"https:{url}" if url.startswith("//") else url
