"""
Main Application Window for Helicopter SatCom Benchmark
Thread-safe, high performance architecture with separated UI render and orbital timers.
Supports live dynamic i18n (EN default, FR, JA), Day/Night Mode, and multiple export formats.
"""

import time
import math
import threading
from PySide6.QtWidgets import (
    QMainWindow, QWidget, QVBoxLayout, QHBoxLayout, QSplitter,
    QTabWidget, QLabel, QStatusBar, QMessageBox, QTextEdit,
    QComboBox, QPushButton
)
from PySide6.QtCore import Qt, QTimer, Signal, Slot
from PySide6.QtGui import QFont

from core.sat_engine import SatelliteGeometryEngine
from core.telemetry import TelemetryManager, AttitudeState
from core.net_engine import NetworkBenchmarkEngine, LiveNetworkMetric
from core.recorder import SessionRecorder
from core.mobile_telemetry import MobileTelemetryReceiver
from core.server_presets import get_server_health_checker
from core.i18n import t, set_language, get_current_language, register_language_listener

from gui.widgets.polar_radar import PolarRadarWidget
from gui.widgets.footprint_map import FootprintMapWidget
from gui.widgets.antenna_heatmap import AntennaHeatmapWidget
from gui.widgets.live_charts import RealtimeChartsWidget
from gui.widgets.attitude_widget import AttitudeControlWidget
from gui.widgets.control_panel import ControlPanelWidget
from gui.widgets.mobile_widget import MobileReceiverWidget


DARK_STYLESHEET = """
QMainWindow, QWidget {
    background-color: #0b1120;
    color: #e2e8f0;
    font-family: 'Segoe UI', Tahoma, Geneva, Verdana, sans-serif;
    font-size: 11px;
}
QGroupBox {
    border: 1px solid #334155;
    border-radius: 6px;
    margin-top: 8px;
    padding-top: 8px;
    font-weight: bold;
    font-size: 11px;
    color: #38bdf8;
}
QGroupBox::title {
    subcontrol-origin: margin;
    subcontrol-position: top left;
    left: 8px;
    padding: 0 4px;
    background-color: #0b1120;
}
QLineEdit, QComboBox, QSpinBox, QDoubleSpinBox {
    background-color: #1e293b;
    border: 1px solid #475569;
    border-radius: 4px;
    padding: 3px 6px;
    font-size: 11px;
    min-height: 22px;
    color: #f8fafc;
}
QLineEdit:focus, QComboBox:focus, QSpinBox:focus, QDoubleSpinBox:focus {
    border: 1px solid #38bdf8;
}
QPushButton {
    background-color: #334155;
    border: 1px solid #475569;
    border-radius: 4px;
    padding: 5px 12px;
    color: #f8fafc;
    font-weight: bold;
    font-size: 11px;
}
QPushButton:hover {
    background-color: #475569;
    border-color: #64748b;
}
QTabWidget::pane {
    border: 1px solid #334155;
    border-radius: 6px;
    background-color: #0f172a;
}
QTabBar::tab {
    background-color: #1e293b;
    color: #94a3b8;
    border: 1px solid #334155;
    padding: 5px 14px;
    font-size: 11px;
    margin-right: 2px;
    border-top-left-radius: 4px;
    border-top-right-radius: 4px;
}
QTabBar::tab:selected {
    background-color: #0f172a;
    color: #38bdf8;
    border-bottom: 2px solid #38bdf8;
    font-weight: bold;
}
QSlider::groove:horizontal {
    height: 6px;
    background: #334155;
    border-radius: 3px;
}
QSlider::handle:horizontal {
    background: #38bdf8;
    width: 14px;
    margin: -4px 0;
    border-radius: 7px;
}
QStatusBar {
    background-color: #0f172a;
    border-top: 1px solid #334155;
    color: #94a3b8;
    font-size: 11px;
    padding: 2px;
}
"""

