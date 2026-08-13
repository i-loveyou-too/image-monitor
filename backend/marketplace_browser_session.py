"""Serialized persistent Chrome session for Gmarket and Auction."""

import atexit
import os
import queue
import threading

from playwright.sync_api import sync_playwright


PROFILE_DIR = os.environ.get(
    "IMAGE_MONITOR_MARKETPLACE_PROFILE_DIR",
    "/Users/kyunglim/chrome-image-monitor",
)
PROFILE_DIRECTORY = os.environ.get(
    "IMAGE_MONITOR_MARKETPLACE_PROFILE_DIRECTORY",
    "Profile 1",
)
VIEWPORT = {"width": 1440, "height": 1000}
_SHUTDOWN = object()


def attach_document_response_trace(page) -> list[dict[str, object]]:
    """Record only top-level document responses, including redirects and 429s."""
    responses: list[dict[str, object]] = []

    def record(response) -> None:
        try:
            if response.request.resource_type != "document":
                return
            if response.frame != page.main_frame:
                return
            responses.append({"url": response.url, "status": response.status})
        except Exception:
            return

    page.on("response", record)
    setattr(page, "_image_monitor_document_responses", responses)
    return responses


def document_responses(page) -> list[dict[str, object]]:
    return list(getattr(page, "_image_monitor_document_responses", []))


def final_document_status(page) -> int | None:
    responses = document_responses(page)
    if not responses:
        return None
    status = responses[-1].get("status")
    return int(status) if isinstance(status, int) else None


class MarketplaceBrowserSessionManager:
    """One Chrome context and one worker thread shared by both marketplaces."""

    _instance: "MarketplaceBrowserSessionManager | None" = None
    _instance_lock = threading.Lock()

    def __init__(self) -> None:
        self._task_lock = threading.Lock()
        self._state_lock = threading.Lock()
        self._worker_thread: threading.Thread | None = None
        self._call_queue: queue.Queue = queue.Queue()
        self._startup_error: BaseException | None = None
        self._shutdown_registered = False

    @classmethod
    def instance(cls) -> "MarketplaceBrowserSessionManager":
        with cls._instance_lock:
            if cls._instance is None:
                cls._instance = cls()
            return cls._instance

    def _ensure_worker(self) -> None:
        with self._state_lock:
            if self._worker_thread is not None and self._worker_thread.is_alive():
                return
            self._startup_error = None
            ready = threading.Event()
            self._worker_thread = threading.Thread(
                target=self._worker_loop,
                args=(ready,),
                daemon=True,
                name="marketplace-playwright-persistent",
            )
            self._worker_thread.start()
            if not ready.wait(timeout=60):
                raise RuntimeError("Marketplace Chrome session did not start within 60 seconds")
            if self._startup_error is not None:
                raise RuntimeError(
                    f"Marketplace Chrome session failed to start: {self._startup_error}"
                ) from self._startup_error
            if not self._shutdown_registered:
                atexit.register(self.shutdown)
                self._shutdown_registered = True

    def _worker_loop(self, ready: threading.Event) -> None:
        playwright = None
        context = None
        try:
            os.makedirs(PROFILE_DIR, exist_ok=True)
            playwright = sync_playwright().start()
            context = playwright.chromium.launch_persistent_context(
                user_data_dir=PROFILE_DIR,
                channel="chrome",
                headless=False,
                viewport=VIEWPORT,
                args=["--start-maximized", f"--profile-directory={PROFILE_DIRECTORY}"],
            )
        except BaseException as exc:
            self._startup_error = exc
            ready.set()
            if playwright is not None:
                try:
                    playwright.stop()
                except Exception:
                    pass
            return

        ready.set()
        try:
            while True:
                item = self._call_queue.get()
                if item is _SHUTDOWN:
                    break
                func, result_box, done = item
                page = None
                try:
                    page = context.new_page()
                    attach_document_response_trace(page)
                    result_box["value"] = func(page)
                except BaseException as exc:
                    result_box["error"] = exc
                finally:
                    if page is not None:
                        try:
                            page.close()
                        except Exception:
                            pass
                    done.set()
        finally:
            try:
                context.close()
            except Exception:
                pass
            try:
                playwright.stop()
            except Exception:
                pass

    def run_task(self, func):
        with self._task_lock:
            self._ensure_worker()
            result_box: dict = {}
            done = threading.Event()
            self._call_queue.put((func, result_box, done))
            if not done.wait(timeout=90):
                raise RuntimeError("Marketplace browser task exceeded 90 seconds")
            if "error" in result_box:
                raise result_box["error"]
            return result_box.get("value")

    def shutdown(self) -> None:
        with self._task_lock:
            with self._state_lock:
                worker = self._worker_thread
                if worker is not None and worker.is_alive():
                    self._call_queue.put(_SHUTDOWN)
                    worker.join(timeout=15)
                self._worker_thread = None
                self._call_queue = queue.Queue()
