import os
import time
from datetime import datetime
from urllib.parse import urlparse

from browser_session import BrowserSessionManager
from adapters.base import CrawlArtifacts, ImageCandidate, PlatformAdapter
from text_utils import clean_text, parse_price

LOGIN_WAIT_SECONDS = 20
NAVER_SHOPPING_HOSTS = {
    "shopping.naver.com",
    "search.shopping.naver.com",
    "m.shopping.naver.com",
    "msearch.shopping.naver.com",
}


class NaverShoppingAdapter(PlatformAdapter):
    """Naver Shopping catalog/outlink entry points using the real Chrome profile."""

    def match_url(self, url: str) -> bool:
        host = (urlparse(url).hostname or "").lower()
        return host in NAVER_SHOPPING_HOSTS

    def crawl(self, url: str, artifact_dir: str) -> CrawlArtifacts:
        manager = BrowserSessionManager.instance()
        return manager.run_task(lambda page: self._crawl_on_page(page, url, artifact_dir))

    def _crawl_on_page(self, page, url: str, artifact_dir: str) -> CrawlArtifacts:
        actions = ["direct_navigation"]
        responses = _attach_document_trace(page)
        page.goto(url, wait_until="domcontentloaded", timeout=30000)
        page.wait_for_timeout(2000)

        final_url = page.url
        page_title = page.title()
        page_content = page.content()
        blocked_reason = _naver_block_reason(page, responses)
        screenshot_path = _screenshot(page, artifact_dir)

        if blocked_reason:
            actions.append("naver_block_detected")
            return CrawlArtifacts(
                final_page_url=final_url,
                page_title=page_title,
                page_content=page_content,
                screenshot_path=screenshot_path,
                status_reason=blocked_reason,
                images=[],
                platform="naver_shopping",
                debug=_debug(actions, responses, blocked_reason),
            )

        host = (urlparse(final_url).hostname or "").lower()
        if host not in NAVER_SHOPPING_HOSTS:
            actions.append("redirected_to_seller")
        else:
            actions.append("naver_shopping_page_reached")

        # No product selector or seller handoff is enabled until a normal
        # shopping page/outlink has been reached and inspected in a live run.
        return CrawlArtifacts(
            final_page_url=final_url,
            page_title=page_title,
            page_content=page_content,
            screenshot_path=screenshot_path,
            images=[],
            platform="naver_shopping",
            product_name=clean_text(page_title),
            debug=_debug(actions, responses, None),
        )

    def extract_images(self, url: str) -> list[str]:
        return [image.url for image in self.crawl(url, artifact_dir=".").images]

    def extract_meta(self, url: str) -> dict:
        return {}