DAY_STYLESHEET = """
QMainWindow, QWidget {
    background-color: #f1f5f9;
    color: #0f172a;
    font-family: 'Segoe UI', Tahoma, Geneva, Verdana, sans-serif;
    font-size: 11px;
}
QGroupBox {
    border: 1px solid #cbd5e1;
    border-radius: 6px;
    margin-top: 8px;
    padding-top: 8px;
    font-weight: bold;
    font-size: 11px;
    color: #0284c7;
    background-color: #ffffff;
}
QGroupBox::title {
    subcontrol-origin: margin;
    subcontrol-position: top left;
    left: 8px;
    padding: 0 4px;
    background-color: #ffffff;
}
QLineEdit, QComboBox, QSpinBox, QDoubleSpinBox {
    background-color: #ffffff;
    border: 1px solid #94a3b8;
    border-radius: 4px;
    padding: 3px 6px;
    font-size: 11px;
    min-height: 22px;
    color: #0f172a;
}
QLineEdit:focus, QComboBox:focus, QSpinBox:focus, QDoubleSpinBox:focus {
    border: 1px solid #0284c7;
}
QPushButton {
    background-color: #e2e8f0;
    border: 1px solid #94a3b8;
    border-radius: 4px;
    padding: 5px 12px;
    color: #0f172a;
    font-weight: bold;
    font-size: 11px;
}
QPushButton:hover {
    background-color: #cbd5e1;
    border-color: #64748b;
}
QTabWidget::pane {
    border: 1px solid #cbd5e1;
    border-radius: 6px;
    background-color: #ffffff;
}
QTabBar::tab {
    background-color: #e2e8f0;
    color: #475569;
    border: 1px solid #cbd5e1;
    padding: 5px 14px;
    font-size: 11px;
    margin-right: 2px;
    border-top-left-radius: 4px;
    border-top-right-radius: 4px;
}
QTabBar::tab:selected {
    background-color: #ffffff;
    color: #0284c7;
    border-bottom: 2px solid #0284c7;
    font-weight: bold;
}
QSlider::groove:horizontal {
    height: 6px;
    background: #cbd5e1;
    border-radius: 3px;
}
QSlider::handle:horizontal {
    background: #0284c7;
    width: 14px;
    margin: -4px 0;
    border-radius: 7px;
}
QStatusBar {
    background-color: #e2e8f0;
    border-top: 1px solid #cbd5e1;
    color: #475569;
    font-size: 11px;
    padding: 2px;
}
"""


