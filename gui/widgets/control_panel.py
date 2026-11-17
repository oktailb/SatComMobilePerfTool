"""
Control Panel Widget
Configures iperf3 tests, TLE constellations, test sequencing, export format choices,
SatCom dedicated interface binding, session recording, and geographical server presets.
Supports dynamic internationalization (EN, FR, JA).
"""

from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QGridLayout, QLabel,
    QLineEdit, QComboBox, QSpinBox, QPushButton, QGroupBox,
    QCheckBox
)
from PySide6.QtCore import Qt, Signal, QTimer
from core.i18n import t, register_language_listener, get_current_language
from core.mobile_telemetry import get_network_interfaces
from core.server_presets import (
    get_presets_for_region, SERVER_PRESETS, ServerPreset,
    find_preset_by_id, get_server_health_checker, ServerHealthStatus
)


class ControlPanelWidget(QWidget):
    start_single_test_requested = Signal(str, str, str, str, int)  # server, proto, dir, bw, dur
    start_suite_requested = Signal(str, int, str)                 # server, dur_each, bw
    start_360_audit_requested = Signal(str, int, str)             # server, total_dur, bw
    stop_test_requested = Signal()
    constellation_changed = Signal(str, bool)                     # name, force_download
    record_toggle_requested = Signal(bool, str, str)              # start_stop, session_name, format
    pure_python_toggled = Signal(bool)
    bench_interface_changed = Signal(str)                         # chosen source IP or "auto"
    probe_server_requested = Signal(str)                         # target server IP
    local_server_toggled = Signal(bool)                           # enable embedded local iperf3 server

    def __init__(self, parent=None):
        super().__init__(parent)
        self._previous_server_ip = "89.187.160.1"
        self._advanced_visible = False
        self.health_checker = get_server_health_checker()
        self._init_ui()
        self.retranslate_ui()
        register_language_listener(lambda _: self.retranslate_ui())

        # Periodic UI sync for server health status (every 1.5s)
        self._health_timer = QTimer(self)
        self._health_timer.setInterval(1500)
        self._health_timer.timeout.connect(self._sync_server_health_ui)
        self._health_timer.start()

    def _init_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(4, 4, 4, 4)
        layout.setSpacing(6)

        # 2. SatCom Dedicated Network Adapter Binding
        self.grp_iface = QGroupBox()
        iface_layout = QHBoxLayout(self.grp_iface)
        self.lbl_bench_iface = QLabel()
        iface_layout.addWidget(self.lbl_bench_iface)

        self.combo_bench_iface = QComboBox()
        self.combo_bench_iface.setEditable(True)
        self.combo_bench_iface.activated.connect(self._on_iface_selected)
        self.combo_bench_iface.currentTextChanged.connect(self._on_iface_text_changed)
        iface_layout.addWidget(self.combo_bench_iface, stretch=3)

        self.btn_refresh_iface = QPushButton("🔄")
        self.btn_refresh_iface.setMaximumWidth(36)
        self.btn_refresh_iface.clicked.connect(self._refresh_interfaces)
        iface_layout.addWidget(self.btn_refresh_iface, stretch=1)
        layout.addWidget(self.grp_iface)

        # 3. Target iperf3 Benchmark Server (Geographical Presets & Custom IP)
        self.grp_server = QGroupBox()
        srv_layout = QVBoxLayout(self.grp_server)
        srv_layout.setContentsMargins(6, 6, 6, 6)
        srv_layout.setSpacing(4)

        # Row 1: Region & Preset selection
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
        self.btn_refresh_server.setToolTip("Refresh server health & availability (Fast TCP ping)")
        self.btn_refresh_server.setStyleSheet(
            "background-color: #334155; color: #f8fafc; font-weight: bold; border-radius: 4px; padding: 2px 6px;"
        )
        self.btn_refresh_server.clicked.connect(self._on_refresh_server_clicked)
        row_preset.addWidget(self.btn_refresh_server)

        srv_layout.addLayout(row_preset)

        # Row 1.5: Dedicated Live Health Badge
        row_status = QHBoxLayout()
        self.lbl_server_status_title = QLabel("Server Status:")
        self.lbl_server_status_title.setStyleSheet("font-size: 10px; color: #94a3b8; font-weight: bold;")
        row_status.addWidget(self.lbl_server_status_title)

        self.lbl_server_status = QLabel("⚪ Initializing...")
        self.lbl_server_status.setStyleSheet(
            "background-color: rgba(100, 116, 139, 0.15); color: #94a3b8; "
            "border: 1px solid rgba(148, 163, 184, 0.25); border-radius: 4px; padding: 2px 6px; font-size: 10px; font-weight: bold;"
        )
        row_status.addWidget(self.lbl_server_status, stretch=1)
        srv_layout.addLayout(row_status)

        # Row 2: Target IP/Host, [🔍 Test] probe button, and Local Server toggle
        row_target = QHBoxLayout()
        self.lbl_server = QLabel()
        row_target.addWidget(self.lbl_server)

        self.edit_server = QLineEdit("89.187.160.1")
        self.edit_server.setPlaceholderText("e.g. 89.187.160.1 or ping.online.net")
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

        # 4. FTE 1-Click Operations (Main Flight Operations Card)
        self.grp_fte = QGroupBox()
        fte_layout = QVBoxLayout(self.grp_fte)
        fte_layout.setSpacing(6)

        # Config row: Phase Duration
        fte_cfg_box = QHBoxLayout()
        self.lbl_phase_dur = QLabel()
        fte_cfg_box.addWidget(self.lbl_phase_dur)

        self.spin_phase_dur = QSpinBox()
        self.spin_phase_dur.setRange(2, 3000)
        self.spin_phase_dur.setValue(10)
        self.spin_phase_dur.valueChanged.connect(self._on_phase_dur_changed)
        fte_cfg_box.addWidget(self.spin_phase_dur, stretch=1)
        fte_cfg_box.addStretch(1)
        fte_layout.addLayout(fte_cfg_box)

        # Action Buttons Box
        fte_btn_box = QHBoxLayout()
        self.btn_start_suite = QPushButton()
        self.btn_start_suite.setStyleSheet(
            "background-color: #059669; color: white; font-weight: bold; font-size: 11px; padding: 7px 10px; border-radius: 4px;"
        )
        self.btn_start_suite.clicked.connect(self._on_start_suite)
        fte_btn_box.addWidget(self.btn_start_suite, stretch=4)

        self.btn_start_360_audit = QPushButton()
        self.btn_start_360_audit.setStyleSheet(
            "background-color: #7c3aed; color: white; font-weight: bold; font-size: 11px; padding: 7px 10px; border-radius: 4px;"
        )
        self.btn_start_360_audit.clicked.connect(self._on_start_360_audit)
        fte_btn_box.addWidget(self.btn_start_360_audit, stretch=3)

        self.btn_stop = QPushButton()
        self.btn_stop.clicked.connect(self.stop_test_requested.emit)
        fte_btn_box.addWidget(self.btn_stop, stretch=2)
        fte_layout.addLayout(fte_btn_box)

        # Live FTE Stepper & Status Banner
        self.lbl_fte_stepper = QLabel()
        self.lbl_fte_stepper.setAlignment(Qt.AlignCenter)
        self.lbl_fte_stepper.setStyleSheet(
            "background-color: #0f172a; color: #38bdf8; border: 1px solid #1e293b; border-radius: 4px; padding: 6px; font-weight: bold; font-size: 11px;"
        )
        fte_layout.addWidget(self.lbl_fte_stepper)
        layout.addWidget(self.grp_fte)

        # 5. Collapsible Advanced Settings & Single Probe
        self.btn_toggle_advanced = QPushButton()
        self.btn_toggle_advanced.setStyleSheet(
            "background-color: transparent; color: #94a3b8; text-align: left; font-size: 10px; font-weight: bold; border: none; padding: 2px 4px;"
        )
        self.btn_toggle_advanced.clicked.connect(self._toggle_advanced_panel)
        layout.addWidget(self.btn_toggle_advanced)

        self.w_advanced = QWidget()
        adv_grid = QGridLayout(self.w_advanced)
        adv_grid.setContentsMargins(0, 0, 0, 0)
        adv_grid.setSpacing(4)

        self.lbl_bw = QLabel()
        adv_grid.addWidget(self.lbl_bw, 0, 0)
        self.edit_bw = QComboBox()
        self.edit_bw.setEditable(True)
        for bw_label, bw_val in [
            ("10 Kbps (10K)", "10K"),
            ("25 Kbps (25K)", "25K"),
            ("50 Kbps (50K)", "50K"),
            ("100 Kbps (100K)", "100K"),
            ("250 Kbps (250K)", "250K"),
            ("500 Kbps (500K)", "500K"),
            ("1 000 Kbps (1M)", "1M"),
            ("2 000 Kbps (2M)", "2M"),
            ("5 000 Kbps (5M)", "5M"),
            ("10 000 Kbps (10M)", "10M"),
            ("25 000 Kbps (25M)", "25M"),
            ("50 000 Kbps (50M)", "50M"),
            ("100 000 Kbps (100M)", "100M"),
            ("250 000 Kbps (250M)", "250M"),
            ("500 000 Kbps (500M)", "500M"),
            ("1 000 000 Kbps (1G)", "1G"),
            ("2 500 000 Kbps (2.5G)", "2.5G"),
            ("5 000 000 Kbps (5G)", "5G"),
            ("10 000 000 Kbps (10G)", "10G"),
        ]:
            self.edit_bw.addItem(bw_label, bw_val)
        self.edit_bw.setCurrentIndex(12)  # Default 100M (100,000 Kbps)
        adv_grid.addWidget(self.edit_bw, 0, 1)

        self.lbl_proto = QLabel()
        adv_grid.addWidget(self.lbl_proto, 0, 2)
        self.combo_proto = QComboBox()
        self.combo_proto.addItems(["TCP", "UDP"])
        adv_grid.addWidget(self.combo_proto, 0, 3)

        self.lbl_dir = QLabel()
        adv_grid.addWidget(self.lbl_dir, 1, 0)
        self.combo_dir = QComboBox()
        self.combo_dir.addItems(["UPLOAD (Client->Sat)", "DOWNLOAD (Sat->Client)"])
        adv_grid.addWidget(self.combo_dir, 1, 1)

        self.lbl_dur = QLabel()
        adv_grid.addWidget(self.lbl_dur, 1, 2)
        self.spin_duration = QSpinBox()
        self.spin_duration.setRange(2, 3000)
        self.spin_duration.setValue(10)
        self.spin_duration.valueChanged.connect(self._on_spin_dur_changed)
        adv_grid.addWidget(self.spin_duration, 1, 3)

        self.chk_pure_python = QCheckBox("Pure Python (Zero-Binary)")
        self.chk_pure_python.toggled.connect(self.pure_python_toggled.emit)
        adv_grid.addWidget(self.chk_pure_python, 2, 0, 1, 2)

        self.btn_start_single = QPushButton()
        self.btn_start_single.setStyleSheet("background-color: #0284c7; color: white; font-weight: bold; font-size: 10px; padding: 4px 8px;")
        self.btn_start_single.clicked.connect(self._on_start_single)
        adv_grid.addWidget(self.btn_start_single, 2, 2, 1, 2)

        self.w_advanced.setVisible(False)
        layout.addWidget(self.w_advanced)

        # 6. Flight Session Recording & Export Format Selector
        self.grp_rec = QGroupBox()
        rec_grid = QGridLayout(self.grp_rec)

        self.lbl_session = QLabel()
        rec_grid.addWidget(self.lbl_session, 0, 0)
        self.edit_session = QLineEdit("Helicopter_Sat_Bench")
        rec_grid.addWidget(self.edit_session, 0, 1)

        self.lbl_format = QLabel()
        rec_grid.addWidget(self.lbl_format, 0, 2)
        self.combo_format = QComboBox()
        rec_grid.addWidget(self.combo_format, 0, 3)

        self.btn_record = QPushButton()
        self.btn_record.setCheckable(True)
        self.btn_record.setStyleSheet("background-color: #475569; color: white; font-weight: bold; font-size: 11px; padding: 6px 12px;")
        self.btn_record.toggled.connect(self._on_record_toggled)
        rec_grid.addWidget(self.btn_record, 1, 0, 1, 4)

        layout.addWidget(self.grp_rec)

        # Populate Presets
        self._populate_regions()
        self._populate_presets("jp_asia")

        self._refresh_interfaces()
        self.set_test_running(False)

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

        idx = 1  # default to jp_asia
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
        self._update_server_status_badge(cur_preset_id)

    def _format_preset_label(self, preset: ServerPreset, status: ServerHealthStatus, lang: str) -> str:
        base_label = preset.get_localized_label(lang)
        if preset.id == "custom_manual":
            return f"✏️ {base_label}"
        if preset.id == "local_loopback":
            if status.state == "online":
                return f"🟢 {base_label} [Ready]"
            return f"⚪ {base_label} [Stopped]"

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
        cur_preset_id = self.combo_server_preset.currentData()
        if not cur_preset_id:
            return
        lang = get_current_language()
        # In-place update of combo item texts without losing focus or selection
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

        self._update_server_status_badge(cur_preset_id)

    def _update_server_status_badge(self, preset_id: str):
        preset = find_preset_by_id(preset_id)
        if not preset or preset.id == "custom_manual":
            self.lbl_server_status.setText(t("server_status_desc_unknown"))
            self.lbl_server_status.setStyleSheet(
                "background-color: rgba(100, 116, 139, 0.15); color: #94a3b8; "
                "border: 1px solid rgba(148, 163, 184, 0.25); border-radius: 4px; padding: 2px 6px; font-size: 10px; font-weight: bold;"
            )
            return

        status = self.health_checker.get_status(preset_id)
        if preset.id == "local_loopback":
            if status.state == "online":
                self.lbl_server_status.setText(t("server_status_desc_local_ready"))
                self.lbl_server_status.setStyleSheet(
                    "background-color: rgba(34, 197, 94, 0.15); color: #22c55e; "
                    "border: 1px solid rgba(34, 197, 94, 0.3); border-radius: 4px; padding: 2px 6px; font-size: 10px; font-weight: bold;"
                )
            else:
                self.lbl_server_status.setText(t("server_status_desc_local_stopped"))
                self.lbl_server_status.setStyleSheet(
                    "background-color: rgba(100, 116, 139, 0.15); color: #94a3b8; "
                    "border: 1px solid rgba(148, 163, 184, 0.25); border-radius: 4px; padding: 2px 6px; font-size: 10px; font-weight: bold;"
                )
            return

        if status.state == "online":
            rtt = status.rtt_ms if status.rtt_ms is not None else 0.0
            self.lbl_server_status.setText(t("server_status_desc_online", rtt=f"{rtt:.0f}"))
            self.lbl_server_status.setStyleSheet(
                "background-color: rgba(34, 197, 94, 0.15); color: #22c55e; "
                "border: 1px solid rgba(34, 197, 94, 0.3); border-radius: 4px; padding: 2px 6px; font-size: 10px; font-weight: bold;"
            )
        elif status.state == "busy":
            self.lbl_server_status.setText(t("server_status_desc_busy"))
            self.lbl_server_status.setStyleSheet(
                "background-color: rgba(249, 115, 22, 0.15); color: #f97316; "
                "border: 1px solid rgba(249, 115, 22, 0.3); border-radius: 4px; padding: 2px 6px; font-size: 10px; font-weight: bold;"
            )
        elif status.state == "offline":
            msg = status.message or "Timeout"
            self.lbl_server_status.setText(t("server_status_desc_offline", msg=msg))
            self.lbl_server_status.setStyleSheet(
                "background-color: rgba(239, 68, 68, 0.15); color: #ef4444; "
                "border: 1px solid rgba(239, 68, 68, 0.3); border-radius: 4px; padding: 2px 6px; font-size: 10px; font-weight: bold;"
            )
        elif status.state == "checking":
            self.lbl_server_status.setText(t("server_status_desc_checking"))
            self.lbl_server_status.setStyleSheet(
                "background-color: rgba(56, 189, 248, 0.15); color: #38bdf8; "
                "border: 1px solid rgba(56, 189, 248, 0.3); border-radius: 4px; padding: 2px 6px; font-size: 10px; font-weight: bold;"
            )
        else:
            self.lbl_server_status.setText(t("server_status_desc_unknown"))
            self.lbl_server_status.setStyleSheet(
                "background-color: rgba(100, 116, 139, 0.15); color: #94a3b8; "
                "border: 1px solid rgba(148, 163, 184, 0.25); border-radius: 4px; padding: 2px 6px; font-size: 10px; font-weight: bold;"
            )

    def _on_refresh_server_clicked(self):
        pid = self.combo_server_preset.currentData()
        if pid:
            self.health_checker.set_status(pid, state="checking", message="Checking...")
            self._update_server_status_badge(pid)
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
        self._update_server_status_badge(preset_id)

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

    def _on_phase_dur_changed(self, val: int):
        self.spin_duration.blockSignals(True)
        self.spin_duration.setValue(val)
        self.spin_duration.blockSignals(False)
        self._update_suite_button_text()

    def _on_spin_dur_changed(self, val: int):
        self.spin_phase_dur.blockSignals(True)
        self.spin_phase_dur.setValue(val)
        self.spin_phase_dur.blockSignals(False)
        self._update_suite_button_text()

    def _update_suite_button_text(self):
        dur = self.spin_phase_dur.value()
        self.btn_start_suite.setText(t("btn_start_suite_dyn", dur=dur, total=dur * 4))

    def _toggle_advanced_panel(self):
        self._advanced_visible = not self._advanced_visible
        self.w_advanced.setVisible(self._advanced_visible)
        self.btn_toggle_advanced.setText(
            t("advanced_toggle_hide") if self._advanced_visible else t("advanced_toggle_show")
        )

    def set_test_running(self, running: bool):
        self.btn_start_suite.setEnabled(not running)
        self.btn_start_360_audit.setEnabled(not running)
        self.btn_start_single.setEnabled(not running)
        self.btn_stop.setEnabled(running)
        if running:
            self.health_checker.pause()
        else:
            self.health_checker.resume()

    def set_stepper_status(self, text: str, alert_type: str = "idle"):
        self.lbl_fte_stepper.setText(text)
        if alert_type == "active":
            self.lbl_fte_stepper.setStyleSheet(
                "background-color: #064e3b; color: #6ee7b7; border: 1px solid #059669; border-radius: 4px; padding: 6px; font-weight: bold; font-size: 11px;"
            )
        elif alert_type == "audit":
            self.lbl_fte_stepper.setStyleSheet(
                "background-color: #4c1d95; color: #c4b5fd; border: 1px solid #7c3aed; border-radius: 4px; padding: 6px; font-weight: bold; font-size: 11px;"
            )
        elif alert_type == "warning":
            self.lbl_fte_stepper.setStyleSheet(
                "background-color: #7f1d1d; color: #fca5a5; border: 1px solid #dc2626; border-radius: 4px; padding: 6px; font-weight: bold; font-size: 11px;"
            )
        else:
            self.lbl_fte_stepper.setStyleSheet(
                "background-color: #0f172a; color: #38bdf8; border: 1px solid #1e293b; border-radius: 4px; padding: 6px; font-weight: bold; font-size: 11px;"
            )

    def _refresh_interfaces(self):
        cur_ip = self.combo_bench_iface.currentData()
        self.combo_bench_iface.clear()
        self.combo_bench_iface.addItem(t("network_iface_auto"), "auto")

        ifaces = get_network_interfaces()
        sel_idx = 0
        for idx, (name, ip) in enumerate(ifaces):
            label = f"{name} ({ip})"
            if not ip.startswith("127."):
                self.combo_bench_iface.addItem(label, ip)
                if cur_ip and cur_ip == ip:
                    sel_idx = self.combo_bench_iface.count() - 1

        self.combo_bench_iface.setCurrentIndex(sel_idx)

    def _on_iface_selected(self, index: int):
        ip = self.combo_bench_iface.itemData(index) or "auto"
        self.bench_interface_changed.emit(ip)

    def _on_iface_text_changed(self, text: str):
        ip = self.combo_bench_iface.currentData()
        if not ip:
            if ":" in text:
                ip = text.split(":")[-1].strip()
            else:
                ip = text.strip()
        self.bench_interface_changed.emit(ip if ip else "auto")

    def retranslate_ui(self):
        self.grp_iface.setTitle(t("bench_iface_label"))
        self.lbl_bench_iface.setText(t("network_iface_label"))

        self.grp_server.setTitle(t("server_label"))
        self.lbl_server_region.setText(t("server_location_label"))
        self.lbl_server_preset.setText(t("server_preset_label"))
        self.lbl_server_status_title.setText(t("lbl_server_status_title"))
        self.btn_refresh_server.setToolTip(t("btn_refresh_server_tip"))
        self.lbl_server.setText(t("server_label"))
        self.btn_probe_server.setText(t("btn_probe_server"))
        self.chk_local_server.setText(t("chk_local_server"))

        self._populate_regions()
        cur_region = self.combo_region.currentData() or "jp_asia"
        self._populate_presets(cur_region)

        self.grp_fte.setTitle(t("fte_ops_title"))
        self.lbl_phase_dur.setText(t("phase_duration_label"))
        self._update_suite_button_text()
        self.btn_start_360_audit.setText(t("btn_start_360_audit"))
        self.btn_stop.setText(t("btn_stop_test"))
        self.lbl_fte_stepper.setText(t("fte_stepper_idle"))

        self.btn_toggle_advanced.setText(
            t("advanced_toggle_hide") if self._advanced_visible else t("advanced_toggle_show")
        )
        self.lbl_bw.setText(t("bandwidth_label"))
        self.lbl_proto.setText(t("proto_label"))
        self.lbl_dir.setText(t("direction_label"))
        self.btn_start_single.setText(t("btn_start_single"))

        self.grp_rec.setTitle(t("ctrl_record_group"))
        self.lbl_session.setText(t("session_name_label"))
        self.lbl_format.setText(t("export_format_label"))

        cur_fmt_data = self.combo_format.currentData() or "ALL"
        self.combo_format.clear()
        self.combo_format.addItem(t("format_all"), "ALL")
        self.combo_format.addItem(t("format_consolidated_v2"), "CONSOLIDATED_V2")
        self.combo_format.addItem(t("format_legacy_v1"), "LEGACY_V1")

        for idx in range(self.combo_format.count()):
            if self.combo_format.itemData(idx) == cur_fmt_data:
                self.combo_format.setCurrentIndex(idx)
                break

        if self.btn_record.isChecked():
            self.btn_record.setText(t("btn_record_stop"))
        else:
            self.btn_record.setText(t("btn_record_start"))

    def set_recording_state(self, recording: bool, session_name: str = ""):
        self.btn_record.blockSignals(True)
        self.btn_record.setChecked(recording)
        if recording:
            self.btn_record.setText(t("btn_record_stop"))
            self.btn_record.setStyleSheet("background-color: #dc2626; color: white; font-weight: bold; font-size: 11px; padding: 6px 12px;")
            if session_name:
                self.edit_session.setText(session_name)
        else:
            self.btn_record.setText(t("btn_record_start"))
            self.btn_record.setStyleSheet("background-color: #475569; color: white; font-weight: bold; font-size: 11px; padding: 6px 12px;")
        self.btn_record.blockSignals(False)

    def _on_local_server_toggled(self, checked: bool):
        if checked:
            self._previous_server_ip = self.edit_server.text().strip() or "89.187.160.1"
            self.edit_server.setText("127.0.0.1")
            for i in range(self.combo_region.count()):
                if self.combo_region.itemData(i) == "local":
                    self.combo_region.setCurrentIndex(i)
                    break
        else:
            if self.edit_server.text().strip() == "127.0.0.1":
                self.edit_server.setText(self._previous_server_ip)
            for i in range(self.combo_region.count()):
                if self.combo_region.itemData(i) == "jp_asia":
                    self.combo_region.setCurrentIndex(i)
                    break
        self.local_server_toggled.emit(checked)

    def _get_selected_bw_arg(self) -> str:
        val = self.edit_bw.currentData()
        if val:
            return str(val).strip()
        raw = self.edit_bw.currentText().strip()
        if "(" in raw and ")" in raw:
            return raw.split("(")[-1].split(")")[0].strip()
        return raw or "100M"

    def _on_start_single(self):
        server = self.edit_server.text().strip()
        proto = self.combo_proto.currentText()
        direction = "DOWNLOAD" if "DOWNLOAD" in self.combo_dir.currentText() else "UPLOAD"
        bw = self._get_selected_bw_arg()
        dur = self.spin_duration.value()
        self.start_single_test_requested.emit(server, proto, direction, bw, dur)

    def _on_start_suite(self):
        server = self.edit_server.text().strip()
        dur = self.spin_phase_dur.value()
        bw = self._get_selected_bw_arg()
        self.start_suite_requested.emit(server, dur, bw)

    def _on_start_360_audit(self):
        server = self.edit_server.text().strip()
        bw = "5M"  # Lightweight continuous stream for telemetry simulation
        dur = self.spin_phase_dur.value() * 10  # e.g. 10s * 10 = 100s or 120s
        if dur < 60:
            dur = 60
        self.start_360_audit_requested.emit(server, dur, bw)

    def _on_record_toggled(self, checked: bool):
        fmt = self.combo_format.currentData() or "CONSOLIDATED_V2"
        if checked:
            self.btn_record.setText(t("btn_record_stop"))
            self.btn_record.setStyleSheet("background-color: #dc2626; color: white; font-weight: bold; font-size: 11px; padding: 6px 12px;")
            self.record_toggle_requested.emit(True, self.edit_session.text().strip(), fmt)
        else:
            self.btn_record.setText(t("btn_record_start"))
            self.btn_record.setStyleSheet("background-color: #475569; color: white; font-weight: bold; font-size: 11px; padding: 6px 12px;")
            self.record_toggle_requested.emit(False, self.edit_session.text().strip(), fmt)
