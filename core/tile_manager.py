"""
Tile Manager for Slippy Map / Leaflet Tiles
Provides local disk caching, asynchronous background downloading, and
strict automatic suspension during active network performance benchmark tests.
"""

import os
import time
import queue
import threading
import urllib.request
from typing import Callable, Optional
from PySide6.QtCore import QObject, Signal
from PySide6.QtGui import QPixmap

from core.i18n import t


OSM_TILE_SERVERS = [
    "https://tile.openstreetmap.org/{z}/{x}/{y}.png",
    "https://a.tile.openstreetmap.org/{z}/{x}/{y}.png",
    "https://b.tile.openstreetmap.org/{z}/{x}/{y}.png",
    "https://c.tile.openstreetmap.org/{z}/{x}/{y}.png",
]

DEFAULT_USER_AGENT = "HelicopterSatComBench/2.0 (OpenStreetMap client; contact=airbus-perf@bench.local)"


class TileManager(QObject):
    """
    Manages loading and background downloading of Web Mercator map tiles.
    Strictly suspends downloads if a benchmark test is in progress.
    """
    tile_ready = Signal(str, int, int, int)  # style, z, x, y
    status_changed = Signal(str)            # status text for UI display

    def __init__(self, cache_dir: str = None, parent=None):
        super().__init__(parent)
        if cache_dir is None:
            from core.paths import get_writable_dir
            self.cache_dir = get_writable_dir("assets", "tile_cache")
        else:
            self.cache_dir = cache_dir
            os.makedirs(self.cache_dir, exist_ok=True)

        # In-memory LRU cache of QPixmap
        self._mem_cache: dict[str, QPixmap] = {}
        self._max_mem_tiles: int = 400

        # Dual download queues: Urgent (currently visible) vs Prefetch (lookahead buffer)
        self._urgent_queue = queue.Queue()
        self._urgent_queued_set = set()
        self._prefetch_queue = queue.Queue()
        self._prefetch_queued_set = set()
        self._lock = threading.Lock()

        # Performance test checker callback: returns True if a test is running
        self._perf_test_checker: Optional[Callable[[], bool]] = None
        self._is_paused_for_perf: bool = False

        # Worker thread
        self._stop_event = threading.Event()
        self._worker_thread = threading.Thread(target=self._download_worker, daemon=True)
        self._worker_thread.start()

    def set_perf_test_checker(self, checker: Callable[[], bool]):
        """Sets the callable returning True when iperf3 / benchmark suite is running."""
        self._perf_test_checker = checker

    def is_perf_test_active(self) -> bool:
        if self._perf_test_checker:
            try:
                return bool(self._perf_test_checker())
            except Exception:
                return False
        return False

    def is_tile_cached(self, style: str, z: int, x: int, y: int) -> bool:
        """Returns True if tile exists in memory or on local disk."""
        tile_key = f"{style}_{z}_{x}_{y}"
        if tile_key in self._mem_cache:
            return True
        disk_path = self._get_disk_path(style, z, x, y)
        return os.path.exists(disk_path) and os.path.getsize(disk_path) > 100

    def get_tile(self, style: str, z: int, x: int, y: int) -> Optional[QPixmap]:
        """
        Returns cached QPixmap if available in memory or on disk.
        If missing, queues for immediate urgent download (only if no perf test is running) and returns None.
        """
        tile_key = f"{style}_{z}_{x}_{y}"

        # 1. In-memory cache
        if tile_key in self._mem_cache:
            return self._mem_cache[tile_key]

        # 2. Disk cache
        disk_path = self._get_disk_path(style, z, x, y)
        if os.path.exists(disk_path) and os.path.getsize(disk_path) > 100:
            try:
                pixmap = QPixmap(disk_path)
                if not pixmap.isNull():
                    self._add_to_mem_cache(tile_key, pixmap)
                    return pixmap
            except Exception:
                pass

        # 3. If missing, queue for immediate urgent background download
        if self.is_perf_test_active():
            return None

        with self._lock:
            if tile_key not in self._urgent_queued_set:
                self._urgent_queued_set.add(tile_key)
                # Discard from prefetch set if it was waiting there
                self._prefetch_queued_set.discard(tile_key)
                self._urgent_queue.put((style, z, x, y))

        return None

    def prefetch_tiles(self, style: str, tiles_same_z: list[tuple[int, int, int]],
                       tiles_z_minus: list[tuple[int, int, int]],
                       tiles_z_plus: list[tuple[int, int, int]]):
        """
        Enqueues lookahead tiles for background prefetching:
        - 1 screen around at same zoom
        - same zone at zoom - 1
        - same zone at zoom + 1
        Drains previous obsolete prefetch queues when the view area changes.
        """
        if self.is_perf_test_active():
            return

        with self._lock:
            # Drain previous unfinished prefetch tasks to prioritize the new viewport
            while not self._prefetch_queue.empty():
                try:
                    old_item = self._prefetch_queue.get_nowait()
                    old_key = f"{old_item[0]}_{old_item[1]}_{old_item[2]}_{old_item[3]}"
                    self._prefetch_queued_set.discard(old_key)
                    self._prefetch_queue.task_done()
                except (queue.Empty, ValueError):
                    break

            # Order by priority:
            # 1. z - 1 (fast overview, few tiles)
            # 2. same z (surrounding 1-screen buffer)
            # 3. z + 1 (zoom in detail)
            ordered_tiles = list(tiles_z_minus) + list(tiles_same_z) + list(tiles_z_plus)

            for z, x, y in ordered_tiles:
                if self.is_tile_cached(style, z, x, y):
                    continue
                tile_key = f"{style}_{z}_{x}_{y}"
                if tile_key in self._urgent_queued_set or tile_key in self._prefetch_queued_set:
                    continue
                self._prefetch_queued_set.add(tile_key)
                self._prefetch_queue.put((style, z, x, y))

    def get_queue_stats(self) -> dict:
        return {
            "urgent": self._urgent_queue.qsize(),
            "prefetch": self._prefetch_queue.qsize(),
        }

    def _add_to_mem_cache(self, key: str, pixmap: QPixmap):
        if len(self._mem_cache) >= self._max_mem_tiles:
            # Remove oldest ~50 tiles
            remove_keys = list(self._mem_cache.keys())[:50]
            for rk in remove_keys:
                self._mem_cache.pop(rk, None)
        self._mem_cache[key] = pixmap

    def _get_disk_path(self, style: str, z: int, x: int, y: int) -> str:
        return os.path.join(self.cache_dir, style, str(z), str(x), f"{y}.png")

    def _download_worker(self):
        while not self._stop_event.is_set():
            # Check if performance test is running
            if self.is_perf_test_active():
                if not self._is_paused_for_perf:
                    self._is_paused_for_perf = True
                    self.status_changed.emit(t("map_tile_status_suspended"))
                time.sleep(0.5)
                continue
            else:
                if self._is_paused_for_perf:
                    self._is_paused_for_perf = False
                    self.status_changed.emit(t("map_tile_status_active"))

            # 1. Prioritize urgent queue (currently visible tiles)
            is_urgent = True
            try:
                item = self._urgent_queue.get_nowait()
            except queue.Empty:
                # 2. Fall back to prefetch queue (lookahead tiles)
                is_urgent = False
                try:
                    item = self._prefetch_queue.get(timeout=0.2)
                except queue.Empty:
                    continue

            style, z, x, y = item
            tile_key = f"{style}_{z}_{x}_{y}"

            try:
                # Double check before network call
                if self.is_perf_test_active():
                    with self._lock:
                        if is_urgent:
                            self._urgent_queue.put(item)
                        else:
                            self._prefetch_queue.put(item)
                    time.sleep(0.5)
                    continue

                server_idx = (x + y) % len(OSM_TILE_SERVERS)
                url = OSM_TILE_SERVERS[server_idx].format(z=z, x=x, y=y)

                req = urllib.request.Request(url, headers={"User-Agent": DEFAULT_USER_AGENT})
                with urllib.request.urlopen(req, timeout=3.5) as response:
                    data = response.read()

                if len(data) > 100:
                    disk_path = self._get_disk_path(style, z, x, y)
                    os.makedirs(os.path.dirname(disk_path), exist_ok=True)
                    with open(disk_path, "wb") as f:
                        f.write(data)

                    # Emit signal that tile is ready to trigger redraw
                    self.tile_ready.emit(style, z, x, y)

                # Rate limiting: 20ms for urgent tiles, 35ms for background prefetch
                time.sleep(0.02 if is_urgent else 0.035)

            except Exception:
                pass
            finally:
                with self._lock:
                    if is_urgent:
                        self._urgent_queued_set.discard(tile_key)
                    else:
                        self._prefetch_queued_set.discard(tile_key)
                if is_urgent:
                    self._urgent_queue.task_done()
                else:
                    self._prefetch_queue.task_done()

    def stop(self):
        self._stop_event.set()