class HelicopterSatComBenchWindow(QMainWindow):
    log_signal = Signal(str)
    status_signal = Signal(str, int)
    stepper_signal = Signal(str, str)
    recording_state_signal = Signal(bool, str)
    test_running_signal = Signal(bool)
    test_finished_signal = Signal(dict)
    constellation_updated_signal = Signal(int, str)

    def __init__(self):
        super().__init__()
        self.is_dark_theme = True

        # 1. Initialize Engines
        self.sat_engine = SatelliteGeometryEngine()
        self.telemetry_mgr = TelemetryManager()
        self.mobile_receiver = MobileTelemetryReceiver(self.telemetry_mgr)
        self.net_engine = NetworkBenchmarkEngine()
        self.recorder = SessionRecorder()

        self._cached_satellites: list[dict] = []
        self._cached_footprints: list[dict] = []
        self._suite_running = False
        self._last_orbit_calc_time = 0.0

        # 2. Build UI Layout
        self._init_ui()
        self.apply_theme(True)
        self.retranslate_ui()

        # Start continuous low-latency ping monitor targeting the configured benchmark server
        initial_srv = self.ctrl_panel.edit_server.text().strip() or "89.187.160.1"
        self.net_engine.start_ping_monitor(target=initial_srv, interval_sec=0.5)

        # 3. Connect thread-safe UI signals & language listener
        self.log_signal.connect(self._append_log_message)
        self.status_signal.connect(self._update_status_bar)
        self.stepper_signal.connect(self.ctrl_panel.set_stepper_status)
        self.recording_state_signal.connect(self.ctrl_panel.set_recording_state)
        self.test_running_signal.connect(self.ctrl_panel.set_test_running)
        self.test_finished_signal.connect(self._apply_test_finished)
        self.constellation_updated_signal.connect(self.attitude_ctrl.set_constellation_info)
        register_language_listener(lambda _: self.retranslate_ui())

        # Initial satellite calculation & constellation status sync
        self._update_satellite_positions()
        self.attitude_ctrl.set_constellation_info(len(self.sat_engine.satellites), self.sat_engine.current_constellation)

        # 4. High-performance UI & Charts Render Timer (30 FPS)
        self.ui_timer = QTimer(self)
        self.ui_timer.timeout.connect(self._on_ui_tick)
        self.ui_timer.start(33)

        # 5. Slow Orbit Propagation Timer (1 Hz)
        self.orbit_timer = QTimer(self)
        self.orbit_timer.timeout.connect(self._update_satellite_positions)
        self.orbit_timer.start(1000)

        self._log("System initialized. Skyfield loaded with " + str(len(self.sat_engine.satellites)) + " satellites.")

    def _init_ui(self):
        self.resize(1400, 860)
        central = QWidget()
        self.setCentralWidget(central)
        root_layout = QVBoxLayout(central)
        root_layout.setContentsMargins(10, 10, 10, 10)
        root_layout.setSpacing(8)

        # --- Top Telemetry & Controls Header Bar ---
        self.header = QWidget()
        self.header.setStyleSheet("background-color: #0f172a; border-radius: 6px; padding: 4px;")
        h_layout = QHBoxLayout(self.header)
        h_layout.setContentsMargins(8, 2, 8, 2)

        self.title_lbl = QLabel("HELICOPTER SATCOM BENCHMARK")
        self.title_lbl.setFont(QFont("Segoe UI", 11, QFont.Bold))
        self.title_lbl.setStyleSheet("color: #38bdf8;")
        h_layout.addWidget(self.title_lbl)

        h_layout.addStretch()

        self.badge_gps = QLabel("📍 GPS: 43.4367°N, 005.2150°E | 30m")
        self.badge_gps.setStyleSheet("background: #1e293b; padding: 3px 8px; border-radius: 4px; color: #38bdf8; font-weight: bold; font-size: 11px;")
        h_layout.addWidget(self.badge_gps)

        self.badge_hdg = QLabel("HDG: 000°")
        self.badge_hdg.setStyleSheet("background: #1e293b; padding: 3px 8px; border-radius: 4px; color: #f8fafc; font-weight: bold; font-size: 11px;")
        h_layout.addWidget(self.badge_hdg)

        self.badge_pitch_roll = QLabel("P: 0.0° | R: 0.0°")
        self.badge_pitch_roll.setStyleSheet("background: #1e293b; padding: 3px 8px; border-radius: 4px; color: #f8fafc; font-size: 11px;")
        h_layout.addWidget(self.badge_pitch_roll)

        self.badge_sat = QLabel("SAT: Searching...")
        self.badge_sat.setStyleSheet("background: #1e293b; padding: 3px 8px; border-radius: 4px; color: #10b981; font-weight: bold; font-size: 11px;")
        h_layout.addWidget(self.badge_sat)

        self.badge_los = QLabel("LOS: Clear")
        self.badge_los.setStyleSheet("background: #065f46; padding: 3px 8px; border-radius: 4px; color: #6ee7b7; font-weight: bold; font-size: 11px;")
        h_layout.addWidget(self.badge_los)

        # Theme Switcher (Day / Night)
        self.btn_theme_toggle = QPushButton("☀️ Day Mode")
        self.btn_theme_toggle.setStyleSheet("background: #334155; color: #f8fafc; padding: 3px 8px; font-weight: bold;")
        self.btn_theme_toggle.clicked.connect(self._toggle_theme)
        h_layout.addWidget(self.btn_theme_toggle)

        # Language Switcher
        self.combo_lang = QComboBox()
        self.combo_lang.addItem("🇬🇧 English", "en")
        self.combo_lang.addItem("🇫🇷 Français", "fr")
        self.combo_lang.addItem("🇯🇵 日本語", "ja")
        self.combo_lang.currentIndexChanged.connect(self._on_language_selected)
        h_layout.addWidget(self.combo_lang)

        root_layout.addWidget(self.header)

        # --- Main Splitter ---
        splitter = QSplitter(Qt.Horizontal)

        # Left Container
        left_widget = QWidget()
        left_layout = QVBoxLayout(left_widget)
        left_layout.setContentsMargins(0, 0, 0, 0)

        self.tabs_visu = QTabWidget()
        self.radar_widget = PolarRadarWidget()
        self.radar_widget.pitch_changed.connect(lambda p: self.telemetry_mgr.update_manual(pitch=p))
        self.radar_widget.roll_changed.connect(lambda r: self.telemetry_mgr.update_manual(roll=r))
        self.radar_widget.heading_changed.connect(lambda h: self.telemetry_mgr.update_manual(heading=h))

        self.heatmap_widget = AntennaHeatmapWidget()
        self.map_widget = FootprintMapWidget()
        self.map_widget.set_perf_test_checker(self.is_benchmarking)
        self.mobile_widget = MobileReceiverWidget(self.mobile_receiver)

        self.tabs_visu.addTab(self.radar_widget, t("tab_radar"))
        self.tabs_visu.addTab(self.map_widget, t("tab_footprint_map"))
        self.tabs_visu.addTab(self.heatmap_widget, t("tab_heatmap"))
        self.tabs_visu.addTab(self.mobile_widget, t("tab_mobile"))
        left_layout.addWidget(self.tabs_visu, stretch=2)

        self.attitude_ctrl = AttitudeControlWidget(self.telemetry_mgr)
        self.attitude_ctrl.constellation_changed.connect(self._on_constellation_changed)
        left_layout.addWidget(self.attitude_ctrl, stretch=1)
        splitter.addWidget(left_widget)

        # Right Container
        right_widget = QWidget()
        right_layout = QVBoxLayout(right_widget)
        right_layout.setContentsMargins(0, 0, 0, 0)

        self.charts_widget = RealtimeChartsWidget()
        right_layout.addWidget(self.charts_widget, stretch=3)

        self.ctrl_panel = ControlPanelWidget()
        self.ctrl_panel.start_single_test_requested.connect(self._on_start_single_test)
        self.ctrl_panel.start_suite_requested.connect(self._on_start_suite)
        self.ctrl_panel.start_360_audit_requested.connect(self._on_start_360_audit)
        self.ctrl_panel.stop_test_requested.connect(self._on_stop_test)
        self.ctrl_panel.record_toggle_requested.connect(self._on_record_toggle)
        self.ctrl_panel.pure_python_toggled.connect(self._on_pure_python_toggled)
        self.ctrl_panel.bench_interface_changed.connect(self._on_bench_interface_changed)
        self.ctrl_panel.probe_server_requested.connect(self._on_probe_server)
        self.ctrl_panel.local_server_toggled.connect(self._on_local_server_toggled)
        self.ctrl_panel.edit_server.textChanged.connect(self._on_server_ip_changed)
        right_layout.addWidget(self.ctrl_panel, stretch=1)

        self.console_log = QTextEdit()
        self.console_log.setMaximumHeight(70)
        self.console_log.setReadOnly(True)
        right_layout.addWidget(self.console_log)

        splitter.addWidget(right_widget)
        splitter.setSizes([560, 840])
        root_layout.addWidget(splitter, stretch=1)

        # Status Bar
        self.status_bar = QStatusBar()
        self.setStatusBar(self.status_bar)

    def _toggle_theme(self):
        self.apply_theme(not self.is_dark_theme)

    def apply_theme(self, is_dark: bool):
        self.is_dark_theme = is_dark
        if is_dark:
            self.setStyleSheet(DARK_STYLESHEET)
            self.btn_theme_toggle.setText(t("theme_day"))
            self.header.setStyleSheet("background-color: #0f172a; border-radius: 6px; padding: 4px;")
            self.title_lbl.setStyleSheet("color: #38bdf8;")
            self.badge_gps.setStyleSheet("background: #1e293b; padding: 3px 8px; border-radius: 4px; color: #38bdf8; font-weight: bold; font-size: 11px;")
            self.badge_hdg.setStyleSheet("background: #1e293b; padding: 3px 8px; border-radius: 4px; color: #f8fafc; font-weight: bold; font-size: 11px;")
            self.badge_pitch_roll.setStyleSheet("background: #1e293b; padding: 3px 8px; border-radius: 4px; color: #f8fafc; font-size: 11px;")
            self.console_log.setStyleSheet("background-color: #020617; color: #38bdf8; font-family: Consolas; font-size: 11px;")
        else:
            self.setStyleSheet(DAY_STYLESHEET)
            self.btn_theme_toggle.setText(t("theme_night"))
            self.header.setStyleSheet("background-color: #ffffff; border: 1px solid #cbd5e1; border-radius: 6px; padding: 4px;")
            self.title_lbl.setStyleSheet("color: #0284c7;")
            self.badge_gps.setStyleSheet("background: #f1f5f9; border: 1px solid #cbd5e1; padding: 3px 8px; border-radius: 4px; color: #0284c7; font-weight: bold; font-size: 11px;")
            self.badge_hdg.setStyleSheet("background: #f1f5f9; border: 1px solid #cbd5e1; padding: 3px 8px; border-radius: 4px; color: #0f172a; font-weight: bold; font-size: 11px;")
            self.badge_pitch_roll.setStyleSheet("background: #f1f5f9; border: 1px solid #cbd5e1; padding: 3px 8px; border-radius: 4px; color: #0f172a; font-size: 11px;")
            self.console_log.setStyleSheet("background-color: #ffffff; color: #0369a1; border: 1px solid #cbd5e1; font-family: Consolas; font-size: 11px;")

        self.radar_widget.set_theme(is_dark)
        self.map_widget.set_theme(is_dark)
        self.heatmap_widget.set_theme(is_dark)
        self.charts_widget.apply_theme(is_dark)

    def _on_language_selected(self, index: int):
        code = self.combo_lang.itemData(index)
        if code:
            set_language(code)

    def retranslate_ui(self):
        self.setWindowTitle(t("app_title"))
        self.title_lbl.setText(t("header_title"))
        self.btn_theme_toggle.setText(t("theme_day") if self.is_dark_theme else t("theme_night"))

        self.tabs_visu.setTabText(0, t("tab_radar"))
        self.tabs_visu.setTabText(1, t("tab_footprint_map"))
        self.tabs_visu.setTabText(2, t("tab_heatmap"))
        self.tabs_visu.setTabText(3, t("tab_mobile"))

        self.radar_widget.retranslate_ui()
        self.map_widget.retranslate_ui()
        self.attitude_ctrl.retranslate_ui()
        self.charts_widget.retranslate_ui()
        self.ctrl_panel.retranslate_ui()

        self._show_status(t("status_ready"))

    def _log(self, text: str):
        self.log_signal.emit(text)

    def _show_status(self, msg: str, timeout_ms: int = 0):
        self.status_signal.emit(msg, timeout_ms)

    def _set_stepper(self, text: str, alert_type: str = "idle"):
        self.stepper_signal.emit(text, alert_type)

    def _set_recording(self, recording: bool, session_name: str = ""):
        self.recording_state_signal.emit(recording, session_name)

    def _set_test_running(self, running: bool):
        self.test_running_signal.emit(running)

    @Slot(str)
    def _append_log_message(self, text: str):
        t_str = time.strftime("%H:%M:%S")
        self.console_log.append(f"[{t_str}] {text}")

    @Slot(str, int)
    def _update_status_bar(self, msg: str, timeout_ms: int = 0):
        if timeout_ms > 0:
            self.status_bar.showMessage(msg, timeout_ms)
        else:
            self.status_bar.showMessage(msg)

    def _update_satellite_positions(self):
        try:
            att = self.telemetry_mgr.get_state()
            sats = self.sat_engine.compute_visible_satellites(
                lat=att.lat,
                lon=att.lon,
                alt_m=att.alt_m,
                heading_deg=att.heading_deg,
                pitch_deg=att.pitch_deg,
                roll_deg=att.roll_deg,
                min_elevation_deg=10.0
            )
            self._cached_satellites = sats

            # Calculate theoretical ground coverage footprints for all satellites
            footprints = self.sat_engine.compute_constellation_footprints(
                obs_lat=att.lat,
                obs_lon=att.lon
            )
            self._cached_footprints = footprints
            self._last_orbit_calc_time = time.time()
        except Exception:
            pass

    def _on_ui_tick(self):
        att = self.telemetry_mgr.get_state()
        self.attitude_ctrl.sync_from_state(att)

        sats = self._cached_satellites

        # 1. Update Radar with attitude and live GPS coordinates
        self.radar_widget.update_data(sats, att.heading_deg, att.pitch_deg, att.roll_deg, att.lat, att.lon, att.alt_m)

        # 2. Update 2D Footprint Map with coverage circles and aircraft position
        self.map_widget.update_data(
            self._cached_footprints,
            att.lat,
            att.lon,
            att.alt_m,
            att.heading_deg,
            self.sat_engine.current_constellation
        )

        # 3. Update Header Badges
        lat_dir = "N" if att.lat >= 0 else "S"
        lon_dir = "E" if att.lon >= 0 else "W"
        self.badge_gps.setText(f"📍 GPS: {abs(att.lat):.4f}°{lat_dir}, {abs(att.lon):.4f}°{lon_dir} | {int(att.alt_m)}m")
        self.badge_hdg.setText(f"{t('hdg_label')}: {int(att.heading_deg):03d}°")
        self.badge_pitch_roll.setText(t("pitch_roll_label", pitch=att.pitch_deg, roll=att.roll_deg))

        # Check for significant GPS displacement (> ~200m) to trigger immediate satellite recalculation
        if not hasattr(self, "_last_calc_lat") or math.hypot(att.lat - self._last_calc_lat, att.lon - self._last_calc_lon) > 0.002:
            self._last_calc_lat = att.lat
            self._last_calc_lon = att.lon
            self._update_satellite_positions()

        primary_sat = sats[0] if sats else None
        if primary_sat:
            dist_km = primary_sat.get("distance_km")
            dist_badge = f" | {int(round(dist_km))} km" if dist_km is not None else ""
            self.badge_sat.setText(t("sat_badge_full",
                                     name=primary_sat['name'],
                                     el=int(round(primary_sat['elevation_deg'])),
                                     az=int(round(primary_sat['azimuth_deg'])),
                                     dist=dist_badge))
            if primary_sat.get("is_masked"):
                self.badge_los.setText(t("los_masked"))
                self.badge_los.setStyleSheet("background: #991b1b; padding: 3px 8px; border-radius: 4px; color: #fecaca; font-weight: bold; font-size: 11px;")
            elif primary_sat["elevation_deg"] >= 60.0:
                self.badge_los.setText(t("los_rotor_risk"))
                self.badge_los.setStyleSheet("background: #92400e; padding: 3px 8px; border-radius: 4px; color: #fef3c7; font-weight: bold; font-size: 11px;")
            else:
                self.badge_los.setText(t("los_clear"))
                self.badge_los.setStyleSheet("background: #065f46; padding: 3px 8px; border-radius: 4px; color: #6ee7b7; font-weight: bold; font-size: 11px;")
        else:
            self.badge_sat.setText(t("no_sat_visible"))
            self.badge_los.setText("LOS: N/A")

        # 3. Network Metrics & Charts
        net = self.net_engine.get_metric_snapshot()
        self.charts_widget.append_metrics(
            throughput_mbps=net.throughput_mbps,
            rtt_ms=net.rtt_ms,
            jitter_ms=net.jitter_ms,
            loss_pct=net.packet_loss_pct,
            retrans=net.retransmissions
        )

        # 4. Update Antenna Polar Heatmap
        if primary_sat and net.throughput_mbps > 0:
            self.heatmap_widget.add_sample(
                rel_azimuth_deg=primary_sat.get("rel_azimuth_deg", att.heading_deg),
                throughput_mbps=net.throughput_mbps
            )

        # 5. Record tick
        if self.recorder.is_recording:
            self.recorder.record_tick(att, primary_sat, net, all_sats=sats)

    def _on_server_ip_changed(self, text: str):
        ip = text.strip()
        if ip:
            self.net_engine.set_ping_target(ip)

    def _on_probe_server(self, server: str):
        server = server.strip()
        if not server:
            return
        self._log(f"Probing iperf3 server {server}:5201...")
        def _do_probe():
            ok, msg = self.net_engine.probe_server(server, port=5201, timeout_sec=2.0)
            checker = get_server_health_checker()
            if ok:
                self._log(f"✅ {msg}")
                self._show_status(f"Server {server}:5201 OK", 5000)
                checker.set_status_by_address(server, state="online", message=msg)
            else:
                self._log(f"❌ {msg}")
                self._show_status(f"Server {server}:5201 UNREACHABLE", 7000)
                if "busy" in msg.lower():
                    checker.set_status_by_address(server, state="busy", message=msg)
                else:
                    checker.set_status_by_address(server, state="offline", message=msg)
        threading.Thread(target=_do_probe, daemon=True).start()

    def _on_local_server_toggled(self, enabled: bool):
        checker = get_server_health_checker()
        if enabled:
            res = self.net_engine.start_local_server(port=5201)
            if isinstance(res, tuple):
                ok, msg = res
            else:
                ok = bool(res)
                msg = "Local iperf3 server started on port 5201" if ok else "Failed to start local iperf3 server"
            if ok:
                self._log(f"🖥️ {msg}")
                self._show_status(msg, 5000)
                checker.set_status("local_loopback", state="online", rtt_ms=0.2, message="Local server ready")
            else:
                self._log(f"⚠️ {msg}")
                self._show_status(msg, 5000)
                checker.set_status("local_loopback", state="offline", message=msg)
        else:
            self.net_engine.stop_local_server()
            checker.set_status("local_loopback", state="offline", message="Local server stopped")
            self._log("🖥️ Local iperf3 server stopped.")

    def _on_start_single_test(self, server: str, proto: str, direction: str, bw: str, dur: int):
        self.net_engine.set_ping_target(server)
        self._log(f"Starting {proto} {direction} test to {server} for {dur}s (Target BW: {bw})...")
        self._set_test_running(True)
        self._set_stepper(f"Test in progress: {proto} {direction} ({dur}s)...", alert_type="active")
        success = self.net_engine.start_iperf_test(
            server=server,
            protocol=proto,
            direction=direction,
            bandwidth=bw,
            duration=dur,
            on_complete=self._on_test_finished
        )
        if not success:
            self._set_test_running(False)
            self._set_stepper(t("fte_stepper_idle"))
            QMessageBox.warning(self, "Warning", "A benchmark test is already running!")

    def _on_bench_interface_changed(self, ip: str):
        self.net_engine.set_bind_interface(ip)
        if ip and ip != "auto":
            self._log(f"Benchmark & Ping Engine bound to interface IP: {ip}")
        else:
            self._log("Benchmark & Ping Engine using System Default Route (Auto)")

    def _on_pure_python_toggled(self, checked: bool):
        self.net_engine.use_pure_python_fallback = checked
        self._log(f"Pure Python Benchmark mode: {'ENABLED' if checked else 'DISABLED'}")

    def _on_start_suite(self, server: str, dur_each: int, bw: str):
        if self._suite_running:
            return
        self._suite_running = True
        self._set_test_running(True)
        export_fmt = self.ctrl_panel.combo_format.currentData() or "ALL"
        self._log(f"--- Starting Full 4-Phase Benchmark Suite on {server} (4 x {dur_each}s) ---")

        # Auto-start flight session recorder if not manually active
        auto_recorded = False
        if not self.recorder.is_recording:
            sess_name = f"Suite_4Phase_{time.strftime('%Y%m%d_%H%M%S')}"
            self.recorder.start_session(sess_name, export_format=export_fmt)
            self._set_recording(True, sess_name)
            self._log(f"Auto-started synchronized recording session '{sess_name}' (Format: {export_fmt}).")
            auto_recorded = True

        thread = threading.Thread(
            target=self._run_suite_worker,
            args=(server, dur_each, bw, auto_recorded, export_fmt),
            daemon=True
        )
        thread.start()

    def _run_suite_worker(self, server: str, dur_each: int, bw: str, auto_recorded: bool = False, export_fmt: str = "ALL"):
        self.net_engine.set_ping_target(server)
        
        # Pre-flight probe check
        ok, probe_msg = self.net_engine.probe_server(server, port=5201, timeout_sec=2.0)
        checker = get_server_health_checker()
        if not ok:
            self._log(f"⚠️ Pre-check Warning: {probe_msg}")
            self._set_stepper(f"⚠️ Warning: {probe_msg}", alert_type="warning")
            if "busy" in probe_msg.lower():
                checker.set_status_by_address(server, state="busy", message=probe_msg)
            else:
                checker.set_status_by_address(server, state="offline", message=probe_msg)
            time.sleep(1.0)
        else:
            checker.set_status_by_address(server, state="online", message=probe_msg)

        steps = [
            ("UDP", "DOWNLOAD", t("fte_stepper_phase_1")),
            ("UDP", "UPLOAD", t("fte_stepper_phase_2")),
            ("TCP", "DOWNLOAD", t("fte_stepper_phase_3")),
            ("TCP", "UPLOAD", t("fte_stepper_phase_4")),
        ]

        any_failed = False
        max_retries = 2  # Allows up to 2 retries (3 attempts total per phase)
        for proto, direction, label in steps:
            if not self._suite_running:
                break
            self._set_stepper(label, alert_type="active")

            def _execute_phase():
                completed_event = threading.Event()
                res = {}

                def _done(summary):
                    nonlocal res
                    res = summary
                    self.recorder.set_last_iperf_summary(summary)
                    completed_event.set()

                self.net_engine.start_iperf_test(
                    server=server,
                    protocol=proto,
                    direction=direction,
                    bandwidth=bw,
                    duration=dur_each,
                    on_complete=_done
                )
                completed_event.wait(timeout=dur_each + 8)
                return res

            phase_res = {}
            for attempt in range(1, max_retries + 2):
                if not self._suite_running:
                    break
                if attempt == 1:
                    self._log(f"Suite Phase: {label} starting...")
                else:
                    self._log(f"🔄 Phase {label} : nouvelle tentative ({attempt}/{max_retries + 1})...")

                phase_res = _execute_phase()
                if phase_res.get("success", True):
                    if attempt > 1:
                        self._log(f"✅ Phase {label} Completed (réussie à la tentative {attempt}/{max_retries + 1}).")
                    else:
                        self._log(f"✅ Phase {label} Completed.")
                    break
                else:
                    err = phase_res.get("error", "Connection error")
                    if attempt <= max_retries and self._suite_running:
                        self._log(f"⚠️ Phase {label} échouée ({err}). Pause 3s et relance ({attempt}/{max_retries} retries restants)...")
                        time.sleep(3.0)
                    else:
                        any_failed = True
                        self._log(f"❌ Phase {label} Failed après {attempt} tentative(s): {err}")
                        self._log(f"ℹ️ Poursuite de la suite vers la phase suivante...")

            # Cooldown between phases (3.0s) to allow remote iperf3 server socket cleanup
            if self._suite_running:
                time.sleep(3.0)

        self._suite_running = False
        self._set_test_running(False)
        if any_failed:
            self._set_stepper("⚠️ Suite finished with some phase errors (check log)", alert_type="warning")
        else:
            self._set_stepper(t("fte_stepper_idle"))

        if auto_recorded and self.recorder.is_recording:
            export_path = self.recorder.stop_session(export_format=export_fmt)
            self._set_recording(False)
            self._log(f"--- Full 4-Phase Suite Completed. Session data auto-saved to: {export_path} ---")
            self._show_status(f"Suite saved: {export_path}", 5000)
        else:
            self._log("--- Full 4-Phase Benchmark Suite Completed ---")

    def _on_start_360_audit(self, server: str, total_dur: int, bw: str):
        self.net_engine.set_ping_target(server)
        self._log(f"--- Starting 360° Tracking & GPS Masking Audit ({total_dur}s continuous stream) to {server} ---")
        self._set_test_running(True)
        self._set_stepper(t("fte_stepper_audit_360"), alert_type="audit")
        
        # Auto-start session recording if not currently recording
        if not self.recorder.is_recording:
            sess_name = f"Audit_360_Masking_{time.strftime('%Y%m%d_%H%M%S')}"
            self.recorder.start_session(sess_name, export_format="ALL")
            self._set_recording(True, sess_name)
            self._log(f"Auto-started synchronized recording session '{sess_name}'.")

        def _on_audit_done(summary):
            self.recorder.set_last_iperf_summary(summary)
            self._set_test_running(False)
            if not summary.get("success", True):
                err = summary.get("error", "Audit connection failed")
                self._log(f"❌ Audit stream error: {err}")
                self._set_stepper(f"⚠️ Audit Error: {err}", alert_type="warning")
            else:
                self._set_stepper(t("fte_stepper_idle"))
                self._log("--- 360° Orbit Audit Completed. Exporting Polar Masking Data ---")
            if self.recorder.is_recording:
                export_path = self.recorder.stop_session(export_format="ALL")
                self._set_recording(False)
                self._log(f"Audit data saved to: {export_path}")

        # Start continuous lightweight UDP upload probe
        self.net_engine.start_iperf_test(
            server=server,
            protocol="UDP",
            direction="UPLOAD",
            bandwidth=bw,
            duration=total_dur,
            on_complete=_on_audit_done
        )

    def _on_stop_test(self):
        self._suite_running = False
        self.net_engine.stop_iperf_test()
        self._set_test_running(False)
        self._set_stepper(t("fte_stepper_idle"))
        if self.recorder.is_recording:
            export_path = self.recorder.stop_session()
            self._set_recording(False)
            if export_path:
                self._log(f"Session data saved upon test stop: {export_path}")
        self._log("Test stopped by user.")

    def _on_test_finished(self, summary: dict):
        """Worker thread callback: safely dispatches test completion to GUI thread via Qt Signal."""
        self.test_finished_signal.emit(summary)

    @Slot(dict)
    def _apply_test_finished(self, summary: dict):
        """Executes safely on the main Qt GUI thread."""
        self.recorder.set_last_iperf_summary(summary)
        self._set_test_running(False)
        is_ok = summary.get("success", True)
        checker = get_server_health_checker()
        server_target = self.ctrl_panel.edit_server.text().strip()
        if is_ok:
            self._set_stepper(t("fte_stepper_idle"))
            self._log(f"✅ Test completed ({summary.get('protocol', 'TEST')} {summary.get('direction', '')}).")
            checker.set_status_by_address(server_target, state="online", message="Test completed successfully")
        else:
            err = summary.get("error", "iperf3 connection failed")
            if "busy" in err.lower():
                diag = f"Serveur iperf3 distant occupé. Les serveurs publics sont mono-client (1 seul test mondial à la fois). Réessayez dans 30s ou activez 'Serveur local iperf3 (127.0.0.1)'."
                self._set_stepper("⚠️ Serveur distant occupé", alert_type="warning")
                self._log(f"⚠️ {diag}")
                checker.set_status_by_address(server_target, state="busy", message="Serveur distant occupé")
            elif "timed out" in err.lower() or "unable to connect" in err.lower():
                diag = f"Connexion impossible au serveur {server_target} (délai dépassé ou port 5201 filtré par pare-feu / FAI)."
                self._set_stepper("⚠️ Timeout connexion", alert_type="warning")
                self._log(f"❌ {diag}")
                checker.set_status_by_address(server_target, state="offline", message="Timeout / Port 5201 fermé")
            else:
                self._set_stepper(f"⚠️ Erreur test: {err}", alert_type="warning")
                self._log(f"❌ Test Failed: {err}")
                checker.set_status_by_address(server_target, state="offline", message=err)

    def _on_constellation_changed(self, name: str, force_download: bool):
        self._log(f"Loading constellation '{name}' (Force download: {force_download})...")
        
        def _load_async():
            cnt = self.sat_engine.load_constellation(name, force_download=force_download)
            self._log(f"Loaded {cnt} satellites for {name}.")
            self._update_satellite_positions()
            self.constellation_updated_signal.emit(cnt, name)

        threading.Thread(target=_load_async, daemon=True).start()

    def _on_record_toggle(self, start: bool, session_name: str, export_format: str):
        if start:
            self.recorder.start_session(session_name, export_format=export_format)
            self._set_recording(True, session_name)
            self._log(f"Started recording session '{session_name}' (Format: {export_format}).")
            self._show_status(t("recording_status"))
        else:
            export_path = self.recorder.stop_session(export_format=export_format)
            self._set_recording(False)
            self._log(f"Stopped recording. Exported session data to: {export_path}")
            self._show_status(f"Session saved: {export_path}", 5000)
            if export_path:
                QMessageBox.information(self, "Export Complete", f"Session saved successfully ({export_format}):\n{export_path}")

    def is_benchmarking(self) -> bool:
        """Returns True when a benchmark test or suite is active to pause background map downloads."""
        return self._suite_running or getattr(self.net_engine, "_test_running", False)

    def closeEvent(self, event):
        self.ui_timer.stop()
        self.orbit_timer.stop()
        self.telemetry_mgr.stop_flight_simulation()
        self.mobile_receiver.stop()
        self.map_widget.tile_manager.stop()
        self.net_engine.stop_ping_monitor()
        self.net_engine.stop_iperf_test()
        self.net_engine.stop_local_server()
        event.accept()
