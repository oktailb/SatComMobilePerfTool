"""
Geographical Server Presets Registry for Helicopter SatCom Benchmark.
Provides categorized public and local iperf3 benchmark endpoints across regions:
- Japan & Asia-Pacific (including user's historical 89.187.160.1 Tokyo target)
- France & Europe (Scaleway Paris, Bouygues Telecom, Clouvider, Tele2)
- North America (Hurricane Electric, Clouvider East/West/Central)
- Local Loopback (127.0.0.1 embedded standalone)
- Custom / Manual input
"""

from dataclasses import dataclass
from typing import Optional


@dataclass
class ServerPreset:
    id: str
    region_key: str
    label_en: str
    label_fr: str
    label_ja: str
    address: str
    port: int = 5201
    note: str = ""

    def formatted_target(self) -> str:
        """Returns host or host:port if port is non-standard."""
        if not self.address:
            return ""
        if self.port and self.port != 5201:
            return f"{self.address}:{self.port}"
        return self.address

    def get_localized_label(self, lang: str = "en") -> str:
        if lang == "fr":
            return self.label_fr
        elif lang == "ja":
            return self.label_ja
        return self.label_en


REGIONS_ORDER = [
    ("all", "region_all"),
    ("jp_asia", "region_jp_asia"),
    ("europe", "region_europe"),
    ("north_america", "region_north_america"),
    ("local", "region_local"),
    ("custom", "region_custom"),
]


