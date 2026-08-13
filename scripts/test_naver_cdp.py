"""Direct Chrome DevTools Protocol experiment for Naver Smartstore.

This script intentionally does not use Selenium, ChromeDriver, WebDriver,
Playwright, Puppeteer, pyppeteer, or stealth wrappers. It launches a normal
Chrome process with --remote-debugging-port, discovers the CDP WebSocket
endpoint through Chrome's local HTTP JSON API, and sends raw CDP JSON
messages over a regular WebSocket connection.

Usage:
    python scripts/test_naver_cdp.py
    python scripts/test_naver_cdp.py --product-url "https://smartstore.naver.com/<store>/products/<id>"
    python scripts/test_naver_cdp.py --manual-login

If --manual-login is used, Chrome is opened first and the script waits for
Enter so a user can log in manually in that same Chrome profile before CDP
navigation continues.
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import threading
import time
from datetime import datetime
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

import requests

try:
    import websocket
except ImportError:  # pragma: no cover - environment-dependent diagnostic path
    websocket = None


DEFAULT_PORT = 9222
DEFAULT_PROFILE_DIR = r"C:\temp\naver-cdp-profile"
DEFAULT_PRODUCT_URL = "https://smartstore.naver.com/japandragon/products/12310985938"
OUTPUT_DIR = Path(__file__).resolve().parent / "diagnostics" / "naver_cdp"
NAV_TIMEOUT_SECONDS = 35
SETTLE_SECONDS = 4

IMPORTANT_EVENT_METHODS = {
    "Network.requestWillBeSent",
    "Network.responseReceived",
    "Network.loadingFinished",
    "Network.loadingFailed",
    "Page.frameNavigated",
    "Page.loadEventFired",
    "Page.domContentEventFired",
}

INTERESTING_RESOURCE_TYPES = {"Document", "Fetch", "XHR"}
API_HINTS = (
    "api",
    "graphql",
    "product",
    "products",
    "channel",
    "smartstore",
    "detail",
    "npay",
    "search",
)


class CdpClient:
    def __init__(self, ws_url: str) -> None:
        if websocket is None:
            raise RuntimeError(
                "Missing dependency: websocket-client. Install it with "
                "`python -m pip install websocket-client` and rerun."
            )
        self.ws = websocket.create_connection(ws_url, timeout=10)
        self._next_id = 0
        self._pending: dict[int, dict[str, Any]] = {}
        self._events: list[dict[str, Any]] = []
        self._lock = threading.Lock()
        self._cv = threading.Condition(self._lock)
        self._closed = False
        self._reader = threading.Thread(target=self._read_loop, daemon=True)
        self._reader.start()

    def close(self) -> None:
        self._closed = True
        try:
            self.ws.close()
        except Exception:
            pass

    def call(self, method: str, params: dict[str, Any] | None = None, timeout: float = 10) -> dict[str, Any]:
        with self._cv:
            self._next_id += 1
            msg_id = self._next_id
            self._pending[msg_id] = {}
            payload = {"id": msg_id, "method": method}
            if params is not None:
                payload["params"] = params
            self.ws.send(json.dumps(payload, separators=(",", ":")))
            deadline = time.time() + timeout
            while not self._pending[msg_id]:
                remaining = deadline - time.time()
                if remaining <= 0:
                    self._pending.pop(msg_id, None)
                    raise TimeoutError(f"CDP call timed out: {method}")
                self._cv.wait(remaining)
            response = self._pending.pop(msg_id)
        if "error" in response:
            raise RuntimeError(f"CDP error for {method}: {response['error']}")
        return response.get("result", {})

    def events_since(self, start_index: int) -> list[dict[str, Any]]:
        with self._lock:
            return list(self._events[start_index:])

    def event_count(self) -> int:
        with self._lock:
            return len(self._events)

    def _read_loop(self) -> None:
        while not self._closed:
            try:
                raw = self.ws.recv()
            except Exception:
                break
            try:
                msg = json.loads(raw)
            except json.JSONDecodeError:
                continue
            with self._cv:
                if "id" in msg:
                    pending = self._pending.get(msg["id"])
                    if pending is not None:
                        pending.update(msg)
                        self._cv.notify_all()
                elif "method" in msg:
                    self._events.append(msg)
                    self._cv.notify_all()


def find_chrome() -> str:
    candidates = [
        os.environ.get("CHROME_PATH"),
        r"C:\Program Files\Google\Chrome\Application\chrome.exe",
        r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
        shutil.which("chrome"),
        shutil.which("chrome.exe"),
        shutil.which("google-chrome"),
    ]
    for candidate in candidates:
        if candidate and Path(candidate).exists():
            return candidate
    raise FileNotFoundError("Chrome executable was not found. Set CHROME_PATH to chrome.exe.")


def launch_chrome(chrome_path: str, port: int, profile_dir: str) -> subprocess.Popen:
    Path(profile_dir).mkdir(parents=True, exist_ok=True)
    args = [
        chrome_path,
        f"--remote-debugging-port={port}",
        f"--remote-allow-origins=http://127.0.0.1:{port}",
        f"--user-data-dir={profile_dir}",
        "--new-window",
        "about:blank",
    ]
    return subprocess.Popen(args)


def wait_for_json_endpoint(port: int, timeout: float = 15) -> dict[str, Any]:
    version_url = f"http://127.0.0.1:{port}/json/version"
    deadline = time.time() + timeout
    last_error: Exception | None = None
    while time.time() < deadline:
        try:
            response = requests.get(version_url, timeout=2)
            response.raise_for_status()
            return response.json()
        except Exception as exc:
            last_error = exc
            time.sleep(0.4)
    raise RuntimeError(f"Chrome CDP endpoint did not become ready: {last_error}")


def get_or_create_page_ws(port: int) -> str:
    tabs_url = f"http://127.0.0.1:{port}/json"
    tabs = requests.get(tabs_url, timeout=5).json()
    for tab in tabs:
        if tab.get("type") == "page" and tab.get("webSocketDebuggerUrl"):
            return tab["webSocketDebuggerUrl"]

    new_url = f"http://127.0.0.1:{port}/json/new?about:blank"
    response = requests.put(new_url, timeout=5)
    if response.status_code >= 400:
        response = requests.get(new_url, timeout=5)
    response.raise_for_status()
    return response.json()["webSocketDebuggerUrl"]


def evaluate(client: CdpClient, expression: str, *, timeout: float = 10) -> Any:
    result = client.call(
        "Runtime.evaluate",
        {
            "expression": expression,
            "awaitPromise": True,
            "returnByValue": True,
            "timeout": int(timeout * 1000),
        },
        timeout=timeout + 2,
    )
    if "exceptionDetails" in result:
        return {"__exception__": result["exceptionDetails"]}
    remote = result.get("result", {})
    if "value" in remote:
        return remote["value"]
    if "unserializableValue" in remote:
        return remote["unserializableValue"]
    return None


def wait_for_page_settle(client: CdpClient, started_at_event: int) -> None:
    deadline = time.time() + NAV_TIMEOUT_SECONDS
    saw_load = False
    while time.time() < deadline:
        events = client.events_since(started_at_event)
        if any(event.get("method") == "Page.loadEventFired" for event in events):
            saw_load = True
        ready_state = evaluate(client, "document.readyState", timeout=2)
        if saw_load and ready_state in {"interactive", "complete"}:
            break
        if ready_state == "complete":
            break
        time.sleep(0.5)
    time.sleep(SETTLE_SECONDS)


def summarize_network(events: list[dict[str, Any]]) -> list[dict[str, Any]]:
    requests_by_id: dict[str, dict[str, Any]] = {}
    ordered_ids: list[str] = []
    for event in events:
        method = event.get("method")
        params = event.get("params", {})
        request_id = params.get("requestId")
        if not request_id:
            continue
        item = requests_by_id.setdefault(request_id, {"request_id": request_id})
        if request_id not in ordered_ids:
            ordered_ids.append(request_id)
        if method == "Network.requestWillBeSent":
            request = params.get("request", {})
            item.update(
                {
                    "url": request.get("url"),
                    "method": request.get("method"),
                    "resource_type": params.get("type"),
                    "document_url": params.get("documentURL"),
                }
            )
            if params.get("redirectResponse"):
                item["redirect_response"] = {
                    "url": params["redirectResponse"].get("url"),
                    "status": params["redirectResponse"].get("status"),
                }
        elif method == "Network.responseReceived":
            response = params.get("response", {})
            item.update(
                {
                    "resource_type": params.get("type") or item.get("resource_type"),
                    "status": response.get("status"),
                    "mime_type": response.get("mimeType"),
                    "response_url": response.get("url"),
                }
            )
        elif method == "Network.loadingFinished":
            item["encoded_data_length"] = params.get("encodedDataLength")
            item["loading_finished"] = True
        elif method == "Network.loadingFailed":
            item["loading_failed"] = params.get("errorText")

    return [requests_by_id[request_id] for request_id in ordered_ids]


def is_interesting_request(item: dict[str, Any]) -> bool:
    url = (item.get("url") or item.get("response_url") or "").lower()
    resource_type = item.get("resource_type")
    mime_type = (item.get("mime_type") or "").lower()
    if resource_type in INTERESTING_RESOURCE_TYPES:
        return True
    if "json" in mime_type:
        return True
    return any(hint in url for hint in API_HINTS)


def collect_response_bodies(client: CdpClient, network_items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    bodies: list[dict[str, Any]] = []
    for item in network_items:
        if len(bodies) >= 20:
            break
        if not item.get("loading_finished") or not is_interesting_request(item):
            continue
        try:
            body_result = client.call(
                "Network.getResponseBody",
                {"requestId": item["request_id"]},
                timeout=4,
            )
        except Exception as exc:
            item["body_error"] = str(exc)
            continue
        body = body_result.get("body", "")
        sample = body[:2000]
        bodies.append(
            {
                "request_id": item["request_id"],
                "url": item.get("response_url") or item.get("url"),
                "status": item.get("status"),
                "resource_type": item.get("resource_type"),
                "mime_type": item.get("mime_type"),
                "base64_encoded": body_result.get("base64Encoded", False),
                "body_length": len(body),
                "body_sample": sample,
            }
        )
    return bodies


def classify_page(final_url: str, title: str, html_sample: str, network_items: list[dict[str, Any]]) -> str:
    host = (urlparse(final_url).hostname or "").lower()
    haystack = " ".join([final_url, title, html_sample]).lower()
    statuses = {item.get("status") for item in network_items}
    if host == "nid.naver.com" or "nid.naver.com" in final_url:
        return "접근 차단/로그인 리다이렉트"
    if 418 in statuses:
        return "접근 차단/HTTP 418"
    if any(token in haystack for token in ["captcha", "ncaptcha", "보안 확인", "비정상", "접근이 제한"]):
        return "사람 확인/CAPTCHA"
    if "smartstore.naver.com" in host or host.endswith("naver.com"):
        return "정상"
    return "기타"


def extract_preloaded_state(client: CdpClient) -> dict[str, Any]:
    expression = r"""
