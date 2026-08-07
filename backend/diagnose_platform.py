"""Generic collectability diagnostic for a new platform: requests vs.
Playwright (headful, persistent) vs. Selenium (headful, persistent) against
one product URL, so the actual blocking mechanism (if any) can be read off
real, recorded behavior instead of assumed.

Unlike diagnose_coupang.py this doesn't assume a specific site's CSS class
names (unknown for a platform not yet integrated) - product signals are
read from OpenGraph/meta tags (og:title, og:image, product:price:amount,
twitter:*) plus a generic <img> scan, which most Korean shopping-mall
storefronts (Cafe24-based ones especially) populate regardless of theme.

No proxy, no captcha bypass, no login automation, no human clicks, no
custom User-Agent for the browser-driven methods.

Usage:
    python diagnose_platform.py <platform_slug> "<product_url>"

<platform_slug> is used only to namespace the persistent Chrome profile
dirs and the output/log folder (e.g. "ssg", "hnsmall", "croket").
"""

import json
import os
import re
import sys
import time
from datetime import datetime
from urllib.parse import urlparse

import requests
from bs4 import BeautifulSoup

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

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
    "존재하지 않는 상품",
    "판매중지",
    "cloudflare",
    "just a moment",
]


def _looks_blocked(title: str | None, content: str | None, status: int | None) -> str | None:
    haystack = f"{title or ''} {(content or '')[:5000]}".lower()
    for token in WAF_TOKENS:
        if token in haystack:
            return f"blocked_token:{token}"
    if status in (403, 429, 503):
        return f"http_status:{status}"
    return None


def _extract_meta_signals(soup: BeautifulSoup) -> dict:
    def meta(*names):
        for name in names:
            tag = soup.find("meta", attrs={"property": name}) or soup.find("meta", attrs={"name": name})
            if tag and tag.get("content"):
                return tag["content"].strip()
        return None

    title_tag = soup.find("title")
    all_imgs = [img.get("src") or img.get("data-src") for img in soup.find_all("img")]
    all_imgs = [src for src in all_imgs if src]

    return {
        "html_title": title_tag.text.strip() if title_tag else None,
        "og_title": meta("og:title"),
        "og_image": meta("og:image"),
        "og_description": meta("og:description"),
        "product_price_meta": meta("product:price:amount", "og:price:amount"),
        "canonical_url": (soup.find("link", rel="canonical") or {}).get("href")
        if soup.find("link", rel="canonical") else None,
        "img_tag_count": len(all_imgs),
        "product_dom_found": bool(meta("og:title") or meta("og:image")),
    }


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
        signals = _extract_meta_signals(soup)
        record.update({
            "final_url": resp.url,
            "http_status": resp.status_code,
            "redirect_chain": [{"status": r.status_code, "url": r.url} for r in resp.history] + [{"status": resp.status_code, "url": resp.url}],
            "blocked_reason": _looks_blocked(signals["html_title"], resp.text, resp.status_code),
            **signals,
        })
    except Exception as e:
        record["error"] = repr(e)
    return record


def diagnose_playwright(url: str, profile_dir: str, screenshot_path: str) -> dict:
    from playwright.sync_api import sync_playwright

    record = {"method": "playwright_headful_persistent", "input_url": url}
    os.makedirs(profile_dir, exist_ok=True)
    try:
        with sync_playwright() as p:
            context = p.chromium.launch_persistent_context(
                user_data_dir=profile_dir,
                headless=False,
                viewport={"width": 1440, "height": 1000},
                args=["--start-maximized"],
                channel="chrome",
            )
            page = context.new_page()
            response = page.goto(url, wait_until="domcontentloaded", timeout=NAV_TIMEOUT_MS)
            time.sleep(SETTLE_SECONDS)
            html = page.content()
            soup = BeautifulSoup(html, "html.parser")
            signals = _extract_meta_signals(soup)
            status = response.status if response else None
            os.makedirs(os.path.dirname(screenshot_path), exist_ok=True)
            page.screenshot(path=screenshot_path, full_page=True)
            record.update({
                "final_url": page.url,
                "http_status": status,
                "blocked_reason": _looks_blocked(signals["html_title"], html, status),
                "screenshot": screenshot_path,
                **signals,
            })
            context.close()
    except Exception as e:
        record["error"] = repr(e)
    return record


def diagnose_selenium(url: str, profile_dir: str, screenshot_path: str) -> dict:
    from selenium import webdriver
    from selenium.webdriver.chrome.options import Options

    record = {"method": "selenium_headful_persistent", "input_url": url}
    os.makedirs(profile_dir, exist_ok=True)
    options = Options()
    options.add_argument(f"--user-data-dir={profile_dir}")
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

        html = driver.page_source
        soup = BeautifulSoup(html, "html.parser")
        signals = _extract_meta_signals(soup)
        os.makedirs(os.path.dirname(screenshot_path), exist_ok=True)
        driver.save_screenshot(screenshot_path)
        record.update({
            "final_url": driver.current_url,
            "blocked_reason": _looks_blocked(signals["html_title"], html, None),
            "screenshot": screenshot_path,
            **signals,
        })
    except Exception as e:
        record["error"] = repr(e)
    finally:
        if driver is not None:
            driver.quit()
    return record


def print_record(record: dict) -> None:
    print(f"\n--- {record['method']} :: {record['input_url']} ---")
    if "error" in record:
        print(f"error            : {record['error']}")
        return
    print(f"final_url        : {record.get('final_url')}")
    print(f"http_status      : {record.get('http_status')}")
    print(f"html_title       : {record.get('html_title')}")
    print(f"blocked_reason   : {record.get('blocked_reason')}")
    print(f"product_dom_found: {record.get('product_dom_found')}")
    print(f"og_title         : {record.get('og_title')}")
    print(f"og_image         : {record.get('og_image')}")
    print(f"product_price_meta: {record.get('product_price_meta')}")
    print(f"img_tag_count    : {record.get('img_tag_count')}")
    if record.get("screenshot"):
        print(f"screenshot       : {record.get('screenshot')}")


def main():
    if len(sys.argv) != 3:
        print('Usage: python diagnose_platform.py <platform_slug> "<product_url>"')
        sys.exit(1)
    slug, url = sys.argv[1], sys.argv[2]

    log_dir = os.path.join(os.path.dirname(__file__), "diagnostics", slug)
    os.makedirs(log_dir, exist_ok=True)
    playwright_profile = rf"C:\image-monitor\chrome-profile-{slug}-playwright"
    selenium_profile = rf"C:\image-monitor\chrome-profile-{slug}-selenium"

    all_records = []

    rec = diagnose_requests(url)
    print_record(rec)
    all_records.append(rec)

    rec = diagnose_playwright(url, playwright_profile, os.path.join(log_dir, "playwright.png"))
    print_record(rec)
    all_records.append(rec)

    rec = diagnose_selenium(url, selenium_profile, os.path.join(log_dir, "selenium.png"))
    print_record(rec)
    all_records.append(rec)

    log_path = os.path.join(log_dir, f"run_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json")
    with open(log_path, "w", encoding="utf-8") as f:
        json.dump(all_records, f, ensure_ascii=False, indent=2)
    print(f"\nFull structured log written to: {log_path}")


if __name__ == "__main__":
    main()
