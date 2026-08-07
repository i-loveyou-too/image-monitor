"""Coupang collectability diagnostic: requests vs. Playwright (headful,
persistent) vs. Selenium (headful, persistent), run against the same set of
product URLs, so the actual blocking mechanism (if any) can be read off
real, recorded behavior instead of assumed.

No proxy, no captcha bypass, no login automation, no human clicks. Default
User-Agent only for the browser-driven methods (Chrome supplies its own);
`requests` uses an explicit desktop UA string since it has no browser engine
to source one from.

Usage:
    python diagnose_coupang.py "<url1>" ["<url2>" ...]
"""

import json
import os
import sys
import time
from datetime import datetime
from urllib.parse import urlparse

import requests
from bs4 import BeautifulSoup

LOG_DIR = os.path.join(os.path.dirname(__file__), "diagnostics", "coupang")
PLAYWRIGHT_PROFILE_DIR = r"C:\image-monitor\chrome-profile-coupang-playwright"
SELENIUM_PROFILE_DIR = r"C:\image-monitor\chrome-profile-coupang-selenium"
NAV_TIMEOUT_MS = 30000
SETTLE_SECONDS = 3

REQUESTS_UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
)

WAF_TOKENS = [
    "access denied",
    "you don't have permission",
    "잠시 후 다시 시도",
    "일시적으로 접속이 원활하지",
    "보안문자",
    "captcha",
    "비정상적인 접근",
    "로봇이 아닙니다",
]

PRODUCT_TITLE_SELECTORS = ["h1.prod-buy-header__title", "h2.prod-buy-header__title", "[class*=prod-buy-header__title]"]
PRICE_SELECTORS = ["[class*=total-price] strong", "[class*=prod-price] [class*=total-price]", "span.total-price strong"]
SELLER_SELECTORS = ["[class*=prod-sold-by] a", "[class*=seller-info] a", "a[class*=sold-by]"]
CATEGORY_SELECTORS = ["[class*=breadcrumb] a", "ul.breadcrumb a"]
MAIN_IMAGE_SELECTORS = ["[class*=prod-image__item] img", "[class*=twc-relative] img.prod-image__detail"]
DETAIL_IMAGE_SELECTORS = ["[class*=product-detail] img", "[class*=vendor-item-detail] img", "div.detail-content img"]


def _looks_blocked(title: str | None, content: str | None, status: int | None) -> str | None:
    haystack = f"{title or ''} {(content or '')[:5000]}".lower()
    for token in WAF_TOKENS:
        if token in haystack:
            return f"waf_token:{token}"
    if status in (403, 429):
        return f"http_status:{status}"
    return None


def diagnose_requests(url: str) -> dict:
    record = {"method": "requests", "input_url": url}
    try:
        resp = requests.get(
            url,
            headers={"User-Agent": REQUESTS_UA, "Accept-Language": "ko-KR,ko;q=0.9"},
            timeout=30,
            allow_redirects=True,
        )
        soup = BeautifulSoup(resp.text, "html.parser")
        title_tag = soup.find("title")
        title = title_tag.text.strip() if title_tag else None
        record.update({
            "final_url": resp.url,
            "http_status": resp.status_code,
            "title": title,
            "redirect_chain": [{"status": r.status_code, "url": r.url} for r in resp.history] + [{"status": resp.status_code, "url": resp.url}],
            "blocked_reason": _looks_blocked(title, resp.text, resp.status_code),
            "product_name": _first_text(soup, PRODUCT_TITLE_SELECTORS),
            "seller_name": _first_text(soup, SELLER_SELECTORS),
            "price": _first_text(soup, PRICE_SELECTORS),
            "category": _first_text(soup, CATEGORY_SELECTORS),
            "main_image_count": len(_select_all(soup, MAIN_IMAGE_SELECTORS)),
            "detail_image_count": len(_select_all(soup, DETAIL_IMAGE_SELECTORS)),
            "product_dom_found": bool(_first_text(soup, PRODUCT_TITLE_SELECTORS)),
        })
    except Exception as e:
        record["error"] = repr(e)
    return record


def _first_text(soup, selectors: list[str]) -> str | None:
    for sel in selectors:
        el = soup.select_one(sel)
        if el and el.get_text(strip=True):
            return el.get_text(strip=True)
    return None


def _select_all(soup, selectors: list[str]) -> list:
    found = []
    for sel in selectors:
        found.extend(soup.select(sel))
    return found


def diagnose_playwright(url: str, screenshot_path: str) -> dict:
    from playwright.sync_api import sync_playwright

    record = {"method": "playwright_headful_persistent", "input_url": url}
    os.makedirs(PLAYWRIGHT_PROFILE_DIR, exist_ok=True)
    try:
        with sync_playwright() as p:
            context = p.chromium.launch_persistent_context(
                user_data_dir=PLAYWRIGHT_PROFILE_DIR,
                headless=False,
                viewport={"width": 1440, "height": 1000},
                args=["--start-maximized"],
                channel="chrome",
            )
            page = context.new_page()
            response = page.goto(url, wait_until="domcontentloaded", timeout=NAV_TIMEOUT_MS)
            time.sleep(SETTLE_SECONDS)
            title = page.title()
            content = page.content()
            status = response.status if response else None
            page.screenshot(path=screenshot_path, full_page=True)

            product_name = _pw_text(page, PRODUCT_TITLE_SELECTORS)
            record.update({
                "final_url": page.url,
                "http_status": status,
                "title": title,
                "blocked_reason": _looks_blocked(title, content, status),
                "product_name": product_name,
                "seller_name": _pw_text(page, SELLER_SELECTORS),
                "price": _pw_text(page, PRICE_SELECTORS),
                "category": _pw_text(page, CATEGORY_SELECTORS),
                "main_image_count": _pw_count(page, MAIN_IMAGE_SELECTORS),
                "detail_image_count": _pw_count(page, DETAIL_IMAGE_SELECTORS),
                "product_dom_found": bool(product_name),
                "screenshot": screenshot_path,
            })
            context.close()
    except Exception as e:
        record["error"] = repr(e)
    return record


