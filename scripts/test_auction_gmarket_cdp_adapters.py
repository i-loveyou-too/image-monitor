from __future__ import annotations

import argparse
import json
import shutil
import sys
import tempfile
import time
from pathlib import Path
from urllib.request import urlopen


REPO_ROOT = Path(__file__).resolve().parents[1]
BACKEND_DIR = REPO_ROOT / "backend"
sys.path.insert(0, str(BACKEND_DIR))

from adapters.auction import AuctionAdapter  # noqa: E402
from adapters.gmarket import GmarketAdapter  # noqa: E402


AUCTION_URL = "https://itempage3.auction.co.kr/DetailView.aspx?itemno=B509999878"
GMARKET_URL = "https://item.gmarket.co.kr/Item?goodscode=4742636434"


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--auction-url", default=AUCTION_URL)
    parser.add_argument("--gmarket-url", default=GMARKET_URL)
    parser.add_argument("--repeat", type=int, default=3)
    args = parser.parse_args()

    for platform, adapter, url, port in [
        ("auction", AuctionAdapter(), args.auction_url, 9232),
        ("gmarket", GmarketAdapter(), args.gmarket_url, 9233),
    ]:
        print(f"\n========== {platform.upper()} ==========")
        for index in range(1, args.repeat + 1):
            result = run_once(platform, adapter, url, port, index)
            print(json.dumps(result, ensure_ascii=False, indent=2))
        print(f"{platform} repeated CDP adapter run finished.")
    return 0


def run_once(platform: str, adapter, url: str, port: int, index: int) -> dict:
    tmp_dir = tempfile.mkdtemp(prefix=f"{platform}_cdp_{index}_")
    started = time.time()
    try:
        artifacts = adapter.crawl(url, artifact_dir=tmp_dir)
        state = artifacts.debug or {}
        result = {
            "platform": platform,
            "run": index,
            "elapsed_seconds": round(time.time() - started, 2),
            "status_reason": artifacts.status_reason,
            "final_page_url": artifacts.final_page_url,
            "page_title": artifacts.page_title,
            "navigator_webdriver": state.get("navigator_webdriver"),
            "product_name": artifacts.product_name,
            "seller_name": artifacts.seller_name,
            "price": artifacts.price,
            "category": artifacts.category,
            "image_count": len(artifacts.images),
            "document_responses": state.get("document_responses"),
            "frame_urls": state.get("frame_urls"),
            "initial_state_found": state.get(f"{platform}_initial_state_found"),
            "screenshot_exists": bool(artifacts.screenshot_path and Path(artifacts.screenshot_path).exists()),
        }
        if artifacts.status_reason is None:
            assert result["navigator_webdriver"] is False, result
            assert result["product_name"], result
            assert result["image_count"] > 0, result
        return result
    finally:
        shutil.rmtree(tmp_dir, ignore_errors=True)
        result_closed = wait_until_cdp_closed(port)
        if not result_closed:
            print(f"WARNING: port {port} still responds after {platform} run {index}")


def wait_until_cdp_closed(port: int, timeout: float = 5) -> bool:
    deadline = time.time() + timeout
    while time.time() < deadline:
        if not cdp_endpoint_open(port):
            return True
        time.sleep(0.25)
    return not cdp_endpoint_open(port)


def cdp_endpoint_open(port: int) -> bool:
    try:
        with urlopen(f"http://127.0.0.1:{port}/json/version", timeout=1) as response:
            return response.status == 200
    except Exception:
        return False


if __name__ == "__main__":
    raise SystemExit(main())
