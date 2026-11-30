"""
Control Panel Widget (Unified Cockpit Operations)
Backports all Android cockpit improvements to the Python Desktop Suite:
- Target iperf3 Server (Geographical Presets & Live TCP Reachability)
- Bandwidth Limit ComboBox from 10K (10 Kbps) to 10G (10,000,000 Kbps) directly accessible
- FTE Mode Selector: [AUTO 4x (Cycle 3s)] (default) or [UDP DOWN | UDP UP | TCP DOWN | TCP UP]
- Single Unified Continuous START / STOP button (auto-records 78-column CSV + JSON & compresses to .tar.gz)
- Quick button to open/share the generated .tar.gz archive
"""

from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel,
    QLineEdit, QComboBox, QPushButton, QGroupBox, QCheckBox
)
from PySide6.QtCore import Qt, Signal, QTimer
from core.i18n import t, register_language_listener, get_current_language
from core.mobile_telemetry import get_network_interfaces
from core.server_presets import (
    get_presets_for_region, SERVER_PRESETS, ServerPreset,
    find_preset_by_id, get_server_health_checker, ServerHealthStatus
)


TYPICAL_BANDWIDTH_PRESETS = [
    ("10 Kbps (10K) — L-Band / Bas Débit", "10K"),
    ("25 Kbps (25K) — L-Band / Bas Débit", "25K"),
    ("50 Kbps (50K) — L-Band / Bas Débit", "50K"),
    ("100 Kbps (100K) — L-Band / Bas Débit", "100K"),
    ("250 Kbps (250K) — L-Band / Bas Débit", "250K"),
    ("500 Kbps (500K) — L-Band / Bas Débit", "500K"),
    ("1 000 Kbps (1M) — Ku/Ka Moyen Débit", "1M"),
    ("2 000 Kbps (2M) — Ku/Ka Moyen Débit", "2M"),
    ("5 000 Kbps (5M) — Ku/Ka Moyen Débit", "5M"),
    ("10 000 Kbps (10M) — Ku/Ka Moyen Débit", "10M"),
    ("25 000 Kbps (25M) — Ku/Ka Moyen Débit", "25M"),
    ("50 000 Kbps (50M) — Ku/Ka Moyen Débit", "50M"),
    ("100 000 Kbps (100M) — LEO Haut Débit", "100M"),
    ("250 000 Kbps (250M) — LEO Haut Débit", "250M"),
    ("500 000 Kbps (500M) — LEO Haut Débit", "500M"),
    ("1 000 000 Kbps (1G) — Banc Sol / Très Haut Débit", "1G"),
    ("2 500 000 Kbps (2.5G) — Banc Sol / Très Haut Débit", "2.5G"),
    ("5 000 000 Kbps (5G) — Banc Sol / Très Haut Débit", "5G"),
    ("10 000 000 Kbps (10G) — Banc Sol / Très Haut Débit", "10G"),
]