def _pw_text(page, selectors: list[str]) -> str | None:
    for sel in selectors:
        try:
            loc = page.locator(sel).first
            if loc.count() > 0:
                text = loc.inner_text(timeout=2000).strip()
                if text:
                    return text
        except Exception:
            continue
    return None


def _pw_count(page, selectors: list[str]) -> int:
    total = 0
    for sel in selectors:
        try:
            total += page.locator(sel).count()
        except Exception:
            continue
    return total


def diagnose_selenium(url: str, screenshot_path: str) -> dict:
    from selenium import webdriver
    from selenium.webdriver.chrome.options import Options

    record = {"method": "selenium_headful_persistent", "input_url": url}
    os.makedirs(SELENIUM_PROFILE_DIR, exist_ok=True)
    options = Options()
    options.add_argument(f"--user-data-dir={SELENIUM_PROFILE_DIR}")
    options.add_argument("--start-maximized")
    options.add_experimental_option("excludeSwitches", ["enable-automation"])
    options.add_experimental_option("useAutomationExtension", False)
    driver = None
    try:
        driver = webdriver.Chrome(options=options)
        driver.get(url)
        deadline = time.time() + NAV_TIMEOUT_MS / 1000
        while time.time() < deadline:
            if driver.execute_script("return document.readyState") == "complete":
                break
            time.sleep(0.3)
        time.sleep(SETTLE_SECONDS)

        title = driver.title
        content = driver.page_source
        driver.save_screenshot(screenshot_path)

        product_name = _se_text(driver, PRODUCT_TITLE_SELECTORS)
        record.update({
            "final_url": driver.current_url,
            "title": title,
            "blocked_reason": _looks_blocked(title, content, None),
            "product_name": product_name,
            "seller_name": _se_text(driver, SELLER_SELECTORS),
            "price": _se_text(driver, PRICE_SELECTORS),
            "category": _se_text(driver, CATEGORY_SELECTORS),
            "main_image_count": _se_count(driver, MAIN_IMAGE_SELECTORS),
            "detail_image_count": _se_count(driver, DETAIL_IMAGE_SELECTORS),
            "product_dom_found": bool(product_name),
            "screenshot": screenshot_path,
        })
    except Exception as e:
        record["error"] = repr(e)
    finally:
        if driver is not None:
            driver.quit()
    return record


def _se_text(driver, selectors: list[str]) -> str | None:
    for sel in selectors:
        try:
            els = driver.find_elements("css selector", sel)
            for el in els:
                text = el.text.strip()
                if text:
                    return text
        except Exception:
            continue
    return None


def _se_count(driver, selectors: list[str]) -> int:
    total = 0
    for sel in selectors:
        try:
            total += len(driver.find_elements("css selector", sel))
        except Exception:
            continue
    return total


def print_record(record: dict) -> None:
    print(f"\n--- {record['method']} :: {record['input_url']} ---")
    if "error" in record:
        print(f"error            : {record['error']}")
        return
    print(f"final_url        : {record.get('final_url')}")
    print(f"http_status      : {record.get('http_status')}")
    print(f"title            : {record.get('title')}")
    print(f"blocked_reason   : {record.get('blocked_reason')}")
    print(f"product_dom_found: {record.get('product_dom_found')}")
    print(f"product_name     : {record.get('product_name')}")
    print(f"seller_name      : {record.get('seller_name')}")
    print(f"price            : {record.get('price')}")
    print(f"category         : {record.get('category')}")
    print(f"main_image_count : {record.get('main_image_count')}")
    print(f"detail_image_count: {record.get('detail_image_count')}")
    if record.get("screenshot"):
        print(f"screenshot       : {record.get('screenshot')}")


def main():
    urls = sys.argv[1:]
    if not urls:
        print("Usage: python diagnose_coupang.py <url1> [<url2> ...]")
        sys.exit(1)

    os.makedirs(LOG_DIR, exist_ok=True)
    all_records = []

    for i, url in enumerate(urls, start=1):
        rec = diagnose_requests(url)
        print_record(rec)
        all_records.append(rec)

        rec = diagnose_playwright(url, os.path.join(LOG_DIR, f"{i:02d}_playwright.png"))
        print_record(rec)
        all_records.append(rec)

        rec = diagnose_selenium(url, os.path.join(LOG_DIR, f"{i:02d}_selenium.png"))
        print_record(rec)
        all_records.append(rec)

    log_path = os.path.join(LOG_DIR, f"run_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json")
    with open(log_path, "w", encoding="utf-8") as f:
        json.dump(all_records, f, ensure_ascii=False, indent=2)
    print(f"\nFull structured log written to: {log_path}")


if __name__ == "__main__":
    main()