class SmartstoreAdapter(PlatformAdapter):
    """smartstore.naver.com requires an authenticated Naver session for
    almost every product page; without one it redirects straight to
    nid.naver.com. A headful, persistent Chrome profile doesn't change that
    (there is no login cookie in the profile and we don't automate logging
    in), so this adapter's job is mainly to detect that redirect quickly,
    record it precisely, and get out — not to force a way through it."""

    def match_url(self, url: str) -> bool:
        host = (urlparse(url).hostname or "").lower()
        return "smartstore.naver.com" in host

    def crawl(self, url: str, artifact_dir: str) -> CrawlArtifacts:
        manager = BrowserSessionManager.instance()
        # All Playwright calls below must run on BrowserSessionManager's one
        # dedicated worker thread (see browser_session.py) — never on
        # whatever FastAPI threadpool thread happens to call crawl().
        return manager.run_task(lambda page: self._crawl_on_page(page, url, artifact_dir))

    def crawl_seller(
        self, url: str, artifact_dir: str, *, seller_name: str | None = None, product_id: str | None = None
    ) -> CrawlArtifacts:
        manager = BrowserSessionManager.instance()
        return manager.run_task(
            lambda page: self._crawl_on_page(
                page,
                url,
                artifact_dir,
                expected_seller_name=seller_name,
                requested_product_id=product_id,
            )
        )

    def _crawl_on_page(
        self,
        page,
        url: str,
        artifact_dir: str,
        *,
        expected_seller_name: str | None = None,
        requested_product_id: str | None = None,
    ) -> CrawlArtifacts:
        actions: list[str] = []
        responses = _attach_document_trace(page)

        actions.append(f"input_url:{url}")
        if requested_product_id:
            actions.append(f"requested_product_id:{requested_product_id}")
        if expected_seller_name:
            actions.append(f"expected_seller_name:{expected_seller_name}")
        page.goto(url, wait_until="domcontentloaded", timeout=30000)
        actions.append("navigated_to_gate_url")

        blocked_reason = None
        deadline = time.time() + LOGIN_WAIT_SECONDS
        while time.time() < deadline:
            blocked_reason = _naver_block_reason(page, responses)
            if blocked_reason:
                break
            host = urlparse(page.url).hostname or ""
            if host == "smartstore.naver.com" and self._product_dom_present(page):
                break
            time.sleep(1)

        final_url = page.url
        page_title = page.title()
        page_content = page.content()
        preloaded_state = self._extract_preloaded_state(page, requested_product_id, expected_seller_name)
        if preloaded_state.get("found"):
            actions.append("found_preloaded_state")
            if preloaded_state.get("store_slug"):
                actions.append(f"extracted_channel_url:{preloaded_state.get('store_slug')}")
            if preloaded_state.get("channel_name"):
                actions.append(f"extracted_channel_name:{preloaded_state.get('channel_name')}")
            if preloaded_state.get("channel_no"):
                actions.append(f"extracted_channel_no:{preloaded_state.get('channel_no')}")
        else:
            actions.append("missing_preloaded_state")

        if blocked_reason:
            actions.append("redirected_to_naver_login_or_captcha")
            screenshot_path = _screenshot(page, artifact_dir)
            return CrawlArtifacts(
                final_page_url=final_url,
                page_title=page_title,
                page_content=page_content,
                screenshot_path=screenshot_path,
                status_reason=blocked_reason,
                images=[],
                platform="smartstore",
                debug=_debug(actions, responses, blocked_reason, preloaded_state=preloaded_state),
            )

        actions.append("redirected_to_product_url")

        self._click_if_present(page, ["text=상세정보", "text=더보기", "text=상품정보"], "clicked_expand_button", actions)

        for step in range(1, 9):
            page.mouse.wheel(0, 1600)
            actions.append(f"scrolled_step_{step}")
            time.sleep(0.6)
        actions.append("reached_page_bottom")
        time.sleep(1)

        product_name = self._text(page, "h3.top_product_info_title, h3[class*=title]") or clean_text(page_title)
        seller_name = (
            self._text(page, "[class*=seller_info] strong, a[class*=seller_name]")
            or preloaded_state.get("channel_name")
        )
        price_text = self._text(page, "[class*=lowestPrice] strong, [class*=price] strong")
        price = parse_price(price_text)
        category = self._extract_category(page)

        main_raw = page.evaluate(
            """() => Array.from(document.querySelectorAll('[class*=thumbnail] img, [class*=Thumbnail] img')).map(el => ({
                src: el.getAttribute('src') || el.getAttribute('data-src')
            }))"""
        )

        detail_raw = []
        detail_frame = None
        for frame in page.frames:
            if "NaverPay" not in (frame.url or "") and "product" in (frame.url or "").lower():
                detail_frame = frame
                break
        if detail_frame is None:
            # SmartStore usually renders the detail description inline
            # (no iframe) inside a dedicated content container.
            detail_raw = page.evaluate(
                """() => Array.from(document.querySelectorAll('[class*=se-main-container] img, [class*=detail] img')).map(el => ({
                    src: el.getAttribute('src') || el.getAttribute('data-src'),
                    w: el.naturalWidth || el.width,
                    h: el.naturalHeight || el.height
                }))"""
            )
            if detail_raw:
                actions.append("entered_detail_iframe")
        else:
            actions.append("entered_detail_iframe")
            try:
                detail_frame.wait_for_load_state("domcontentloaded", timeout=10000)
            except Exception:
                pass
            detail_raw = detail_frame.evaluate(
                """() => Array.from(document.querySelectorAll('img')).map(el => ({
                    src: el.getAttribute('src') || el.getAttribute('data-src'),
                    w: el.naturalWidth || el.width,
                    h: el.naturalHeight || el.height
                }))"""
            )

        screenshot_path = _screenshot(page, artifact_dir)

        images: list[ImageCandidate] = []
        for item in main_raw:
            src = item.get("src")
            if src and not src.startswith("data:"):
                images.append(ImageCandidate(url=src, role="main"))
        if images:
            actions.append("extracted_main_images")

        for item in detail_raw:
            src = item.get("src")
            width, height = int(item.get("w") or 0), int(item.get("h") or 0)
            if not src or src.startswith("data:"):
                continue
            if width <= 1 or height <= 1:
                continue
            images.append(ImageCandidate(url=src, role="detail"))
        if detail_raw:
            actions.append("extracted_detail_images")

        unique_images = list(dict.fromkeys((img.url, img.role) for img in images))

        return CrawlArtifacts(
            final_page_url=final_url,
            page_title=page_title,
            page_content=page_content,
            screenshot_path=screenshot_path,
            images=[ImageCandidate(url=u, role=role) for u, role in unique_images],
            platform="smartstore",
            category=category,
            seller_name=seller_name,
            product_name=product_name,
            price=price,
            debug=_debug(actions, responses, None, preloaded_state=preloaded_state),
        )

    def extract_images(self, url: str) -> list[str]:
        artifacts = self.crawl(url, artifact_dir=".")
        return [img.url for img in artifacts.images]

    def extract_meta(self, url: str) -> dict:
        return {}

    def _has_captcha_iframe(self, page) -> bool:
        try:
            return page.locator("iframe[id*=captcha], iframe[id*=ncaptcha]").count() > 0
        except Exception:
            return False

    def _product_dom_present(self, page) -> bool:
        try:
            return page.locator("h3.top_product_info_title, [class*=se-main-container]").count() > 0
        except Exception:
            return False

    def _click_if_present(self, page, selectors: list[str], action_name: str, actions: list[str]) -> None:
        for selector in selectors:
            try:
                locator = page.locator(selector).first
                if locator.count() == 0:
                    continue
                locator.click(timeout=3000)
                actions.append(action_name)
                time.sleep(0.8)
                return
            except Exception:
                continue
        actions.append(f"skipped_{action_name}")

    def _text(self, page, selector: str) -> str | None:
        try:
            locator = page.locator(selector).first
            if locator.count() == 0:
                return None
            return clean_text(locator.inner_text(timeout=2000))
        except Exception:
            return None

    def _extract_category(self, page) -> str | None:
        try:
            segments = page.evaluate(
                """() => Array.from(document.querySelectorAll('[class*=breadcrumb] a, [class*=Breadcrumb] a')).map(a => a.innerText.trim())"""
            )
            segments = [s for s in segments if s]
            return " > ".join(segments) if segments else None
        except Exception:
            return None

    def _extract_preloaded_state(
        self, page, requested_product_id: str | None, expected_seller_name: str | None
    ) -> dict[str, object]:
        try:
            host = (urlparse(page.url).hostname or "").lower()
            if host != "smartstore.naver.com" or not self._product_dom_present(page):
                return {"found": False, "reason": "not_normal_smartstore_product_page"}
            return page.evaluate(
                """({ requestedProductId, expectedSellerName }) => {
                    const state = window.__PRELOADED_STATE__;
                    if (!state || typeof state !== 'object') {
                        return { found: false, reason: 'missing_window_preloaded_state' };
                    }
                    const channel = state.channel || {};
                    const common = state.commonSetting || {};
                    const simpleProduct = state.simpleProductForDetailPage || {};
                    const epInfo = simpleProduct.epInfo || {};
                    const storeSlug = channel.url || null;
                    const brandUrl = channel.brandUrl || null;
                    const productId = simpleProduct.id != null ? String(simpleProduct.id) : null;
                    const serverLocationPath = state.serverLocationPath || null;
                    const finalUrl = window.location.href;
                    const expectedPath = (storeSlug || brandUrl) && productId
                        ? `/${storeSlug || brandUrl}/products/${productId}`
                        : null;
                    const mismatches = [];
                    if (requestedProductId && productId && String(requestedProductId) !== productId) {
                        mismatches.push('product_id');
                    }
                    if (expectedSellerName && channel.channelName && expectedSellerName !== channel.channelName) {
                        mismatches.push('seller_name');
                    }
                    if (expectedPath && finalUrl && !finalUrl.includes(expectedPath)) {
                        mismatches.push('final_url');
                    }
                    if (expectedPath && serverLocationPath && !serverLocationPath.includes(expectedPath)) {
                        mismatches.push('server_location_path');
                    }
                    return {
                        found: true,
                        store_slug: storeSlug,
                        brand_url: brandUrl,
                        channel_name: channel.channelName || null,
                        channel_no: common.channelNo || channel.id || simpleProduct.channel?.channelNo || null,
                        account_no: channel.accountNo || simpleProduct.channel?.accountNo || null,
                        product_id: productId,
                        sync_nv_mid: epInfo.syncNvMid != null ? String(epInfo.syncNvMid) : null,
                        server_location_path: serverLocationPath,
                        final_url: finalUrl,
                        valid_for_cache: mismatches.length === 0 && !!(storeSlug || brandUrl) && !!productId,
                        validation_mismatches: mismatches,
                    };
                }""",
                {"requestedProductId": requested_product_id, "expectedSellerName": expected_seller_name},
            )
        except Exception as exc:
            return {"found": False, "reason": type(exc).__name__}