(() => {
  const state = window.__PRELOADED_STATE__;
  if (!state || typeof state !== 'object') {
    return { found: false, reason: 'missing_window_preloaded_state' };
  }
  const channel = state.channel || {};
  const commonSetting = state.commonSetting || {};
  const product = state.simpleProductForDetailPage || {};
  const epInfo = product.epInfo || {};
  return {
    found: true,
    "channel.url": channel.url ?? null,
    "channel.brandUrl": channel.brandUrl ?? null,
    "channel.channelName": channel.channelName ?? null,
    "commonSetting.channelNo": commonSetting.channelNo ?? channel.id ?? product.channel?.channelNo ?? null,
    "simpleProductForDetailPage.id": product.id ?? null,
    "simpleProductForDetailPage.epInfo.syncNvMid": epInfo.syncNvMid ?? null,
    "serverLocationPath": state.serverLocationPath ?? null
  };
})()
"""
    value = evaluate(client, expression, timeout=5)
    return value if isinstance(value, dict) else {"found": False, "reason": "unexpected_eval_result", "value": value}


def navigate_and_record(client: CdpClient, label: str, url: str) -> dict[str, Any]:
    start_index = client.event_count()
    client.call("Page.navigate", {"url": url}, timeout=10)
    wait_for_page_settle(client, start_index)
    events = [
        event for event in client.events_since(start_index)
        if event.get("method") in IMPORTANT_EVENT_METHODS
    ]
    network_items = summarize_network(events)
    final_url = evaluate(client, "location.href", timeout=3)
    title = evaluate(client, "document.title", timeout=3)
    html_length = evaluate(client, "document.documentElement.outerHTML.length", timeout=3)
    html_sample = evaluate(client, "document.documentElement.outerHTML.slice(0, 5000)", timeout=3)
    navigator_webdriver = evaluate(client, "navigator.webdriver", timeout=3)
    user_agent = evaluate(client, "navigator.userAgent", timeout=3)
    preloaded_state = extract_preloaded_state(client)
    response_bodies = collect_response_bodies(client, network_items)
    classification = classify_page(str(final_url), str(title), str(html_sample), network_items)
    return {
        "label": label,
        "input_url": url,
        "final_url": final_url,
        "title": title,
        "html_length": html_length,
        "html_sample": html_sample,
        "navigator_webdriver": navigator_webdriver,
        "user_agent": user_agent,
        "classification": classification,
        "loaded": bool(final_url and title is not None and html_length),
        "network": network_items,
        "response_bodies": response_bodies,
        "preloaded_state": preloaded_state,
    }


def print_page_summary(record: dict[str, Any]) -> None:
    print(f"\n[{record['label']}]")
    print(f"input_url            : {record.get('input_url')}")
    print(f"final_url            : {record.get('final_url')}")
    print(f"title                : {record.get('title')}")
    print(f"html_length          : {record.get('html_length')}")
    print(f"navigator.webdriver  : {record.get('navigator_webdriver')}")
    print(f"user_agent           : {record.get('user_agent')}")
    print(f"classification       : {record.get('classification')}")
    interesting = [item for item in record.get("network", []) if is_interesting_request(item)]
    print(f"network_events       : {len(record.get('network', []))}")
    print(f"interesting_requests : {len(interesting)}")
    print(f"response_bodies      : {len(record.get('response_bodies', []))}")
    print(f"preloaded_state      : {record.get('preloaded_state')}")


def write_report(
    output_base: Path,
    chrome_path: str,
    profile_dir: str,
    port: int,
    version: dict[str, Any],
    records: list[dict[str, Any]],
    manual_login: bool,
) -> Path:
    report_path = output_base.with_suffix(".md")
    first_webdriver = next((record.get("navigator_webdriver") for record in records), None)
    smartstore_product = next((record for record in records if record["label"] == "Smartstore 상품"), None)
    product_preloaded = smartstore_product.get("preloaded_state") if smartstore_product else None
    api_items = []
    for record in records:
        for item in record.get("network", []):
            if is_interesting_request(item):
                api_items.append(
                    f"- `{record['label']}` {item.get('resource_type')} {item.get('status')} "
                    f"{item.get('response_url') or item.get('url')}"
                )
    if not api_items:
        api_items.append("- 발견된 주요 API 없음")

    lines = [
        "# Naver Smartstore Direct CDP Experiment",
        "",
        f"- generated_at: `{datetime.now().isoformat(timespec='seconds')}`",
        f"- chrome_path: `{chrome_path}`",
        f"- chrome_profile: `{profile_dir}`",
        f"- remote_debugging_port: `{port}`",
        f"- browser: `{version.get('Browser')}`",
        f"- protocol_version: `{version.get('Protocol-Version')}`",
        f"- cdp_websocket: `{version.get('webSocketDebuggerUrl', 'page target websocket used separately')}`",
        f"- manual_login_mode: `{manual_login}`",
        "",
        "## A. CDP 직접 접속 결과",
    ]
    for label in ["NAVER 메인", "Smartstore 메인", "Smartstore 상품"]:
        record = next((item for item in records if item["label"] == label), None)
        if not record:
            lines.append(f"- {label}: 실행 안 됨")
            continue
        lines.extend(
            [
                f"- {label}: `{record.get('classification')}`",
                f"  - final_url: `{record.get('final_url')}`",
                f"  - title: `{record.get('title')}`",
                f"  - html_length: `{record.get('html_length')}`",
            ]
        )
    lines.extend(
        [
            "",
            "## B. navigator.webdriver",
            "",
            f"`navigator.webdriver = {first_webdriver}`",
            "",
            "## C. Selenium 방식과 차이",
            "",
            "- Selenium/WebDriver: 기존 `backend/diagnose_smartstore_selenium.py`와 adapter 주석상 Smartstore 상품 접근 시 `nid.naver.com` 로그인 또는 보안 확인 리다이렉트를 기록하는 흐름입니다.",
            "- Direct CDP: 이번 스크립트의 실제 결과는 위 A 항목과 JSON 로그 기준입니다. WebDriver/ChromeDriver 계층 없이 일반 Chrome 원격 디버깅 포트에 붙기 때문에 `navigator.webdriver` 값이 핵심 비교 지표입니다.",
            "",
            "## D. 서버/VM 적용 가능성",
            "",
            "- 로컬 Windows Chrome: Chrome GUI 실행이 가능하면 적용 가능합니다.",
            "- VM Windows: 데스크톱 세션에서 Chrome GUI 실행이 가능하면 동일 방식 적용 가능합니다.",
            "- Linux VM: headful Chrome을 쓰려면 디스플레이 서버 또는 Xvfb가 필요합니다.",
            "- remote-debugging-port: 서버에서 포트 충돌과 방화벽만 관리하면 구조적으로 가능합니다. 외부에 노출하지 말고 localhost 바인딩 또는 터널 제한이 필요합니다.",
            "- 현재 서버 구조: 기존 Selenium/Playwright production 코드와 분리된 별도 진단 스크립트로 먼저 검증한 뒤 adapter에 반영 여부를 결정하는 편이 맞습니다.",
            "",
            "## 1. 생성/수정한 파일",
            "",
            "- `scripts/test_naver_cdp.py`",
            "",
            "## 2. Chrome 실행 방식",
            "",
            f"`{chrome_path} --remote-debugging-port={port} --remote-allow-origins=http://127.0.0.1:{port} --user-data-dir={profile_dir} --new-window about:blank`",
            "",
            "## 3. CDP 연결 방식",
            "",
            f"- `GET http://127.0.0.1:{port}/json/version`",
            f"- `GET http://127.0.0.1:{port}/json`",
            "- page target의 `webSocketDebuggerUrl`에 일반 WebSocket으로 직접 연결",
            "- 직접 전송한 주요 CDP method: `Page.enable`, `Network.enable`, `Runtime.enable`, `Page.navigate`, `Runtime.evaluate`, `Network.getResponseBody`",
            "",
            "## 4-7. 페이지별 결과",
        ]
    )
    for record in records:
        lines.extend(
            [
                "",
                f"### {record['label']}",
                "",
                f"- result: `{record.get('classification')}`",
                f"- final_url: `{record.get('final_url')}`",
                f"- title: `{record.get('title')}`",
                f"- html_length: `{record.get('html_length')}`",
                f"- navigator.webdriver: `{record.get('navigator_webdriver')}`",
                f"- user-agent: `{record.get('user_agent')}`",
            ]
        )
    lines.extend(
        [
            "",
            "## 8. Network에서 발견한 주요 API",
            "",
            *api_items[:80],
            "",
            "## 9. __PRELOADED_STATE__ 추출 성공 여부",
            "",
            "```json",
            json.dumps(product_preloaded, ensure_ascii=False, indent=2),
            "```",
            "",
            "## 10. Selenium 방식과 비교",
            "",
            "- Selenium/WebDriver 결과는 기존 진단 코드의 기록 방식과 실제 이전 실행 로그가 있을 때 같은 URL로 재실행해 정량 비교해야 합니다.",
            "- 이번 Direct CDP는 WebDriver 프로토콜을 거치지 않고 Chrome CDP WebSocket만 사용합니다.",
            "",
            "## 11. VM 서버 적용 가능성",
            "",
            "- Chrome GUI를 띄울 수 있는 Windows VM이면 가능성이 높습니다.",
            "- GUI 없는 Linux 서버면 Xvfb 또는 원격 데스크톱 기반 세션이 필요합니다.",
            "- 로그인 세션 재사용이 필요하면 `--user-data-dir` 경로를 고정하고, 사용자가 같은 Chrome 창에서 수동 로그인한 뒤 Python이 같은 CDP 세션을 이어받는 방식으로 검증해야 합니다.",
            "",
            "## 12. 다음 단계 추천",
            "",
            "- 같은 스크립트를 `--manual-login`으로 실행해 사용자가 직접 네이버 로그인한 세션에서 Smartstore 상품 접근이 가능한지 확인합니다.",
            "- 상품 접근이 정상이고 `__PRELOADED_STATE__`가 추출되면 production adapter 반영은 별도 작업으로 진행합니다.",
            "- CAPTCHA/보안 확인이 뜨면 우회하지 말고 해당 상태와 URL/HTML/network 로그를 보존합니다.",
        ]
    )
    report_path.write_text("\n".join(lines), encoding="utf-8")
    return report_path


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--product-url", default=DEFAULT_PRODUCT_URL)
    parser.add_argument("--port", type=int, default=DEFAULT_PORT)
    parser.add_argument("--profile-dir", default=DEFAULT_PROFILE_DIR)
    parser.add_argument("--manual-login", action="store_true")
    parser.add_argument("--keep-open", action="store_true", help="Leave Chrome open after the diagnostic run.")
    args = parser.parse_args()

    chrome_path = find_chrome()
    print(f"Chrome path: {chrome_path}")
    print(f"Profile dir: {args.profile_dir}")
    print(f"Remote debugging port: {args.port}")
    chrome_proc = launch_chrome(chrome_path, args.port, args.profile_dir)

    try:
        version = wait_for_json_endpoint(args.port)
        print(f"CDP version endpoint OK: {version.get('Browser')}")
        if args.manual_login:
            print("\nManual login mode: log in to Naver in the opened Chrome window, then press Enter here.")
            input()

        page_ws_url = get_or_create_page_ws(args.port)
        client = CdpClient(page_ws_url)
        try:
            client.call("Page.enable")
            client.call("Network.enable")
            client.call("Runtime.enable")

            targets = [
                ("NAVER 메인", "https://www.naver.com/"),
                ("Smartstore 메인", "https://smartstore.naver.com/"),
                ("Smartstore 상품", args.product_url),
            ]
            records = []
            for label, url in targets:
                record = navigate_and_record(client, label, url)
                print_page_summary(record)
                records.append(record)

            OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
            output_base = OUTPUT_DIR / f"run_{datetime.now().strftime('%Y%m%d_%H%M%S')}"
            json_path = output_base.with_suffix(".json")
            json_path.write_text(json.dumps(records, ensure_ascii=False, indent=2), encoding="utf-8")
            report_path = write_report(
                output_base,
                chrome_path,
                args.profile_dir,
                args.port,
                version,
                records,
                args.manual_login,
            )
            print(f"\nJSON log: {json_path}")
            print(f"Report: {report_path}")
        finally:
            client.close()
    finally:
        if args.keep_open:
            print("Leaving Chrome open because --keep-open was set.")
        else:
            chrome_proc.terminate()
            try:
                chrome_proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                chrome_proc.kill()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
