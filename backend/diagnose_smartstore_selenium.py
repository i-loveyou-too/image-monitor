"""Selenium-only diagnostic for smartstore.naver.com navigation behavior.

This does NOT decide "login required" a priori. It records exactly what
happens (redirect chain, HTTP status, DOM state) for several URL forms, in
a fresh Selenium session and after closing/reopening Chrome on the same
persistent profile, so the actual cause (URL form vs. automation
fingerprint vs. per-product restriction) can be read off the log instead
of assumed.

No Playwright. No proxy, captcha bypass, or login automation. No human
clicks. Headful real Chrome window, dedicated persistent profile, default
User-Agent, no incognito.

Usage:
    python diagnose_smartstore_selenium.py "<exact_product_url>"

<exact_product_url> should be a URL the user has already confirmed opens
without a login wall in their own normal Chrome.
"""

import argparse
import json
import os
import re
import sys
import time
from datetime import datetime, timezone
from urllib.parse import urlparse

from selenium import webdriver
from selenium.webdriver.chrome.options import Options

PROFILE_DIR = r"C:\image-monitor\chrome-profile-smartstore-selenium"
NAV_TIMEOUT_SECONDS = 25
SETTLE_SECONDS = 3  # let client-side JS redirects (nid.naver.com bounce) finish

PRODUCT_DOM_SELECTORS = [
    "h3.top_product_info_title",
    "[class*=top_product_info]",
    "[class*=se-main-container]",
    "[class*=_3VVzO]",  # smartstore product title wrapper (class hash rotates)
]

LOG_DIR = os.path.join(os.path.dirname(__file__), "diagnostics", "smartstore_selenium")


def build_driver() -> webdriver.Chrome:
    os.makedirs(PROFILE_DIR, exist_ok=True)
    options = Options()
    options.add_argument(f"--user-data-dir={PROFILE_DIR}")
    options.add_argument("--start-maximized")
    options.add_experimental_option("excludeSwitches", ["enable-automation"])
    options.add_experimental_option("useAutomationExtension", False)
    # Not a stealth/fingerprint plugin, just requests CDP performance events
    # (needed to read the HTTP redirect chain / status code below).
    options.set_capability("goog:loggingPrefs", {"performance": "ALL"})
    return webdriver.Chrome(options=options)


def _drain_performance_log(driver) -> list[dict]:
    try:
        return driver.get_log("performance")
    except Exception:
        return []


def _extract_redirect_chain(perf_logs: list[dict]) -> list[dict]:
    """Reconstruct the top-level document navigation's redirect chain and
    per-hop HTTP status from Chrome DevTools Protocol Network events."""
    hops_by_request_id: dict[str, list[dict]] = {}
    first_request_id = None
    for entry in perf_logs:
        try:
            message = json.loads(entry["message"])["message"]
        except (KeyError, ValueError, TypeError):
            continue
        method = message.get("method")
        params = message.get("params", {})
        if method == "Network.requestWillBeSent":
            if params.get("type") != "Document":
                continue
            request_id = params.get("requestId")
            request = params.get("request", {})
            redirect_response = params.get("redirectResponse")
            hops = hops_by_request_id.setdefault(request_id, [])
            first_request_id = first_request_id or request_id
            if redirect_response and hops:
                hops[-1]["status"] = redirect_response.get("status")
            hops.append({"url": request.get("url"), "status": None})
        elif method == "Network.responseReceived":
            if params.get("type") != "Document":
                continue
            request_id = params.get("requestId")
            hops = hops_by_request_id.get(request_id)
            if hops:
                hops[-1]["status"] = params.get("response", {}).get("status")
    if first_request_id is None:
        return []
    return hops_by_request_id.get(first_request_id, [])


def _product_dom_present(driver) -> bool:
    for selector in PRODUCT_DOM_SELECTORS:
        try:
            if driver.find_elements("css selector", selector):
                return True
        except Exception:
            continue
    return False


def _meta(driver, script: str):
    try:
        return driver.execute_script(script)
    except Exception:
        return None


def navigate_and_record(driver, url: str, label: str, screenshot_tag: str) -> dict:
    _drain_performance_log(driver)  # clear anything left over from a previous step
    record = {"label": label, "input_url": url, "started_at": datetime.now(timezone.utc).isoformat()}
    try:
        driver.get(url)
    except Exception as e:
        record["error"] = repr(e)
        return record

    deadline = time.time() + NAV_TIMEOUT_SECONDS
    while time.time() < deadline:
        if driver.execute_script("return document.readyState") == "complete":
            break
        time.sleep(0.3)
    time.sleep(SETTLE_SECONDS)

    perf_logs = _drain_performance_log(driver)
    redirect_chain = _extract_redirect_chain(perf_logs)
    final_url = driver.current_url
    host = (urlparse(final_url).hostname or "").lower()

    record.update({
        "final_url": final_url,
        "title": driver.title,
        "redirect_chain": redirect_chain,
        "http_status_final": redirect_chain[-1]["status"] if redirect_chain else None,
        "went_to_nid_login": host == "nid.naver.com",
        "canonical_url": _meta(driver, "var e=document.querySelector('link[rel=canonical]'); return e ? e.getAttribute('href') : null;"),
        "og_url": _meta(driver, "var e=document.querySelector('meta[property=\"og:url\"]'); return e ? e.getAttribute('content') : null;"),
        "product_dom_found": _product_dom_present(driver),
    })

    try:
        os.makedirs(LOG_DIR, exist_ok=True)
        shot_path = os.path.join(LOG_DIR, f"{screenshot_tag}.png")
        driver.save_screenshot(shot_path)
        record["screenshot"] = shot_path
    except Exception:
        pass

    return record