SERVER_PRESETS: list[ServerPreset] = [
    # -------------------------------------------------------------
    # 🇯🇵 Japan & Asia-Pacific
    # -------------------------------------------------------------
    ServerPreset(
        id="jp_tokyo_hist",
        region_key="jp_asia",
        label_en="Tokyo, Japan (89.187.160.1 - Historical Target)",
        label_fr="Tokyo, Japon (89.187.160.1 - Cible Historique)",
        label_ja="東京・日本 (89.187.160.1 - 初期サーバー)",
        address="89.187.160.1",
        port=5201,
        note="User original test server in Tokyo"
    ),
    ServerPreset(
        id="jp_tokyo_komagome",
        region_key="jp_asia",
        label_en="Tokyo / Komagome (HostHatch Port 30001)",
        label_fr="Tokyo / Komagome (HostHatch Port 30001)",
        label_ja="東京・駒込 (HostHatch Port 30001)",
        address="23.249.60.154",
        port=30001,
        note="Public active Japanese node"
    ),
    ServerPreset(
        id="jp_tokyo_dc",
        region_key="jp_asia",
        label_en="Tokyo Datacenter (Port 30001)",
        label_fr="Tokyo Datacenter (Port 30001)",
        label_ja="東京データセンター (Port 30001)",
        address="66.35.31.81",
        port=30001,
        note="Active Tokyo node"
    ),
    ServerPreset(
        id="hk_hosthatch",
        region_key="jp_asia",
        label_en="Hong Kong (HostHatch Port 30003)",
        label_fr="Hong Kong (HostHatch Port 30003)",
        label_ja="香港 (HostHatch Port 30003)",
        address="23.249.58.14",
        port=30003,
        note="Asia HostHatch"
    ),
    ServerPreset(
        id="hk_datacenter",
        region_key="jp_asia",
        label_en="Hong Kong Datacenter (Port 5201)",
        label_fr="Hong Kong Datacenter (Port 5201)",
        label_ja="香港データセンター (Port 5201)",
        address="84.17.57.129",
        port=5201,
        note="Asia Datacenter"
    ),

    # -------------------------------------------------------------
    # 🇪🇺 France & Europe
    # -------------------------------------------------------------
    ServerPreset(
        id="fr_paris_online",
        region_key="europe",
        label_en="Paris, France (Online.net / Scaleway)",
        label_fr="Paris, France (Online.net / Scaleway)",
        label_ja="パリ・フランス (Online.net / Scaleway)",
        address="ping.online.net",
        port=5201,
        note="Standard French Gigabit iperf3 reference"
    ),
    ServerPreset(
        id="fr_paris_bouygues",
        region_key="europe",
        label_en="Paris, France (Bouygues Telecom)",
        label_fr="Paris, France (Bouygues Telecom)",
        label_ja="パリ・フランス (Bouygues Telecom)",
        address="bouygues.testdebit.info",
        port=5201,
        note="Public French Speedtest node"
    ),
    ServerPreset(
        id="nl_ams_clouvider",
        region_key="europe",
        label_en="Amsterdam, Netherlands (Clouvider 10G)",
        label_fr="Amsterdam, Pays-Bas (Clouvider 10G)",
        label_ja="アムステルダム・オランダ (Clouvider 10G)",
        address="ams.speedtest.clouvider.net",
        port=5201,
        note="Western Europe 10Gbps node"
    ),
    ServerPreset(
        id="de_fra_clouvider",
        region_key="europe",
        label_en="Frankfurt, Germany (Clouvider 10G)",
        label_fr="Francfort, Allemagne (Clouvider 10G)",
        label_ja="フランクフルト・ドイツ (Clouvider 10G)",
        address="fra.speedtest.clouvider.net",
        port=5201,
        note="Central Europe DE-CIX"
    ),
    ServerPreset(
        id="uk_lon_clouvider",
        region_key="europe",
        label_en="London, UK (Clouvider 10G)",
        label_fr="Londres, Royaume-Uni (Clouvider 10G)",
        label_ja="ロンドン・英国 (Clouvider 10G)",
        address="lon.speedtest.clouvider.net",
        port=5201,
        note="UK LINX node"
    ),
    ServerPreset(
        id="se_tele2",
        region_key="europe",
        label_en="Stockholm, Sweden (Tele2)",
        label_fr="Stockholm, Suède (Tele2)",
        label_ja="ストックホルム・スウェーデン (Tele2)",
        address="speedtest.tele2.net",
        port=5201,
        note="Nordic Europe node"
    ),

    # -------------------------------------------------------------
    # 🇺🇸 North America
    # -------------------------------------------------------------
    ServerPreset(
        id="us_ca_he",
        region_key="north_america",
        label_en="California, USA (Hurricane Electric)",
        label_fr="Californie, USA (Hurricane Electric)",
        label_ja="カリフォルニア・米国 (Hurricane Electric)",
        address="iperf.he.net",
        port=5201,
        note="Fremont backbone node"
    ),
    ServerPreset(
        id="us_nyc_clouvider",
        region_key="north_america",
        label_en="New York, USA (Clouvider 10G)",
        label_fr="New York, USA (Clouvider 10G)",
        label_ja="ニューヨーク・米国 (Clouvider 10G)",
        address="nyc.speedtest.clouvider.net",
        port=5201,
        note="US East Coast"
    ),
    ServerPreset(
        id="us_la_clouvider",
        region_key="north_america",
        label_en="Los Angeles, USA (Clouvider 10G)",
        label_fr="Los Angeles, USA (Clouvider 10G)",
        label_ja="ロサンゼルス・米国 (Clouvider 10G)",
        address="la.speedtest.clouvider.net",
        port=5201,
        note="US West Coast"
    ),
    ServerPreset(
        id="us_chi_clouvider",
        region_key="north_america",
        label_en="Chicago, USA (Clouvider 10G)",
        label_fr="Chicago, USA (Clouvider 10G)",
        label_ja="シカゴ・米国 (Clouvider 10G)",
        address="chi.speedtest.clouvider.net",
        port=5201,
        note="US Midwest node"
    ),
    ServerPreset(
        id="us_dal_clouvider",
        region_key="north_america",
        label_en="Dallas, USA (Clouvider 10G)",
        label_fr="Dallas, USA (Clouvider 10G)",
        label_ja="ダラス・米国 (Clouvider 10G)",
        address="dal.speedtest.clouvider.net",
        port=5201,
        note="US South node"
    ),

    # -------------------------------------------------------------
    # 🖥️ Local Embedded Loopback
    # -------------------------------------------------------------
    ServerPreset(
        id="local_loopback",
        region_key="local",
        label_en="Embedded Local Server (127.0.0.1)",
        label_fr="Serveur Embarqué Local (127.0.0.1)",
        label_ja="内蔵ローカルサーバー (127.0.0.1)",
        address="127.0.0.1",
        port=5201,
        note="Offline standalone desktop test"
    ),

    # -------------------------------------------------------------
    # ✏️ Custom Manual
    # -------------------------------------------------------------
    ServerPreset(
        id="custom_manual",
        region_key="custom",
        label_en="Custom Server (Manual IP / Host)...",
        label_fr="Serveur Personnalisé (Saisie manuelle)...",
        label_ja="カスタムサーバー (手動入力)...",
        address="",
        port=5201,
        note="Custom gateway, SatCom terminal or private SDR"
    ),
]


