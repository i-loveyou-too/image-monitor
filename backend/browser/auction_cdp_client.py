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
except ImportError:
    websocket = None


AUCTION_CDP_PORT = int(os.environ.get("IMAGE_MONITOR_AUCTION_CDP_PORT", "9232"))
AUCTION_PROFILE_DIR = os.environ.get("IMAGE_MONITOR_AUCTION_CDP_PROFILE_DIR", r"C:\temp\auction-cdp-profile")
AUCTION_TIMEOUT_SECONDS = 35


@dataclass
class AuctionCdpPage:
    final_url: str
    title: str
    html: str
    navigator_webdriver: Any
    user_agent: str
    network: list[dict[str, Any]]
    frames: dict[str, Any]


class AuctionCdpError(RuntimeError):
    pass


class AuctionCdpClient:
    def __init__(self, ws_url: str) -> None:
        if websocket is None:
            raise AuctionCdpError("websocket-client is required for Auction CDP")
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
            payload: dict[str, Any] = {"id": msg_id, "method": method}
            if params is not None:
                payload["params"] = params
            self.ws.send(json.dumps(payload, separators=(",", ":")))
            deadline = time.time() + timeout
            while not self._pending[msg_id]:
                remaining = deadline - time.time()
                if remaining <= 0:
                    self._pending.pop(msg_id, None)
                    raise TimeoutError(f"Auction CDP call timed out: {method}")
                self._cv.wait(remaining)
            response = self._pending.pop(msg_id)
        if "error" in response:
            raise AuctionCdpError(f"{method}: {response['error']}")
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


class AuctionDirectCdpBrowser:
    def __init__(self, *, port: int = AUCTION_CDP_PORT, profile_dir: str = AUCTION_PROFILE_DIR) -> None:
        self.port = port
        self.profile_dir = profile_dir
        self.chrome_proc: subprocess.Popen | None = None
        self.client: AuctionCdpClient | None = None

    def __enter__(self) -> "AuctionDirectCdpBrowser":
        chrome_path = _find_chrome()
        self.chrome_proc = _launch_chrome(chrome_path, self.port, self.profile_dir)
        try:
            _wait_json(self.port)
            self.client = AuctionCdpClient(_page_ws(self.port))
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

    def navigate(self, url: str, *, settle_seconds: float = 3) -> AuctionCdpPage:
        client = self._client()
        start = client.event_count()
        client.call("Page.navigate", {"url": url}, timeout=10)
        self._wait_ready(start, settle_seconds)
        events = [e for e in client.events_since(start) if str(e.get("method", "")).startswith("Network.")]
        frames = client.call("Page.getFrameTree", timeout=5)
        return AuctionCdpPage(
            final_url=str(self.evaluate("location.href", timeout=3) or ""),
            title=str(self.evaluate("document.title", timeout=3) or ""),
            html=str(self.evaluate("document.documentElement.outerHTML", timeout=8) or ""),
            navigator_webdriver=self.evaluate("navigator.webdriver", timeout=3),
            user_agent=str(self.evaluate("navigator.userAgent", timeout=3) or ""),
            network=summarize_auction_network(events),
            frames=frames,
        )

    def evaluate(self, expression: str, *, timeout: float = 10) -> Any:
        result = self._client().call(
            "Runtime.evaluate",
            {"expression": expression, "awaitPromise": True, "returnByValue": True, "timeout": int(timeout * 1000)},
            timeout=timeout + 2,
        )
        if "exceptionDetails" in result:
            return None
        remote = result.get("result", {})
        return remote.get("value", remote.get("unserializableValue"))

    def response_body(self, request_id: str) -> dict[str, Any]:
        return self._client().call("Network.getResponseBody", {"requestId": request_id}, timeout=4)

    def screenshot(self, path: str) -> str | None:
        result = self._client().call("Page.captureScreenshot", {"format": "png", "captureBeyondViewport": True}, timeout=10)
        data = result.get("data")
        if not data:
            return None
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        Path(path).write_bytes(base64.b64decode(data))
        return path

    def _wait_ready(self, start: int, settle_seconds: float) -> None:
        deadline = time.time() + AUCTION_TIMEOUT_SECONDS
        while time.time() < deadline:
            ready = self.evaluate("document.readyState", timeout=2)
            if ready == "complete":
                break
            time.sleep(0.4)
        time.sleep(settle_seconds)

    def _client(self) -> AuctionCdpClient:
        if self.client is None:
            raise AuctionCdpError("Auction CDP is not connected")
        return self.client


def summarize_auction_network(events: list[dict[str, Any]]) -> list[dict[str, Any]]:
    by_id: dict[str, dict[str, Any]] = {}
    order: list[str] = []
    for event in events:
        method = event.get("method")
        params = event.get("params", {})
        request_id = params.get("requestId")
        if not request_id:
            continue
        item = by_id.setdefault(request_id, {"request_id": request_id})
        if request_id not in order:
            order.append(request_id)
        if method == "Network.requestWillBeSent":
            request = params.get("request", {})
            item.update({"url": request.get("url"), "method": request.get("method"), "resource_type": params.get("type")})
        elif method == "Network.responseReceived":
            response = params.get("response", {})
            item.update({"response_url": response.get("url"), "status": response.get("status"), "mime_type": response.get("mimeType"), "resource_type": params.get("type") or item.get("resource_type")})
        elif method == "Network.loadingFinished":
            item["loading_finished"] = True
        elif method == "Network.loadingFailed":
            item["loading_failed"] = params.get("errorText")
    return [by_id[i] for i in order]


def _find_chrome() -> str:
    for candidate in [
        os.environ.get("CHROME_PATH"),
        r"C:\Program Files\Google\Chrome\Application\chrome.exe",
        r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
        shutil.which("chrome"),
        shutil.which("chrome.exe"),
    ]:
        if candidate and Path(candidate).exists():
            return candidate
    raise AuctionCdpError("Chrome executable was not found")


def _launch_chrome(chrome_path: str, port: int, profile_dir: str) -> subprocess.Popen:
    Path(profile_dir).mkdir(parents=True, exist_ok=True)
    return subprocess.Popen([
        chrome_path,
        f"--remote-debugging-port={port}",
        f"--remote-allow-origins=http://127.0.0.1:{port}",
        f"--user-data-dir={profile_dir}",
        "--new-window",
        "about:blank",
    ])


def _wait_json(port: int) -> None:
    deadline = time.time() + 15
    last_error: Exception | None = None
    while time.time() < deadline:
        try:
            requests.get(f"http://127.0.0.1:{port}/json/version", timeout=2).raise_for_status()
            return
        except Exception as exc:
            last_error = exc
            time.sleep(0.4)
    raise AuctionCdpError(f"Auction CDP endpoint did not open: {last_error}")


def _page_ws(port: int) -> str:
    tabs = requests.get(f"http://127.0.0.1:{port}/json", timeout=5).json()
    for tab in tabs:
        if tab.get("type") == "page" and tab.get("webSocketDebuggerUrl"):
            return tab["webSocketDebuggerUrl"]
    response = requests.put(f"http://127.0.0.1:{port}/json/new?about:blank", timeout=5)
    if response.status_code >= 400:
        response = requests.get(f"http://127.0.0.1:{port}/json/new?about:blank", timeout=5)
    response.raise_for_status()
    return response.json()["webSocketDebuggerUrl"]