def _attach_document_trace(page) -> list[dict[str, object]]:
    responses: list[dict[str, object]] = []

    def record(response) -> None:
        try:
            if response.request.resource_type == "document" and response.frame == page.main_frame:
                responses.append({"url": response.url, "status": response.status})
        except Exception:
            return

    page.on("response", record)
    return responses


def _naver_block_reason(page, responses: list[dict[str, object]]) -> str | None:
    host = (urlparse(page.url).hostname or "").lower()
    if host == "nid.naver.com":
        return "redirected_to_naver_login"

    statuses = [item.get("status") for item in responses]
    if 418 in statuses:
        return "naver_http_418"

    try:
        title = page.title() or ""
        body = page.locator("body").inner_text(timeout=2000) if page.locator("body").count() else ""
        html = page.content()
    except Exception:
        title, body, html = "", "", ""
    haystack = " ".join([title, body[:5000], html[:7000]]).lower()
    challenge_tokens = [
        "보안 확인을 완료해 주세요",
        "ncaptcha",
        "captcha",
        "비정상적인 접근",
        "접근이 제한",
        "서비스 이용이 제한",
    ]
    if 405 in statuses or any(token.lower() in haystack for token in challenge_tokens):
        return "naver_security_challenge"
    return None


def _screenshot(page, artifact_dir: str) -> str:
    screenshot_path = os.path.join(artifact_dir, "page_full.png")
    page.screenshot(path=screenshot_path, full_page=True)
    return screenshot_path


def _debug(
    actions: list[str],
    responses: list[dict[str, object]],
    blocked_reason: str | None,
    *,
    preloaded_state: dict[str, object] | None = None,
) -> dict:
    final_status = responses[-1].get("status") if responses else None
    return {
        "actions": actions,
        "document_responses": responses,
        "final_document_status": final_status,
        "detected_at": datetime.utcnow().isoformat() if blocked_reason else None,
        "blocked_reason": blocked_reason,
        "smartstore_preloaded_state": preloaded_state,
    }