def get_presets_for_region(region_key: Optional[str] = None) -> list[ServerPreset]:
    """Returns presets matching the given region_key ('all' returns all except custom)."""
    if not region_key or region_key == "all":
        return [p for p in SERVER_PRESETS if p.region_key != "custom"] + [
            p for p in SERVER_PRESETS if p.region_key == "custom"
        ]
    return [p for p in SERVER_PRESETS if p.region_key == region_key]


def find_preset_by_address(address: str) -> Optional[ServerPreset]:
    """Finds preset matching the given address/port string."""
    addr = address.strip()
    for p in SERVER_PRESETS:
        if p.formatted_target() == addr or p.address == addr:
            return p
    return None


def find_preset_by_id(preset_id: str) -> Optional[ServerPreset]:
    """Finds preset matching the given preset ID."""
    for p in SERVER_PRESETS:
        if p.id == preset_id:
            return p
    return None


# -----------------------------------------------------------------------------
# Semi-Live Non-Invasive Server Health Monitoring
# -----------------------------------------------------------------------------

import socket
import threading
import time
from typing import Callable


@dataclass
class ServerHealthStatus:
    preset_id: str
    state: str = "unknown"  # "online", "busy", "offline", "checking", "unknown"
    rtt_ms: Optional[float] = None
    last_check_time: float = 0.0
    message: str = ""

    @property
    def icon(self) -> str:
        if self.state == "online":
            return "🟢"
        elif self.state == "busy":
            return "🟠"
        elif self.state == "offline":
            return "🔴"
        elif self.state == "checking":
            return "🔄"
        return "⚪"