class ControlPanelWidget(QWidget):
    # Signals kept compatible with HelicopterSatComBenchWindow
    start_continuous_requested = Signal(str, str, str)           # server, mode_code ("AUTO_4X" or "UDP_DOWN"...), bw
    start_single_test_requested = Signal(str, str, str, str, int)
    start_suite_requested = Signal(str, int, str)
    start_360_audit_requested = Signal(str, int, str)
    stop_test_requested = Signal()
    constellation_changed = Signal(str, bool)
    record_toggle_requested = Signal(bool, str, str)
    open_archive_requested = Signal()
    pure_python_toggled = Signal(bool)
    bench_interface_changed = Signal(str)
    probe_server_requested = Signal(str)
    local_server_toggled = Signal(bool)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._previous_server_ip = "89.187.160.1"
        self._selected_mode_code = "AUTO_4X"  # "AUTO_4X", "UDP_DOWN", "UDP_UP", "TCP_DOWN", "TCP_UP"
        self._is_running = False
        self._sample_count = 0
        self.health_checker = get_server_health_checker()
        self._init_ui()
        self.retranslate_ui()
        register_language_listener(lambda _: self.retranslate_ui())

        self._health_timer = QTimer(self)
        self._health_timer.setInterval(1500)
        self._health_timer.timeout.connect(self._sync_server_health_ui)
        self._health_timer.start()

    def _init_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(4, 4, 4, 4)
        layout.setSpacing(6)

        # 1. SatCom Dedicated Network Adapter Binding
        self.grp_iface = QGroupBox()
        iface_layout = QHBoxLayout(self.grp_iface)
        iface_layout.setContentsMargins(6, 6, 6, 6)
        self.lbl_bench_iface = QLabel()
        iface_layout.addWidget(self.lbl_bench_iface)

        self.combo_bench_iface = QComboBox()
        self.combo_bench_iface.setEditable(True)
        self.combo_bench_iface.activated.connect(self._on_iface_selected)
        self.combo_bench_iface.currentTextChanged.connect(self._on_iface_text_changed)
        iface_layout.addWidget(self.combo_bench_iface, stretch=3)

        self.btn_refresh_iface = QPushButton("🔄")
        self.btn_refresh_iface.setMaximumWidth(34)
        self.btn_refresh_iface.clicked.connect(self._refresh_interfaces)
        iface_layout.addWidget(self.btn_refresh_iface)

        self.chk_pure_python = QCheckBox("Pure Python")
        self.chk_pure_python.toggled.connect(self.pure_python_toggled.emit)
        iface_layout.addWidget(self.chk_pure_python)
        layout.addWidget(self.grp_iface)

        # 2. Target iperf3 Benchmark Server
        self.grp_server = QGroupBox()
        srv_layout = QVBoxLayout(self.grp_server)
        srv_layout.setContentsMargins(6, 6, 6, 6)
        srv_layout.setSpacing(4)

        row_preset = QHBoxLayout()
        self.lbl_server_region = QLabel()
        row_preset.addWidget(self.lbl_server_region)

        self.combo_region = QComboBox()
        self.combo_region.currentIndexChanged.connect(self._on_region_changed)
        row_preset.addWidget(self.combo_region, stretch=2)

        self.lbl_server_preset = QLabel()
        row_preset.addWidget(self.lbl_server_preset)

        self.combo_server_preset = QComboBox()
        self.combo_server_preset.currentIndexChanged.connect(self._on_preset_changed)
        row_preset.addWidget(self.combo_server_preset, stretch=3)

        self.btn_refresh_server = QPushButton("🔄")
        self.btn_refresh_server.setMaximumWidth(30)
        self.btn_refresh_server.clicked.connect(self._on_refresh_server_clicked)
        row_preset.addWidget(self.btn_refresh_server)
        srv_layout.addLayout(row_preset)

        row_target = QHBoxLayout()
        self.lbl_server = QLabel()
        row_target.addWidget(self.lbl_server)

        self.edit_server = QLineEdit("89.187.160.1")
        row_target.addWidget(self.edit_server, stretch=3)

        self.btn_probe_server = QPushButton()
        self.btn_probe_server.setStyleSheet(
            "background-color: #0284c7; color: white; font-weight: bold; font-size: 10px; padding: 4px 8px; border-radius: 4px;"
        )
        self.btn_probe_server.clicked.connect(
            lambda: self.probe_server_requested.emit(self.edit_server.text().strip())
        )
        row_target.addWidget(self.btn_probe_server, stretch=1)

        self.chk_local_server = QCheckBox()
        self.chk_local_server.toggled.connect(self._on_local_server_toggled)
        row_target.addWidget(self.chk_local_server, stretch=2)
        srv_layout.addLayout(row_target)

        layout.addWidget(self.grp_server)

        # 3. Unified Flight Operations Deck (10K-10G Bandwidth ComboBox + AUTO 4x / 4 Modes + Single START/STOP)
        self.grp_fte = QGroupBox()
        fte_layout = QVBoxLayout(self.grp_fte)
        fte_layout.setContentsMargins(6, 6, 6, 6)
        fte_layout.setSpacing(6)

        # Row A: Bandwidth Limit ComboBox (10K to 10G) + Session Tag + Export Format
        bw_row = QHBoxLayout()
        self.lbl_bw = QLabel("Limite Débit :")
        bw_row.addWidget(self.lbl_bw)

        self.edit_bw = QComboBox()
        self.edit_bw.setEditable(True)
        for bw_label, bw_val in TYPICAL_BANDWIDTH_PRESETS:
            self.edit_bw.addItem(bw_label, bw_val)
        self.edit_bw.setCurrentIndex(12)  # Default 100M (100,000 Kbps)
        bw_row.addWidget(self.edit_bw, stretch=3)

        self.lbl_session = QLabel("Session :")
        bw_row.addWidget(self.lbl_session)
        self.edit_session = QLineEdit("Helicopter_Sat_Bench")
        bw_row.addWidget(self.edit_session, stretch=2)

        self.combo_format = QComboBox()
        bw_row.addWidget(self.combo_format, stretch=2)
        fte_layout.addLayout(bw_row)

        # Row B: Mode Selector Buttons (AUTO 4x + the 4 modes with FTE subtitles)
        mode_row = QHBoxLayout()
        mode_row.setSpacing(4)
        self._mode_buttons: dict[str, QPushButton] = {}
        mode_defs = [
            ("AUTO_4X", "AUTO 4x\n(Cycle 3s)"),
            ("UDP_DOWN", "UDP DOWN\n(Réception RF)"),
            ("UDP_UP", "UDP UP\n(Émission RF)"),
            ("TCP_DOWN", "TCP DOWN\n(DL Fichier/Web)"),
            ("TCP_UP", "TCP UP\n(UL Vidéo/Data)"),
        ]
        for code, text in mode_defs:
            btn = QPushButton(text)
            btn.setCheckable(True)
            btn.setMinimumHeight(38)
            btn.clicked.connect(lambda _, c=code: self._select_mode(c))
            self._mode_buttons[code] = btn
            mode_row.addWidget(btn, stretch=1)
        fte_layout.addLayout(mode_row)

        # Row C: Single Unified START / STOP Button + Open .tar.gz Archive Button
        action_row = QHBoxLayout()
        self.btn_start_stop = QPushButton()
        self.btn_start_stop.setMinimumHeight(38)
        self.btn_start_stop.clicked.connect(self._on_start_stop_clicked)
        action_row.addWidget(self.btn_start_stop, stretch=5)

        self.btn_export_archive = QPushButton("📦 Exporter .tar.gz")
        self.btn_export_archive.setMinimumHeight(38)
        self.btn_export_archive.setStyleSheet(
            "background-color: #1e293b; color: #38bdf8; border: 1px solid #38bdf8; "
            "font-weight: bold; font-size: 11px; padding: 6px 12px; border-radius: 6px;"
        )
        self.btn_export_archive.clicked.connect(self.open_archive_requested.emit)
        action_row.addWidget(self.btn_export_archive, stretch=2)
        fte_layout.addLayout(action_row)

        layout.addWidget(self.grp_fte)

        self._populate_regions()
        self._populate_presets("jp_asia")
        self._refresh_interfaces()
        self._select_mode("AUTO_4X")
        self.set_test_running(False)

    def _select_mode(self, mode_code: str):
        if self._is_running:
            return
        self._selected_mode_code = mode_code
        self._refresh_mode_buttons_style()
        self._refresh_start_stop_label()

    def set_active_live_mode(self, active_code: str, sample_count: int = 0):
        self._sample_count = sample_count
        self._refresh_mode_buttons_style(active_code)
        self._refresh_start_stop_label(active_code)

    def _refresh_mode_buttons_style(self, active_live_code: str = ""):
        for code, btn in self._mode_buttons.items():
            is_selected = (code == self._selected_mode_code)
            is_live = self._is_running and (code == active_live_code or (code == "AUTO_4X" and self._selected_mode_code == "AUTO_4X"))
            btn.setChecked(is_selected or is_live)
            if is_live and code != "AUTO_4X":
                btn.setStyleSheet(
                    "background-color: #059669; color: white; border: 1px solid #34d399; "
                    "font-weight: bold; font-size: 10px; border-radius: 5px;"
                )
            elif is_selected:
                btn.setStyleSheet(
                    "background-color: #0284c7; color: white; border: 1px solid #38bdf8; "
                    "font-weight: bold; font-size: 10px; border-radius: 5px;"
                )
            else:
                btn.setStyleSheet(
                    "background-color: #1e293b; color: #94a3b8; border: 1px solid #334155; "
                    "font-weight: bold; font-size: 10px; border-radius: 5px;"
                )

    def _refresh_start_stop_label(self, active_live_code: str = ""):
        if self._is_running:
            live_str = active_live_code or self._selected_mode_code
            self.btn_start_stop.setText(
                f"■ STOP (● REC {self._sample_count} éch. • {live_str})"
            )
            self.btn_start_stop.setStyleSheet(
                "background-color: #dc2626; color: white; font-weight: bold; "
                "font-size: 12px; padding: 8px 14px; border-radius: 6px;"
            )
        else:
            if self._selected_mode_code == "AUTO_4X":
                self.btn_start_stop.setText("▶ START (AUTO 4 MODES EN BOUCLE + ENREGISTREMENT BRUT .tar.gz)")
            else:
                self.btn_start_stop.setText(
                    f"▶ START ({self._selected_mode_code.replace('_', ' ')} CONTINU + ENREGISTREMENT BRUT .tar.gz)"
                )
            self.btn_start_stop.setStyleSheet(
                "background-color: #059669; color: white; font-weight: bold; "
                "font-size: 12px; padding: 8px 14px; border-radius: 6px;"
            )

    def _get_selected_bw_arg(self) -> str:
        val = self.edit_bw.currentData()
        if val:
            return str(val).strip()
        raw = self.edit_bw.currentText().strip()
        if "(" in raw and ")" in raw:
            return raw.split("(")[1].split(")")[0].strip()
        return raw or "100M"

    def _on_start_stop_clicked(self):
        if self._is_running:
            self.stop_test_requested.emit()
        else:
            server = self.edit_server.text().strip()
            bw = self._get_selected_bw_arg()
            self.start_continuous_requested.emit(server, self._selected_mode_code, bw)

    def set_test_running(self, running: bool):
        self._is_running = running
        for btn in self._mode_buttons.values():
            btn.setEnabled(not running)
        self.edit_bw.setEnabled(not running)
        self.combo_region.setEnabled(not running)
        self.combo_server_preset.setEnabled(not running)
        self.edit_server.setEnabled(not running)
        self._refresh_mode_buttons_style()
        self._refresh_start_stop_label()
        if running:
            self.health_checker.pause()
        else:
            self.health_checker.resume()

    def set_stepper_status(self, text: str, alert_type: str = "idle"):
        pass

    def set_recording_state(self, recording: bool, session_name: str = ""):
        if session_name:
            self.edit_session.setText(session_name)

    def _populate_regions(self):
        cur_region = self.combo_region.currentData() or "jp_asia"
        self.combo_region.blockSignals(True)
        self.combo_region.clear()
        self.combo_region.addItem(t("region_all"), "all")
        self.combo_region.addItem(t("region_jp_asia"), "jp_asia")
        self.combo_region.addItem(t("region_europe"), "europe")
        self.combo_region.addItem(t("region_north_america"), "north_america")
        self.combo_region.addItem(t("region_local"), "local")
        self.combo_region.addItem(t("region_custom"), "custom")

        idx = 1
        for i in range(self.combo_region.count()):
            if self.combo_region.itemData(i) == cur_region:
                idx = i
                break
        self.combo_region.setCurrentIndex(idx)
        self.combo_region.blockSignals(False)

    def _populate_presets(self, region_key: str):
        presets = get_presets_for_region(region_key)
        lang = get_current_language()
        cur_preset_id = self.combo_server_preset.currentData() or "jp_tokyo_hist"

        self.combo_server_preset.blockSignals(True)
        self.combo_server_preset.clear()
        for p in presets:
            status = self.health_checker.get_status(p.id)
            label = self._format_preset_label(p, status, lang)
            self.combo_server_preset.addItem(label, p.id)

        idx = 0
        for i in range(self.combo_server_preset.count()):
            if self.combo_server_preset.itemData(i) == cur_preset_id:
                idx = i
                break
        self.combo_server_preset.setCurrentIndex(idx)
        self.combo_server_preset.blockSignals(False)

    def _format_preset_label(self, preset: ServerPreset, status: ServerHealthStatus, lang: str) -> str:
        base_label = preset.get_localized_label(lang)
        if preset.id == "custom_manual":
            return f"✏️ {base_label}"
        if preset.id == "local_loopback":
            return f"🟢 {base_label} [Ready]" if status.state == "online" else f"⚪ {base_label} [Stopped]"
        if status.state == "online":
            rtt_str = f" [{int(status.rtt_ms)}ms]" if status.rtt_ms is not None else ""
            return f"🟢 {base_label}{rtt_str}"
        elif status.state == "busy":
            return f"🟠 {base_label} [{t('server_status_busy_badge')}]"
        elif status.state == "offline":
            return f"🔴 {base_label} [{t('server_status_offline_badge')}]"
        elif status.state == "checking":
            return f"🔄 {base_label}..."
        return f"⚪ {base_label}"

    def _sync_server_health_ui(self):
        lang = get_current_language()
        for i in range(self.combo_server_preset.count()):
            pid = self.combo_server_preset.itemData(i)
            if not pid:
                continue
            preset = find_preset_by_id(pid)
            if not preset:
                continue
            status = self.health_checker.get_status(pid)
            new_text = self._format_preset_label(preset, status, lang)
            if self.combo_server_preset.itemText(i) != new_text:
                self.combo_server_preset.setItemText(i, new_text)

    def _on_refresh_server_clicked(self):
        pid = self.combo_server_preset.currentData()
        if pid:
            self.health_checker.set_status(pid, state="checking", message="Checking...")
            self.health_checker.request_check(pid, immediate=True)

    def _on_region_changed(self, index: int):
        region_key = self.combo_region.itemData(index) or "all"
        self._populate_presets(region_key)
        self._on_preset_changed(self.combo_server_preset.currentIndex())

    def _on_preset_changed(self, index: int):
        preset_id = self.combo_server_preset.itemData(index)
        if not preset_id:
            return
        self.health_checker.set_active_preset_id(preset_id)
        preset = next((p for p in SERVER_PRESETS if p.id == preset_id), None)
        if not preset:
            return
        if preset.id == "local_loopback":
            self.chk_local_server.blockSignals(True)
            self.chk_local_server.setChecked(True)
            self.chk_local_server.blockSignals(False)
            self.edit_server.setText("127.0.0.1")
            self.local_server_toggled.emit(True)
        elif preset.id == "custom_manual":
            self.chk_local_server.blockSignals(True)
            self.chk_local_server.setChecked(False)
            self.chk_local_server.blockSignals(False)
            self.edit_server.setFocus()
        else:
            if self.chk_local_server.isChecked():
                self.chk_local_server.blockSignals(True)
                self.chk_local_server.setChecked(False)
                self.chk_local_server.blockSignals(False)
                self.local_server_toggled.emit(False)
            self.edit_server.setText(preset.formatted_target())

    def _refresh_interfaces(self):
        cur_ip = self.combo_bench_iface.currentData()
        self.combo_bench_iface.clear()
        self.combo_bench_iface.addItem(t("iface_auto_default"), "auto")

        ifaces = get_network_interfaces()
        sel_idx = 0
        for name, ip in ifaces:
            if not ip.startswith("127."):
                self.combo_bench_iface.addItem(f"{name} ({ip})", ip)
                if cur_ip and cur_ip == ip:
                    sel_idx = self.combo_bench_iface.count() - 1
        self.combo_bench_iface.setCurrentIndex(sel_idx)

    def _on_iface_selected(self, index: int):
        ip = self.combo_bench_iface.itemData(index) or "auto"
        self.bench_interface_changed.emit(ip)

    def _on_iface_text_changed(self, text: str):
        ip = self.combo_bench_iface.currentData()
        if not ip:
            ip = text.split(":")[-1].strip() if ":" in text else text.strip()
        self.bench_interface_changed.emit(ip if ip else "auto")

    def _on_local_server_toggled(self, checked: bool):
        if checked:
            self._previous_server_ip = self.edit_server.text().strip() or "89.187.160.1"
            self.edit_server.setText("127.0.0.1")
        else:
            if self.edit_server.text().strip() == "127.0.0.1":
                self.edit_server.setText(self._previous_server_ip)
        self.local_server_toggled.emit(checked)

    def retranslate_ui(self):
        self.grp_iface.setTitle(t("bench_iface_label"))
        self.lbl_bench_iface.setText(t("network_iface_label"))
        self.grp_server.setTitle(t("server_label"))
        self.lbl_server_region.setText(t("server_location_label"))
        self.lbl_server_preset.setText(t("server_preset_label"))
        self.lbl_server.setText(t("server_label"))
        self.btn_probe_server.setText(t("btn_probe_server"))
        self.chk_local_server.setText(t("chk_local_server"))

        self._populate_regions()
        cur_region = self.combo_region.currentData() or "jp_asia"
        self._populate_presets(cur_region)

        self.grp_fte.setTitle(t("fte_ops_title"))
        self.lbl_bw.setText(t("bandwidth_label"))
        self.lbl_session.setText(t("session_name_label"))

        cur_fmt_data = self.combo_format.currentData() or "ALL"
        self.combo_format.clear()
        self.combo_format.addItem("📦 .tar.gz + CSV 78 col + JSON v2.2 + v1", "ALL")
        self.combo_format.addItem("📦 .tar.gz + CSV 78 col + JSON v2.2", "CONSOLIDATED_V2")
        self.combo_format.addItem("Legacy bench.ps1 (JSON v1)", "LEGACY_V1")

        for idx in range(self.combo_format.count()):
            if self.combo_format.itemData(idx) == cur_fmt_data:
                self.combo_format.setCurrentIndex(idx)
                break

        self._refresh_start_stop_label()