def derive_url_variants(input_url: str) -> dict:
    variants = {"as_given": input_url}
    parsed = urlparse(input_url)
    segments = [s for s in parsed.path.split("/") if s]
    product_id = None
    if segments and segments[-1].isdigit() and (len(segments) < 2 or segments[-2].lower() == "products"):
        product_id = segments[-1]
    if product_id:
        variants["main_products_form"] = f"https://smartstore.naver.com/main/products/{product_id}"
    return variants, product_id


def discover_store_name(record: dict) -> str | None:
    for field in ("canonical_url", "og_url", "final_url"):
        value = record.get(field)
        if not value:
            continue
        m = re.search(r"smartstore\.naver\.com/([^/]+)/products/\d+", value)
        if m and m.group(1) != "main":
            return m.group(1)
    return None


def print_record(record: dict) -> None:
    print(f"\n--- {record['label']} ---")
    print(f"input_url        : {record.get('input_url')}")
    if "error" in record:
        print(f"error            : {record['error']}")
        return
    print(f"final_url        : {record.get('final_url')}")
    print(f"title            : {record.get('title')}")
    chain = record.get("redirect_chain") or []
    if chain:
        print("redirect_chain   :")
        for hop in chain:
            print(f"    {hop.get('status')}  {hop.get('url')}")
    else:
        print("redirect_chain   : (empty - no Document network events captured)")
    print(f"http_status_final: {record.get('http_status_final')}")
    print(f"went_to_nid_login: {record.get('went_to_nid_login')}")
    print(f"canonical_url    : {record.get('canonical_url')}")
    print(f"og_url           : {record.get('og_url')}")
    print(f"product_dom_found: {record.get('product_dom_found')}")
    print(f"screenshot       : {record.get('screenshot')}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("product_url", help="Exact product URL that opens fine in a normal Chrome window")
    args = parser.parse_args()

    os.makedirs(LOG_DIR, exist_ok=True)
    all_records = []

    variants, product_id = derive_url_variants(args.product_url)
    print(f"Derived URL variants from input: {variants}")

    driver = build_driver()
    try:
        # Step 2: compare URL forms one by one in this fresh session.
        step = 0
        for name, url in variants.items():
            step += 1
            rec = navigate_and_record(driver, url, f"variant:{name}", f"{step:02d}_variant_{name}")
            print_record(rec)
            all_records.append(rec)

        store_name = None
        for rec in all_records:
            store_name = discover_store_name(rec)
            if store_name:
                break

        if store_name and product_id:
            step += 1
            store_url = f"https://smartstore.naver.com/{store_name}/products/{product_id}"
            rec = navigate_and_record(driver, store_url, "variant:store_name_form", f"{step:02d}_variant_store_name_form")
            print_record(rec)
            all_records.append(rec)

            step += 1
            mobile_url = f"https://m.smartstore.naver.com/{store_name}/products/{product_id}"
            rec = navigate_and_record(driver, mobile_url, "variant:mobile_form", f"{step:02d}_variant_mobile_form")
            print_record(rec)
            all_records.append(rec)
        else:
            print("\n(store_name could not be discovered from canonical/og:url/final_url of prior steps; "
                  "skipping store_name_form and mobile_form variants.)")

        # Step 3: same window, naver.com -> shopping.naver.com -> product URL.
        best_product_url = variants.get("main_products_form", args.product_url)
        for rec in all_records:
            if rec.get("label") == "variant:store_name_form" and not rec.get("went_to_nid_login"):
                best_product_url = rec["input_url"]
                break

        step += 1
        rec = navigate_and_record(driver, "https://www.naver.com", "same_window:naver.com", f"{step:02d}_same_window_naver")
        print_record(rec)
        all_records.append(rec)

        step += 1
        rec = navigate_and_record(driver, "https://shopping.naver.com", "same_window:shopping.naver.com", f"{step:02d}_same_window_shopping")
        print_record(rec)
        all_records.append(rec)

        step += 1
        rec = navigate_and_record(driver, best_product_url, "same_window:product_after_naver_shopping", f"{step:02d}_same_window_product")
        print_record(rec)
        all_records.append(rec)
    finally:
        driver.quit()

    # Step 4: close Chrome entirely, relaunch on the SAME profile dir, revisit.
    print("\n(closed Chrome; relaunching on the same persistent profile...)")
    driver2 = build_driver()
    try:
        step += 1
        rec = navigate_and_record(driver2, best_product_url, "profile_relaunch:product", f"{step:02d}_profile_relaunch_product")
        print_record(rec)
        all_records.append(rec)
    finally:
        driver2.quit()

    log_path = os.path.join(LOG_DIR, f"run_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json")
    with open(log_path, "w", encoding="utf-8") as f:
        json.dump(all_records, f, ensure_ascii=False, indent=2)
    print(f"\nFull structured log written to: {log_path}")


if __name__ == "__main__":
    main()