class ServerHealthChecker:
    """
    Lightweight, non-invasive health checker for benchmark endpoints.
    Rules to avoid server degradation or spamming:
    1. TTL Cache: Results cached for at least 60s (no repeat probes).
    2. Lightweight TCP ping: Background checks perform only a 1-packet TCP connect (150 bytes),
       never starting an iperf benchmark test or reserving server slots.
    3. Staggered queue: Probes only 1 server every 8 seconds (round-robin).
    4. Auto-pause: Automatically halts 100% during active flight/benchmark tests.
    5. On-demand priority: Fast check for currently selected server.
    """
    CACHE_TTL_DEFAULT = 60.0    # seconds
    CHECK_INTERVAL = 8.0        # seconds between round-robin background checks

    def __init__(self):
        self._lock = threading.Lock()
        self._statuses: dict[str, ServerHealthStatus] = {}
        self._listeners: list[Callable[[str, ServerHealthStatus], None]] = []
        self._active_preset_id: str = "jp_tokyo_hist"
        self._paused: bool = False
        self._stop_event = threading.Event()
        self._wake_event = threading.Event()
        self._worker_thread: Optional[threading.Thread] = None

        # Initialize unknown statuses
        for p in SERVER_PRESETS:
            self._statuses[p.id] = ServerHealthStatus(preset_id=p.id, state="unknown")

        self.start()

    def start(self):
        """Starts background monitoring thread if not already running."""
        with self._lock:
            if self._worker_thread is not None and self._worker_thread.is_alive():
                return
            self._stop_event.clear()
            self._worker_thread = threading.Thread(target=self._worker_loop, name="ServerHealthCheckerWorker", daemon=True)
            self._worker_thread.start()

    def stop(self):
        """Stops background monitoring thread."""
        self._stop_event.set()
        self._wake_event.set()
        if self._worker_thread and self._worker_thread.is_alive():
            self._worker_thread.join(timeout=1.0)

    def pause(self):
        """Pauses background checks (e.g. during active benchmark tests)."""
        with self._lock:
            self._paused = True

    def resume(self):
        """Resumes background checks."""
        with self._lock:
            self._paused = False
        self._wake_event.set()

    def is_paused(self) -> bool:
        with self._lock:
            return self._paused

    def set_active_preset_id(self, preset_id: str):
        """Sets the currently selected preset so it receives probe priority."""
        with self._lock:
            self._active_preset_id = preset_id
        # Trigger immediate check if stale
        self.request_check(preset_id, immediate=True)

    def add_listener(self, callback: Callable[[str, ServerHealthStatus], None]):
        """Registers a callback invoked when a server's status changes."""
        with self._lock:
            if callback not in self._listeners:
                self._listeners.append(callback)

    def get_status(self, preset_id: str) -> ServerHealthStatus:
        """Thread-safe retrieval of a preset's current health status."""
        with self._lock:
            st = self._statuses.get(preset_id)
            if st:
                return ServerHealthStatus(
                    preset_id=st.preset_id,
                    state=st.state,
                    rtt_ms=st.rtt_ms,
                    last_check_time=st.last_check_time,
                    message=st.message
                )
            return ServerHealthStatus(preset_id=preset_id, state="unknown")

    def get_all_statuses(self) -> dict[str, ServerHealthStatus]:
        """Thread-safe snapshot of all server statuses."""
        with self._lock:
            return {
                pid: ServerHealthStatus(
                    preset_id=st.preset_id,
                    state=st.state,
                    rtt_ms=st.rtt_ms,
                    last_check_time=st.last_check_time,
                    message=st.message
                )
                for pid, st in self._statuses.items()
            }

    def set_status(self, preset_id: str, state: str, rtt_ms: Optional[float] = None, message: str = ""):
        """Manually records status (e.g. from a real benchmark test result or error)."""
        updated_st = None
        listeners = []
        with self._lock:
            st = self._statuses.get(preset_id)
            if not st:
                st = ServerHealthStatus(preset_id=preset_id)
                self._statuses[preset_id] = st
            st.state = state
            if rtt_ms is not None:
                st.rtt_ms = rtt_ms
            st.message = message
            st.last_check_time = time.time()
            updated_st = ServerHealthStatus(st.preset_id, st.state, st.rtt_ms, st.last_check_time, st.message)
            listeners = list(self._listeners)

        if updated_st:
            for cb in listeners:
                try:
                    cb(preset_id, updated_st)
                except Exception:
                    pass

    def set_status_by_address(self, address: str, state: str, rtt_ms: Optional[float] = None, message: str = ""):
        """Resolves address to preset and updates status."""
        p = find_preset_by_address(address)
        if p:
            self.set_status(p.id, state=state, rtt_ms=rtt_ms, message=message)

    def request_check(self, preset_id: str, immediate: bool = True):
        """Requests a check for preset_id if stale. If immediate=True, runs async in background thread."""
        with self._lock:
            st = self._statuses.get(preset_id)
            now = time.time()
            # If checked recently within 15 seconds, keep current cache
            if st and (now - st.last_check_time < 15.0) and st.state != "unknown":
                return

        if immediate:
            threading.Thread(target=self._run_single_check, args=(preset_id,), daemon=True).start()
        else:
            self._wake_event.set()

    def _run_single_check(self, preset_id: str):
        preset = find_preset_by_id(preset_id)
        if not preset:
            return
        status = self._probe_preset_tcp(preset)
        self._apply_status(preset_id, status)

    def _apply_status(self, preset_id: str, status: ServerHealthStatus):
        listeners = []
        with self._lock:
            self._statuses[preset_id] = status
            listeners = list(self._listeners)

        for cb in listeners:
            try:
                cb(preset_id, status)
            except Exception:
                pass

    def _probe_preset_tcp(self, preset: ServerPreset) -> ServerHealthStatus:
        """Lightweight TCP ping probe with zero benchmark load."""
        if preset.id == "custom_manual" or not preset.address:
            return ServerHealthStatus(preset.id, state="unknown", message="Manual server entry")

        if preset.id == "local_loopback":
            s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            s.settimeout(0.3)
            try:
                s.connect(("127.0.0.1", preset.port or 5201))
                s.close()
                return ServerHealthStatus(preset.id, state="online", rtt_ms=0.2, last_check_time=time.time(), message="Local server ready")
            except Exception:
                return ServerHealthStatus(preset.id, state="offline", rtt_ms=None, last_check_time=time.time(), message="Local server stopped")

        host = preset.address
        port = preset.port or 5201

        # Fast TCP handshake (1 SYN/ACK)
        s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        s.settimeout(1.2)
        t0 = time.time()
        try:
            s.connect((host, port))
            dt_ms = (time.time() - t0) * 1000.0
            s.close()
            return ServerHealthStatus(preset.id, state="online", rtt_ms=dt_ms, last_check_time=time.time(), message=f"Online (~{dt_ms:.0f} ms)")
        except socket.timeout:
            return ServerHealthStatus(preset.id, state="offline", rtt_ms=None, last_check_time=time.time(), message="TCP connection timed out")
        except ConnectionRefusedError:
            return ServerHealthStatus(preset.id, state="offline", rtt_ms=None, last_check_time=time.time(), message="Port closed / Service not running")
        except Exception as e:
            return ServerHealthStatus(preset.id, state="offline", rtt_ms=None, last_check_time=time.time(), message=str(e))

    def _worker_loop(self):
        """Staggered round-robin monitoring thread."""
        while not self._stop_event.is_set():
            if self._paused:
                self._wake_event.wait(timeout=2.0)
                self._wake_event.clear()
                continue

            # 1. Determine which server to check
            candidate_id = None
            now = time.time()
            with self._lock:
                # Priority: active preset if stale (> 30s)
                active_st = self._statuses.get(self._active_preset_id)
                if active_st and (now - active_st.last_check_time > 30.0 or active_st.state == "unknown"):
                    candidate_id = self._active_preset_id
                else:
                    # Otherwise find preset with oldest check time
                    oldest_time = float("inf")
                    for p in SERVER_PRESETS:
                        if p.id == "custom_manual":
                            continue
                        st = self._statuses.get(p.id)
                        last_t = st.last_check_time if st else 0.0
                        if last_t < oldest_time:
                            oldest_time = last_t
                            candidate_id = p.id

                    # If candidate was checked within CACHE_TTL_DEFAULT, wait
                    if candidate_id and (now - oldest_time < self.CACHE_TTL_DEFAULT):
                        candidate_id = None

            if candidate_id and not self._paused:
                preset = find_preset_by_id(candidate_id)
                if preset:
                    st = self._probe_preset_tcp(preset)
                    self._apply_status(candidate_id, st)

            # Sleep staggered interval (8s) or wake up on user action
            self._wake_event.wait(timeout=self.CHECK_INTERVAL)
            self._wake_event.clear()


# Global Singleton Instance
_GLOBAL_HEALTH_CHECKER: Optional[ServerHealthChecker] = None


def get_server_health_checker() -> ServerHealthChecker:
    """Returns the singleton ServerHealthChecker instance."""
    global _GLOBAL_HEALTH_CHECKER
    if _GLOBAL_HEALTH_CHECKER is None:
        _GLOBAL_HEALTH_CHECKER = ServerHealthChecker()
    return _GLOBAL_HEALTH_CHECKER
