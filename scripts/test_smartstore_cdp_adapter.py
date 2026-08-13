from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from urllib.request import urlopen


REPO_ROOT = Path(__file__).resolve().parents[1]
BACKEND_DIR = REPO_ROOT / "backend"
PRODUCT_URL = "https://smartstore.naver.com/japandragon/products/12310985938"
PORT = 9222

sys.path.insert(0, str(BACKEND_DIR))

from adapters.smartstore import SmartstoreAdapter  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--url", default=PRODUCT_URL)
    parser.add_argument("--repeat", type=int, default=3)
    args = parser.parse_args()

    results = []
    for index in range(1, args.repeat + 1):
        tmp_dir = tempfile.mkdtemp(prefix=f"smartstore_cdp_e2e_{index}_")
        started = time.time()
        try:
            artifacts = SmartstoreAdapter().crawl_seller(
                args.url,
                artifact_dir=tmp_dir,
                seller_name="일본 정품 재팬드래곤",
                product_id="12310985938",
            )
            elapsed = round(time.time() - started, 2)
            state = artifacts.debug.get("smartstore_preloaded_state") or {}
            result = {
                "run": index,
                "elapsed_seconds": elapsed,
                "status_reason": artifacts.status_reason,
                "final_page_url": artifacts.final_page_url,
                "page_title": artifacts.page_title,
                "navigator_webdriver": artifacts.debug.get("navigator_webdriver"),
                "product_id": state.get("product_id"),
                "nv_mid": state.get("sync_nv_mid"),
                "store_slug": state.get("store_slug"),
                "store_name": state.get("channel_name"),
                "channel_no": state.get("channel_no"),
                "product_name": artifacts.product_name,
                "price": artifacts.price,
                "image_count": len(artifacts.images),
                "screenshot_exists": bool(artifacts.screenshot_path and Path(artifacts.screenshot_path).exists()),
                "cdp_endpoint_closed": not cdp_endpoint_open(),
            }
            validate_result(result)
            results.append(result)
            print(json.dumps(result, ensure_ascii=False, indent=2))
        finally:
            shutil.rmtree(tmp_dir, ignore_errors=True)
            wait_until_cdp_closed(timeout=5)

    print("\nAll repeated Smartstore CDP adapter runs passed.")
    return 0


def validate_result(result: dict) -> None:
    assert result["status_reason"] is None, result
    assert result["navigator_webdriver"] is False, result
    assert result["product_id"] == "12310985938", result
    assert result["nv_mid"] == "89855496655", result
    assert result["store_slug"] == "japandragon", result
    assert result["channel_no"] == 102683258, result
    assert result["product_name"], result
    assert result["image_count"] > 0, result


def cdp_endpoint_open() -> bool:
    try:
        with urlopen(f"http://127.0.0.1:{PORT}/json/version", timeout=1) as response:
            return response.status == 200
    except Exception:
        return False


def wait_until_cdp_closed(timeout: float) -> bool:
    deadline = time.time() + timeout
    while time.time() < deadline:
        if not cdp_endpoint_open():
            return True
        time.sleep(0.25)
    return not cdp_endpoint_open()


if __name__ == "__main__":
    raise SystemExit(main())
