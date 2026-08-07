import json
import re
import time
from urllib.parse import urlparse

from playwright.sync_api import sync_playwright

from adapters.base import CrawlArtifacts, ImageCandidate, PlatformAdapter
from text_utils import clean_text, parse_price, remove_phone_number


class CjOnstyleAdapter(PlatformAdapter):
    AS_LABELS = {
        "A/S 책임자와 전화번호",
        "A/S 책임자 및 전화번호",
        "AS 책임자와 전화번호",
    }
    MANUFACTURER_LABELS = {
        "제조자, 수입품의 경우 수입자를 함께 표기",
        "제조자, 수입품의 경우 수입자를 함께 표기 (병행수입의 경우 병행수입 여부로 대체 가능)",
    }
    CONSIGNMENT_LABELS = {"위탁판매자정보", "위탁판매자 정보"}
    INVALID_SELLER_TOKENS = (
        "고객센터",
        "cj온스타일",
        "cjonstyle",
        "해외직수입품",
        "a/s불가",
        "as불가",
    )

    def match_url(self, url: str) -> bool:
        host = (urlparse(url).hostname or "").lower()
        return "cjonstyle.com" in host

    def crawl(self, url: str, artifact_dir: str) -> CrawlArtifacts:
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            context = browser.new_context(
                viewport={"width": 1440, "height": 2200},
                user_agent=(
                    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                    "AppleWebKit/537.36 (KHTML, like Gecko) "
                    "Chrome/124.0.0.0 Safari/537.36"
                ),
            )
            page = context.new_page()
            page.goto(url, wait_until="domcontentloaded", timeout=60000)
            time.sleep(2)
            for _ in range(6):
                page.mouse.wheel(0, 1600)
                time.sleep(0.5)

            final_url = page.url
            page_title = page.title()
            page_content = page.content()
            screenshot_path = f"{artifact_dir}\\page_full.png"
            page.screenshot(path=screenshot_path, full_page=True)

            product = self._extract_json_ld_product(page)
            product_no = self._extract_product_no(final_url)

            main_raw = page.evaluate(
                """() => Array.from(document.querySelectorAll('.prd_img img')).map((el) => ({
                    src: el.getAttribute('src'),
                    w: el.naturalWidth || el.width,
                    h: el.naturalHeight || el.height
                }))"""
            )

            category_segments = page.evaluate(
                """() => Array.from(document.querySelectorAll('.u_breadcrumbs_wrap ul li a'))
                    .map((a) => a.innerText.trim())"""
            )
            category_segments = [segment for segment in category_segments if segment]

            product_name = clean_text((product or {}).get("name")) or self._text(page, "h3.prd_tit")
            offers = (product or {}).get("offers") or {}
            price = parse_price(offers.get("price")) if isinstance(offers, dict) else None

            info_rows = self._extract_info_rows(page)
            seller_name, seller_name_source, removed_phone = self._extract_seller_name(info_rows)

            detail_raw = []
            detail_frame = None
            for frame in page.frames:
                if "itemExplainAreaInfo" in (frame.url or ""):
                    detail_frame = frame
                    break
            if detail_frame:
                try:
                    detail_frame.wait_for_load_state("domcontentloaded", timeout=15000)
                except Exception:
                    pass
                time.sleep(1)
                detail_raw = detail_frame.evaluate(
                    """() => Array.from(document.querySelectorAll('img')).map((el) => ({
                        src: el.getAttribute('src') || el.getAttribute('data-src') || el.getAttribute('data-original'),
                        w: el.naturalWidth || el.width,
                        h: el.naturalHeight || el.height
                    }))"""
                )

            browser.close()

        images: list[ImageCandidate] = []
        best_by_identity: dict[str, tuple[int, str]] = {}
        for item in main_raw:
            src = item.get("src")
            if not src or self._is_placeholder(src):
                continue
            if product_no and product_no not in src:
                continue
            normalized = self._normalize(src)
            identity, area = self._image_identity_and_size(normalized)
            if identity not in best_by_identity or area > best_by_identity[identity][0]:
                best_by_identity[identity] = (area, normalized)
        for _, url_ in best_by_identity.values():
            images.append(ImageCandidate(url=url_, role="main"))

        for item in detail_raw:
            src = item.get("src")
            width = int(item.get("w") or 0)
            height = int(item.get("h") or 0)
            if not src or self._is_placeholder(src):
                continue
            if width <= 1 or height <= 1:
                continue
            if "icon" in src.lower():
                continue
            images.append(ImageCandidate(url=self._normalize(src), role="detail"))

        unique_images = list(dict.fromkeys((img.url, img.role) for img in images))

        return CrawlArtifacts(
            final_page_url=final_url,
            page_title=page_title,
            page_content=page_content,
            screenshot_path=screenshot_path,
            images=[ImageCandidate(url=u, role=role) for u, role in unique_images],
            platform="CJ온스타일",
            category=" > ".join(category_segments) if category_segments else None,
            seller_name=seller_name,
            seller_name_source=seller_name_source,
            product_name=product_name,
            price=price,
            debug={
                "as_manager_raw": self._first_present(info_rows, self.AS_LABELS),
                "removed_phone": removed_phone,
                "manufacturer_importer_raw": self._find_value(info_rows, self.MANUFACTURER_LABELS),
                "consignment_info_raw": self._find_value(info_rows, self.CONSIGNMENT_LABELS),
                "info_rows": info_rows,
            },
        )

    def extract_images(self, url: str) -> list[str]:
        artifacts = self.crawl(url, artifact_dir=".")
        return [img.url for img in artifacts.images]

    def extract_meta(self, url: str) -> dict:
        return {}

    def _extract_info_rows(self, page) -> dict[str, str]:
        self._open_info_area(page)
        rows = page.evaluate(
            """() => {
                const root = document.querySelector('#_INFO') || document;
                const result = {};
                const add = (label, value) => {
                    const l = (label || '').replace(/\\s+/g, ' ').trim();
                    const v = (value || '').replace(/\\s+/g, ' ').trim();
                    if (l && v) result[l] = v;
                };
                for (const tr of root.querySelectorAll('table.info_tbl_lst tr, table tr')) {
                    add(tr.querySelector('th')?.innerText, tr.querySelector('td')?.innerText);
                }
                for (const dl of root.querySelectorAll('dl')) {
                    add(dl.querySelector('dt')?.innerText, dl.querySelector('dd')?.innerText);
                }
                return result;
            }"""
        )
        cleaned: dict[str, str] = {}
        for key, value in rows.items():
            clean_key = clean_text(key)
            clean_value = clean_text(value)
            if clean_key and clean_value:
                cleaned[clean_key] = clean_value
        return cleaned

    def _open_info_area(self, page) -> None:
        for selector in ("#infoTab", "text=혜택/배송", "text=상품정보"):
            try:
                page.locator(selector).first.click(timeout=10000)
                time.sleep(1)
                break
            except Exception:
                continue
        try:
            page.locator("#_INFO, #_basicItemInfo, .info_tbl_lst").first.wait_for(
                state="visible", timeout=10000
            )
        except Exception:
            pass

    def _extract_seller_name(self, info_rows: dict[str, str]) -> tuple[str, str, str | None]:
        removed_phone = None
        for label in self.AS_LABELS:
            raw = info_rows.get(label)
            if not raw:
                continue
            company, removed = remove_phone_number(raw)
            if removed and not removed_phone:
                removed_phone = removed
            company = self._normalize_candidate(company)
            if company:
                return company, "as_manager", removed

        manufacturer_raw = self._find_value(info_rows, self.MANUFACTURER_LABELS)
        manufacturer = self._normalize_candidate(self._manufacturer_candidate(manufacturer_raw))
        if manufacturer:
            return manufacturer, "manufacturer_importer", removed_phone

        consignment_raw = self._find_value(info_rows, self.CONSIGNMENT_LABELS)
        consignment = self._normalize_candidate(consignment_raw)
        if consignment:
            return consignment, "consignment_info", removed_phone

        return "CJ온스타일", "platform_fallback", removed_phone

    def _manufacturer_candidate(self, raw: str | None) -> str | None:
        if not raw:
            return None
        parts = [clean_text(part) for part in re.split(r"[/,|]", raw)]
        for part in parts:
            if not part:
                continue
            lowered = part.lower()
            if lowered in {"아디다스", "adidas", "병행수입", "일반수입", "수입자", "제조자"}:
                continue
            return part
        return None

    def _normalize_candidate(self, value: str | None) -> str | None:
        text = clean_text(value)
        if not text:
            return None
        text = re.sub(r"^[\s,./\-_:;|()[\]{}<>]+|[\s,./\-_:;|()[\]{}<>]+$", "", text)
        text = clean_text(text)
        if not text:
            return None
        lowered = text.lower()
        normalized_lowered = lowered.replace(" ", "")
        for token in self.INVALID_SELLER_TOKENS:
            if token in lowered or token in normalized_lowered:
                return None
        if re.fullmatch(r"[0-9()\-\s]+", text):
            return None
        if lowered in {"cj온스타일", "cjonstyle"}:
            return None
        return text

    def _first_present(self, rows: dict[str, str], labels: set[str]) -> str | None:
        for label in labels:
            if label in rows:
                return rows[label]
        return None

    def _find_value(self, rows: dict[str, str], labels: set[str]) -> str | None:
        direct = self._first_present(rows, labels)
        if direct:
            return direct
        normalized_labels = [clean_text(label) for label in labels]
        for key, value in rows.items():
            normalized_key = clean_text(key)
            if not normalized_key:
                continue
            for label in normalized_labels:
                if not label:
                    continue
                if label in normalized_key or normalized_key in label:
                    return value
        return None

    def _extract_json_ld_product(self, page) -> dict | None:
        try:
            blocks = page.evaluate(
                "() => Array.from(document.querySelectorAll('script[type=\"application/ld+json\"]'))"
                ".map((s) => s.textContent)"
            )
        except Exception:
            return None
        for block in blocks:
            try:
                data = json.loads(block)
            except (TypeError, ValueError):
                continue
            candidates = data if isinstance(data, list) else [data]
            for item in candidates:
                if isinstance(item, dict) and item.get("@type") == "Product":
                    return item
        return None

    def _text(self, page, selector: str) -> str | None:
        try:
            locator = page.locator(selector).first
            if locator.count() == 0:
                return None
            return clean_text(locator.inner_text(timeout=2000))
        except Exception:
            return None

    def _is_placeholder(self, url: str) -> bool:
        return url.startswith("data:") or not url.strip()

    def _normalize(self, url: str) -> str:
        return f"https:{url}" if url.startswith("//") else url

    def _image_identity_and_size(self, url: str) -> tuple[str, int]:
        match = re.search(r"/fit-in/(\d+)x(\d+)/", url)
        if not match:
            return url, 0
        width, height = int(match.group(1)), int(match.group(2))
        identity = url[: match.start()] + url[match.end() :]
        return identity, width * height

    def _extract_product_no(self, url: str) -> str | None:
        match = re.search(r"/p/item/(\d+)", url)
        return match.group(1) if match else None
