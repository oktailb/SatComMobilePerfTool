"""
Main Application Window for Helicopter SatCom Benchmark
Backports all Android cockpit improvements to the Python Desktop Suite:
- Unified 2D Map + 360° Compass & Skyview Dome (HSI) as the primary view
- Automatic online CelesTrak TLE update at startup and constellation switch
- Continuous AUTO 4-Mode Time-Division Multiplexed (3s Round-Robin) cycling + single continuous modes
- 78-column raw telemetry correlation & automatic level-9 `.tar.gz` compression
"""

import os
import time
import math
import subprocess
import threading
from PySide6.QtWidgets import (
    QMainWindow, QWidget, QVBoxLayout, QHBoxLayout, QSplitter,
    QTabWidget, QLabel, QStatusBar, QMessageBox, QTextEdit,
    QComboBox, QPushButton
)
from PySide6.QtCore import Qt, QTimer, Signal, Slot
from PySide6.QtGui import QFont

from core.sat_engine import SatelliteGeometryEngine
from core.telemetry import TelemetryManager
from core.net_engine import NetworkBenchmarkEngine
from core.recorder import SessionRecorder
from core.mobile_telemetry import MobileTelemetryReceiver
from core.server_presets import get_server_health_checker
from core.i18n import t, set_language, register_language_listener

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
QPushButton {
    background-color: #e2e8f0;
    border: 1px solid #94a3b8;
    border-radius: 4px;
    padding: 5px 12px;
    color: #0f172a;
    font-weight: bold;
    font-size: 11px;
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
        self._last_record_tick_time = 0.0

        # 2. Build UI Layout
        self._init_ui()
        self.apply_theme(True)
        self.retranslate_ui()

        initial_srv = self.ctrl_panel.edit_server.text().strip() or "89.187.160.1"
        self.net_engine.start_ping_monitor(target=initial_srv, interval_sec=0.5)

        # 3. Connect thread-safe UI signals
        self.log_signal.connect(self._append_log_message)
        self.status_signal.connect(self._update_status_bar)
        self.recording_state_signal.connect(self.ctrl_panel.set_recording_state)
        self.test_running_signal.connect(self.ctrl_panel.set_test_running)
        self.test_finished_signal.connect(self._apply_test_finished)
        self.constellation_updated_signal.connect(self.attitude_ctrl.set_constellation_info)
        register_language_listener(lambda _: self.retranslate_ui())

        self._update_satellite_positions()
        self.attitude_ctrl.set_constellation_info(len(self.sat_engine.satellites), self.sat_engine.current_constellation)

        # Automatically refresh TLEs from CelesTrak on startup in background
        self._on_constellation_changed(self.sat_engine.current_constellation, True)

        # 4. High-performance UI & Charts Render Timer (30 FPS)
        self.ui_timer = QTimer(self)
        self.ui_timer.timeout.connect(self._on_ui_tick)
        self.ui_timer.start(33)

        # 5. Orbit Propagation Timer (1 Hz)
        self.orbit_timer = QTimer(self)
        self.orbit_timer.timeout.connect(self._update_satellite_positions)
        self.orbit_timer.start(1000)

    def _init_ui(self):
        self.resize(1420, 860)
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

        self.btn_theme_toggle = QPushButton("☀️ Day Mode")
        self.btn_theme_toggle.setStyleSheet("background: #334155; color: #f8fafc; padding: 3px 8px; font-weight: bold;")
        self.btn_theme_toggle.clicked.connect(self._toggle_theme)
        h_layout.addWidget(self.btn_theme_toggle)

        self.combo_lang = QComboBox()
        self.combo_lang.addItem("🇬🇧 English", "en")
        self.combo_lang.addItem("🇫🇷 Français", "fr")
        self.combo_lang.addItem("🇯🇵 日本語", "ja")
        self.combo_lang.currentIndexChanged.connect(self._on_language_selected)
        h_layout.addWidget(self.combo_lang)

        root_layout.addWidget(self.header)

        # --- Main Splitter ---
        splitter = QSplitter(Qt.Horizontal)

        # Left Container: Fused Map+Compass (Primary Tab 0), Smartphone Link, Standalone Radar, Polar Heatmap
        left_widget = QWidget()
        left_layout = QVBoxLayout(left_widget)
        left_layout.setContentsMargins(0, 0, 0, 0)

        self.tabs_visu = QTabWidget()

        self.map_widget = FootprintMapWidget()
        self.map_widget.tare_requested.connect(self._on_tare_requested)

        self.mobile_widget = MobileReceiverWidget(self.mobile_receiver)

        self.radar_widget = PolarRadarWidget()
        self.radar_widget.pitch_changed.connect(lambda p: self.telemetry_mgr.update_manual(pitch=p))
        self.radar_widget.roll_changed.connect(lambda r: self.telemetry_mgr.update_manual(roll=r))
        self.radar_widget.heading_changed.connect(lambda h: self.telemetry_mgr.update_manual(heading=h))

        self.heatmap_widget = AntennaHeatmapWidget()

        self.tabs_visu.addTab(self.map_widget, "🗺️🧭 Carte & Boussole Skyview (HSI)")
        self.tabs_visu.addTab(self.mobile_widget, t("tab_mobile"))
        self.tabs_visu.addTab(self.radar_widget, t("tab_radar"))
        self.tabs_visu.addTab(self.heatmap_widget, t("tab_heatmap"))
        left_layout.addWidget(self.tabs_visu, stretch=3)

        self.attitude_ctrl = AttitudeControlWidget(self.telemetry_mgr)
        self.attitude_ctrl.constellation_changed.connect(self._on_constellation_changed)
        self.attitude_ctrl.tare_calibrated.connect(lambda: self._show_status("🎯 Tare 0° appliquée", 3000))
        left_layout.addWidget(self.attitude_ctrl, stretch=1)
        splitter.addWidget(left_widget)

        # Right Container
        right_widget = QWidget()
        right_layout = QVBoxLayout(right_widget)
        right_layout.setContentsMargins(0, 0, 0, 0)

        self.charts_widget = RealtimeChartsWidget()
        right_layout.addWidget(self.charts_widget, stretch=3)

        self.ctrl_panel = ControlPanelWidget()
        self.ctrl_panel.start_continuous_requested.connect(self._on_start_continuous_mode)
        self.ctrl_panel.stop_test_requested.connect(self._on_stop_test)
        self.ctrl_panel.open_archive_requested.connect(self._on_open_archive)
        self.ctrl_panel.pure_python_toggled.connect(self._on_pure_python_toggled)
        self.ctrl_panel.bench_interface_changed.connect(self._on_bench_interface_changed)
        self.ctrl_panel.probe_server_requested.connect(self._on_probe_server)
        self.ctrl_panel.local_server_toggled.connect(self._on_local_server_toggled)
        self.ctrl_panel.edit_server.textChanged.connect(self._on_server_ip_changed)
        right_layout.addWidget(self.ctrl_panel, stretch=1)

        self.console_log = QTextEdit()
        self.console_log.setMaximumHeight(68)
        self.console_log.setReadOnly(True)
        right_layout.addWidget(self.console_log)

        splitter.addWidget(right_widget)
        splitter.setSizes([640, 780])
        root_layout.addWidget(splitter, stretch=1)

        self.status_bar = QStatusBar()
        self.setStatusBar(self.status_bar)

    def _on_tare_requested(self):
        self.telemetry_mgr.calibrate_pitch_roll_tare()
        self._log("🎯 Tare 0° appliquée (compensation support cabine).")
        self._show_status("🎯 Tare 0° appliquée", 3000)

    def _toggle_theme(self):
        self.apply_theme(not self.is_dark_theme)

    def apply_theme(self, is_dark: bool):
        self.is_dark_theme = is_dark
        if is_dark:
            self.setStyleSheet(DARK_STYLESHEET)
            self.btn_theme_toggle.setText(t("theme_day"))
            self.header.setStyleSheet("background-color: #0f172a; border-radius: 6px; padding: 4px;")
            self.title_lbl.setStyleSheet("color: #38bdf8;")
            self.console_log.setStyleSheet("background-color: #020617; color: #38bdf8; font-family: Consolas; font-size: 11px;")
        else:
            self.setStyleSheet(DAY_STYLESHEET)
            self.btn_theme_toggle.setText(t("theme_night"))
            self.header.setStyleSheet("background-color: #ffffff; border: 1px solid #cbd5e1; border-radius: 6px; padding: 4px;")
            self.title_lbl.setStyleSheet("color: #0284c7;")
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

        self.tabs_visu.setTabText(0, "🗺️🧭 Carte & Boussole Skyview (HSI)")
        self.tabs_visu.setTabText(1, t("tab_mobile"))
        self.tabs_visu.setTabText(2, t("tab_radar"))
        self.tabs_visu.setTabText(3, t("tab_heatmap"))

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
                min_elevation_deg=5.0
            )
            self._cached_satellites = sats

            footprints = self.sat_engine.compute_constellation_footprints(
                obs_lat=att.lat,
                obs_lon=att.lon
            )
            self._cached_footprints = footprints
        except Exception:
            pass

    def _on_ui_tick(self):
        att = self.telemetry_mgr.get_state()
        self.attitude_ctrl.sync_from_state(att)

        sats = self._cached_satellites

        # 1. Update Fused 2D Map + 360° Compass Skyview Dome
        self.map_widget.update_data(
            self._cached_footprints,
            att.lat,
            att.lon,
            att.alt_m,
            att.heading_deg,
            self.sat_engine.current_constellation,
            visible_satellites=sats,
            pitch_deg=att.pitch_deg,
            roll_deg=att.roll_deg,
            ground_speed_kmh=att.ground_speed_kmh,
            gps_track_deg=att.gps_track_deg,
            crab_angle_deg=att.crab_angle_deg
        )

        # 2. Update Standalone Polar Radar
        self.radar_widget.update_data(sats, att.heading_deg, att.pitch_deg, att.roll_deg, att.lat, att.lon, att.alt_m)

        # 3. Update Header Badges
        lat_dir = "N" if att.lat >= 0 else "S"
        lon_dir = "E" if att.lon >= 0 else "W"
        self.badge_gps.setText(f"📍 GPS: {abs(att.lat):.4f}°{lat_dir}, {abs(att.lon):.4f}°{lon_dir} | {int(att.alt_m)}m")
        self.badge_hdg.setText(f"{t('hdg_label')}: {int(att.heading_deg):03d}°")
        self.badge_pitch_roll.setText(t("pitch_roll_label", pitch=att.pitch_deg, roll=att.roll_deg))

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
            elif primary_sat.get("in_rotor_zone", primary_sat["elevation_deg"] >= 60.0):
                self.badge_los.setText(t("los_rotor_risk"))
                self.badge_los.setStyleSheet("background: #92400e; padding: 3px 8px; border-radius: 4px; color: #fef3c7; font-weight: bold; font-size: 11px;")
            else:
                self.badge_los.setText(t("los_clear"))
                self.badge_los.setStyleSheet("background: #065f46; padding: 3px 8px; border-radius: 4px; color: #6ee7b7; font-weight: bold; font-size: 11px;")
        else:
            self.badge_sat.setText(t("no_sat_visible"))
            self.badge_los.setText("LOS: N/A")

        # 4. Network Metrics & Charts
        net = self.net_engine.get_metric_snapshot()
        self.charts_widget.append_metrics(
            throughput_mbps=net.throughput_kbps,
            rtt_ms=net.rtt_ms,
            jitter_ms=net.jitter_ms,
            loss_pct=net.packet_loss_pct,
            retrans=net.retransmissions
        )

        if primary_sat and net.throughput_kbps > 0:
            self.heatmap_widget.add_sample(
                rel_azimuth_deg=primary_sat.get("rel_azimuth_deg", att.heading_deg),
                throughput_mbps=net.throughput_kbps
            )

        # 5. Record tick (at 1 Hz during active session to match Android raw flight recorder)
        now = time.time()
        if self.recorder.is_recording and (now - self._last_record_tick_time >= 1.0):
            self._last_record_tick_time = now
            self.recorder.record_tick(
                att,
                primary_sat,
                net,
                all_sats=sats,
                constellation=self.sat_engine.current_constellation
            )
            self.ctrl_panel.set_active_live_mode(net.test_type, len(self.recorder.samples))

    def _on_server_ip_changed(self, text: str):
        ip = text.strip()
        if ip:
            self.net_engine.set_ping_target(ip)

    def _on_probe_server(self, server: str):
        server = server.strip()
        if not server:
            return
        self._log(f"Probing iperf3 server {server}...")

        def _do_probe():
            ok, msg = self.net_engine.probe_server(server, port=5201, timeout_sec=2.0)
            checker = get_server_health_checker()
            if ok:
                self._log(f"✅ {msg}")
                self._show_status(f"Server {server} OK", 4000)
                checker.set_status_by_address(server, state="online", message=msg)
            else:
                self._log(f"❌ {msg}")
                self._show_status(f"Server {server} UNREACHABLE", 5000)
                checker.set_status_by_address(server, state="offline", message=msg)

        threading.Thread(target=_do_probe, daemon=True).start()

    def _on_local_server_toggled(self, enabled: bool):
        checker = get_server_health_checker()
        if enabled:
            ok, msg = self.net_engine.start_local_server(port=5201)
            self._log(f"🖥️ {msg}")
            self._show_status(msg, 4000)
            checker.set_status("local_loopback", state="online" if ok else "offline", rtt_ms=0.2 if ok else None, message=msg)
        else:
            self.net_engine.stop_local_server()
            checker.set_status("local_loopback", state="offline", message="Local server stopped")
            self._log("🖥️ Local iperf3 server stopped.")

    def _on_start_continuous_mode(self, server: str, mode_code: str, bw: str):
        """
        Unified START action:
        Starts continuous benchmarking (either AUTO_4X 3s cycle or the selected single mode)
        and automatically starts 78-column raw telemetry recording.
        """
        self.net_engine.set_ping_target(server)
        export_fmt = self.ctrl_panel.combo_format.currentData() or "ALL"
        base_tag = self.ctrl_panel.edit_session.text().strip() or "Helicopter_Sat_Bench"
        sess_name = f"{base_tag}_{self.sat_engine.current_constellation.replace(' ', '_')}_{mode_code}"

        self.recorder.start_session(sess_name, export_format=export_fmt)
        self._last_record_tick_time = 0.0
        self._set_test_running(True)
        self._log(f"▶ START: {mode_code} (Target BW: {bw}) -> Recording 78-col raw telemetry '{sess_name}'...")
        self._show_status(f"● REC {mode_code} ({bw}) in progress...", 3000)

        if mode_code == "AUTO_4X":
            self.net_engine.start_continuous_auto_cycle_4_modes(
                server=server,
                bandwidth=bw,
                slice_seconds=3,
                on_phase_change=lambda msg: self._show_status(f"● REC | {msg}", 3000),
            )
        else:
            proto = "UDP" if "UDP" in mode_code else "TCP"
            direction = "DOWNLOAD" if "DOWN" in mode_code else "UPLOAD"
            self.net_engine.start_iperf_test(
                server=server,
                protocol=proto,
                direction=direction,
                bandwidth=bw,
                duration=0,  # Continuous until STOP
                on_complete=self._on_test_finished
            )

    def _on_stop_test(self):
        self._suite_running = False
        self.net_engine.stop_iperf_test()
        self._set_test_running(False)
        if self.recorder.is_recording:
            export_path = self.recorder.stop_session()
            if export_path:
                kb = self.recorder.last_compressed_bytes / 1024.0 if self.recorder.last_compressed_bytes else 0.0
                self._log(f"✅ Session stopped & compressed: {export_path} ({kb:.1f} KB)")
                self._show_status(f"✅ Saved: {os.path.basename(export_path)} ({kb:.1f} KB)", 6000)
        else:
            self._log("⏹ Test stopped.")

    def _on_open_archive(self):
        path = self.recorder.last_exported_tar_gz_path
        if path and os.path.exists(path):
            folder = os.path.dirname(path)
            if os.name == "nt":
                subprocess.Popen(["explorer", "/select,", os.path.normpath(path)])
            self._show_status(f"📦 Archive: {path}", 5000)
        else:
            QMessageBox.information(
                self,
                "Archive .tar.gz",
                f"Aucune archive .tar.gz générée dans cette session.\nDossier des résultats : {self.recorder.output_dir}"
            )

    def _on_bench_interface_changed(self, ip: str):
        self.net_engine.set_bind_interface(ip)
        if ip and ip != "auto":
            self._log(f"Benchmark & Ping Engine bound to interface IP: {ip}")
        else:
            self._log("Benchmark & Ping Engine using System Default Route (Auto)")

    def _on_pure_python_toggled(self, checked: bool):
        self.net_engine.use_pure_python_fallback = checked
        self._log(f"Pure Python Benchmark mode: {'ENABLED' if checked else 'DISABLED'}")

    def _on_test_finished(self, summary: dict):
        self.test_finished_signal.emit(summary)

    @Slot(dict)
    def _apply_test_finished(self, summary: dict):
        self.recorder.set_last_iperf_summary(summary)
        if self.net_engine._auto_cycle_running:
            return
        self._set_test_running(False)
        if self.recorder.is_recording:
            export_path = self.recorder.stop_session()
            if export_path:
                kb = self.recorder.last_compressed_bytes / 1024.0 if self.recorder.last_compressed_bytes else 0.0
                self._log(f"✅ Archive saved: {export_path} ({kb:.1f} KB)")
                self._show_status(f"✅ Saved: {os.path.basename(export_path)} ({kb:.1f} KB)", 6000)

    def _on_constellation_changed(self, name: str, force_download: bool):
        # Automatically refresh from CelesTrak if not yet refreshed in this session
        should_force = force_download or (not self.sat_engine.was_refreshed_online(name))
        self._log(f"Syncing TLE constellation '{name}' (Online CelesTrak: {should_force})...")

        def _load_async():
            cnt = self.sat_engine.load_constellation(name, force_download=should_force)
            self._log(f"🛰️ TLE {name} active ({cnt} satellites).")
            self._show_status(f"🛰️ TLE {name} active ({cnt} satellites)", 4000)
            self._update_satellite_positions()
            self.constellation_updated_signal.emit(cnt, name)

        threading.Thread(target=_load_async, daemon=True).start()

    def is_benchmarking(self) -> bool:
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
