from __future__ import annotations

import base64
import json
import os
import shutil
import subprocess
import threading
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import requests

try:
    import websocket
except ImportError:  # pragma: no cover - dependency error is reported at runtime
    websocket = None


DEFAULT_CDP_PORT = int(os.environ.get("IMAGE_MONITOR_CDP_PORT", "9222"))
DEFAULT_PROFILE_DIR = os.environ.get("IMAGE_MONITOR_CDP_PROFILE_DIR", r"C:\temp\naver-cdp-profile")
NAV_TIMEOUT_SECONDS = 35
SETTLE_SECONDS = 3

NETWORK_EVENT_METHODS = {
    "Network.requestWillBeSent",
    "Network.responseReceived",
    "Network.loadingFinished",
    "Network.loadingFailed",
}


@dataclass
class CdpPageResult:
    final_url: str
    title: str
    html: str
    navigator_webdriver: Any
    user_agent: str
    network: list[dict[str, Any]]


class CdpError(RuntimeError):
    pass


class CdpConnectionError(CdpError):
    pass


class ChromeLaunchError(CdpError):
    pass


class CdpClient:
    def __init__(self, ws_url: str) -> None:
        if websocket is None:
            raise CdpConnectionError(
                "Missing dependency: websocket-client. Install backend requirements first."
            )
        try:
            self.ws = websocket.create_connection(ws_url, timeout=10)
        except Exception as exc:
            raise CdpConnectionError(str(exc)) from exc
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
            payload: dict[str, Any] = {"id": msg_id, "method": method}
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
            raise CdpError(f"{method}: {response['error']}")
        return response.get("result", {})

    def event_count(self) -> int:
        with self._lock:
            return len(self._events)

    def events_since(self, start_index: int) -> list[dict[str, Any]]:
        with self._lock:
            return list(self._events[start_index:])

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


class DirectCdpBrowser:
    def __init__(
        self,
        *,
        port: int = DEFAULT_CDP_PORT,
        profile_dir: str = DEFAULT_PROFILE_DIR,
        chrome_path: str | None = None,
        attach_only: bool = False,
        settle_seconds: int = SETTLE_SECONDS,
    ) -> None:
        self.port = port
        self.profile_dir = profile_dir
        self.chrome_path = chrome_path
        self.attach_only = attach_only
        self.settle_seconds = settle_seconds
        self.chrome_proc: subprocess.Popen | None = None
        self.client: CdpClient | None = None

    def __enter__(self) -> "DirectCdpBrowser":
        if not self.attach_only:
            self.chrome_path = self.chrome_path or find_chrome()
            self.chrome_proc = launch_chrome(self.chrome_path, self.port, self.profile_dir)
        try:
            wait_for_json_endpoint(self.port)
            ws_url = get_or_create_page_ws(self.port)
            self.client = CdpClient(ws_url)
            self.client.call("Page.enable")
            self.client.call("Runtime.enable")
            self.client.call("Network.enable")
            return self
        except Exception:
            self.close()
            raise

    def __exit__(self, exc_type, exc, tb) -> None:
        self.close()

    def close(self) -> None:
        if self.client is not None:
            self.client.close()
            self.client = None
        if self.chrome_proc is not None:
            self.chrome_proc.terminate()
            try:
                self.chrome_proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                self.chrome_proc.kill()
            self.chrome_proc = None

    def navigate(self, url: str) -> CdpPageResult:
        client = self._client()
        start_index = client.event_count()
        client.call("Page.navigate", {"url": url}, timeout=10)
        self._wait_for_page_settle(start_index)
        events = [
            event for event in client.events_since(start_index)
            if event.get("method") in NETWORK_EVENT_METHODS
        ]
        return CdpPageResult(
            final_url=str(self.evaluate("location.href", timeout=3) or ""),
            title=str(self.evaluate("document.title", timeout=3) or ""),
            html=str(self.evaluate("document.documentElement.outerHTML", timeout=8) or ""),
            navigator_webdriver=self.evaluate("navigator.webdriver", timeout=3),
            user_agent=str(self.evaluate("navigator.userAgent", timeout=3) or ""),
            network=summarize_network(events),
        )

    def evaluate(self, expression: str, *, timeout: float = 10) -> Any:
        result = self._client().call(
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

    def get_response_body(self, request_id: str, *, timeout: float = 4) -> dict[str, Any]:
        return self._client().call("Network.getResponseBody", {"requestId": request_id}, timeout=timeout)

    def save_screenshot(self, path: str) -> str | None:
        result = self._client().call("Page.captureScreenshot", {"format": "png", "captureBeyondViewport": True}, timeout=10)
        data = result.get("data")
        if not data:
            return None
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        Path(path).write_bytes(base64.b64decode(data))
        return path

    def _wait_for_page_settle(self, start_index: int) -> None:
        deadline = time.time() + NAV_TIMEOUT_SECONDS
        saw_load = False
        while time.time() < deadline:
            events = self._client().events_since(start_index)
            if any(event.get("method") == "Page.loadEventFired" for event in events):
                saw_load = True
            ready_state = self.evaluate("document.readyState", timeout=2)
            if ready_state == "complete" or (saw_load and ready_state in {"interactive", "complete"}):
                break
            time.sleep(0.4)
        time.sleep(self.settle_seconds)

    def _client(self) -> CdpClient:
        if self.client is None:
            raise CdpConnectionError("CDP client is not connected")
        return self.client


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
    raise ChromeLaunchError("Chrome executable was not found. Set CHROME_PATH to chrome.exe.")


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
    try:
        return subprocess.Popen(args)
    except Exception as exc:
        raise ChromeLaunchError(str(exc)) from exc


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
    raise CdpConnectionError(f"Chrome CDP endpoint did not become ready: {last_error}")


def get_or_create_page_ws(port: int) -> str:
    tabs = requests.get(f"http://127.0.0.1:{port}/json", timeout=5).json()
    for tab in tabs:
        if tab.get("type") == "page" and tab.get("webSocketDebuggerUrl"):
            return tab["webSocketDebuggerUrl"]
    new_url = f"http://127.0.0.1:{port}/json/new?about:blank"
    response = requests.put(new_url, timeout=5)
    if response.status_code >= 400:
        response = requests.get(new_url, timeout=5)
    response.raise_for_status()
    return response.json()["webSocketDebuggerUrl"]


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
