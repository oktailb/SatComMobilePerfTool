"""
Mobile Telemetry Receiver Widget
Provides GUI configuration for:
1. Zero-Install Web Sensor Streamer (HTTPS / HTTP) with QR Code & GPS/IMU support.
2. UDP socket receiver (Phyphox / HyperIMU / Sensor Logger).
3. Bluetooth Serial (COM Port SPP).
Includes real-time packet stats, network diagnostics dialog, and multi-language support (EN, FR, JA).
"""

import math
import serial.tools.list_ports
import webbrowser
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QRadioButton,
    QButtonGroup, QLineEdit, QComboBox, QPushButton, QGroupBox,
    QSpinBox, QCheckBox, QMessageBox, QFrame, QTextEdit, QDialog
)
from PySide6.QtCore import Qt, QTimer, Signal, Slot
from PySide6.QtGui import QPixmap, QImage, QPainter, QColor, QFont
from core.mobile_telemetry import (
    MobileTelemetryReceiver, get_network_interfaces, SERIAL_AVAILABLE
)
from core.i18n import t, register_language_listener


class MobileReceiverWidget(QWidget):
    status_change_signal = Signal(str, bool)

    def __init__(self, receiver: MobileTelemetryReceiver, parent=None):
        super().__init__(parent)
        self.receiver = receiver
        self._init_ui()

        # Connect receiver callback via thread-safe Qt signal
        self.status_change_signal.connect(self._apply_receiver_status)
        self.receiver.on_status_change = self._on_receiver_status_change

        # Timer to refresh packet stats
        self.stats_timer = QTimer(self)
        self.stats_timer.timeout.connect(self._update_stats)
        self.stats_timer.start(500)

        # Auto-start Web Server by default so QR code works instantly!
        self.btn_toggle_stream.setChecked(True)
        self._on_toggle_stream(True)

        self.retranslate_ui()
        register_language_listener(lambda _: self.retranslate_ui())

    def _init_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(6, 6, 6, 6)
        layout.setSpacing(8)

        # 1. Mode Selector
        self.grp_mode = QGroupBox()
        mode_layout = QHBoxLayout(self.grp_mode)

        self.btn_group = QButtonGroup(self)
        self.rad_web = QRadioButton()
        self.rad_web.setChecked(True)
        self.btn_group.addButton(self.rad_web)
        mode_layout.addWidget(self.rad_web)

        self.rad_udp = QRadioButton()
        self.btn_group.addButton(self.rad_udp)
        mode_layout.addWidget(self.rad_udp)

        self.rad_serial = QRadioButton()
        self.btn_group.addButton(self.rad_serial)
        mode_layout.addWidget(self.rad_serial)

        self.btn_group.buttonToggled.connect(self._on_mode_toggled)
        layout.addWidget(self.grp_mode)

        # 2. Connection Parameters (Interface, Port, Diagnostics, QR Code)
        self.grp_params = QGroupBox()
        main_param_layout = QHBoxLayout(self.grp_params)

        # Left Column: Network controls & text instructions
        left_col = QVBoxLayout()

        # Interface selector row
        iface_row = QHBoxLayout()
        self.lbl_net_iface = QLabel()
        iface_row.addWidget(self.lbl_net_iface)

        self.combo_iface = QComboBox()
        self.combo_iface.setEditable(True)
        self.combo_iface.activated.connect(self._on_iface_changed)
        self.combo_iface.currentTextChanged.connect(self._on_iface_text_changed)
        iface_row.addWidget(self.combo_iface, stretch=3)

        self.btn_refresh_iface = QPushButton()
        self.btn_refresh_iface.clicked.connect(self._refresh_network_interfaces)
        iface_row.addWidget(self.btn_refresh_iface, stretch=1)
        left_col.addLayout(iface_row)

        # Web URL banner with 1-click test button and Network Diagnostics
        url_box = QHBoxLayout()
        self.lbl_web_url = QLabel()
        self.lbl_web_url.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self.lbl_web_url.setStyleSheet("background: #0f172a; padding: 6px 10px; border-radius: 6px; border: 1px solid #0284c7;")
        url_box.addWidget(self.lbl_web_url, stretch=3)

        self.btn_open_web = QPushButton()
        self.btn_open_web.setStyleSheet("background: #1e293b; color: #38bdf8; border: 1px solid #38bdf8; padding: 4px 8px;")
        self.btn_open_web.clicked.connect(self._on_open_in_pc_browser)
        url_box.addWidget(self.btn_open_web, stretch=1)

        self.btn_diag_net = QPushButton()
        self.btn_diag_net.setStyleSheet("background: #334155; color: #f59e0b; border: 1px solid #f59e0b; padding: 4px 8px; font-weight: bold;")
        self.btn_diag_net.clicked.connect(self._on_run_network_diagnostics)
        url_box.addWidget(self.btn_diag_net, stretch=1)

        left_col.addLayout(url_box)

        # HTTPS Checkbox & Port row
        opt_row = QHBoxLayout()
        self.chk_https = QCheckBox()
        self.chk_https.setChecked(True)
        self.chk_https.setStyleSheet("color: #38bdf8; font-weight: bold;")
        self.chk_https.toggled.connect(self._on_https_toggled)
        opt_row.addWidget(self.chk_https)

        opt_row.addStretch()
        self.lbl_port = QLabel()
        opt_row.addWidget(self.lbl_port)
        self.spin_port = QSpinBox()
        self.spin_port.setRange(80, 65535)
        self.spin_port.setValue(8443)
        self.spin_port.valueChanged.connect(self._on_port_changed)
        opt_row.addWidget(self.spin_port)
        left_col.addLayout(opt_row)

        # Bluetooth Serial (COM ports)
        self.com_box = QWidget()
        com_layout = QHBoxLayout(self.com_box)
        com_layout.setContentsMargins(0, 0, 0, 0)
        self.lbl_com = QLabel()
        com_layout.addWidget(self.lbl_com)
        self.combo_com = QComboBox()
        self._refresh_com_ports()
        com_layout.addWidget(self.combo_com)
        left_col.addWidget(self.com_box)
        self.com_box.hide()

        # Instructions Banner
        self.lbl_instructions = QLabel()
        self.lbl_instructions.setWordWrap(True)
        self.lbl_instructions.setStyleSheet("background: #1e293b; padding: 6px; border-radius: 4px; color: #94a3b8; font-size: 11px;")
        left_col.addWidget(self.lbl_instructions)

        self.lbl_https_tip = QLabel()
        self.lbl_https_tip.setWordWrap(True)
        self.lbl_https_tip.setStyleSheet("background: #064e3b; border: 1px solid #059669; padding: 6px; border-radius: 4px; color: #a7f3d0; font-size: 10px;")
        left_col.addWidget(self.lbl_https_tip)

        main_param_layout.addLayout(left_col, stretch=1)

        # Right Column: QR Code Box
        self.qr_card = QFrame()
        self.qr_card.setFixedSize(168, 185)
        self.qr_card.setStyleSheet("background: #0f172a; border: 1px solid #334155; border-radius: 8px; padding: 4px;")
        qr_layout = QVBoxLayout(self.qr_card)
        qr_layout.setAlignment(Qt.AlignCenter)
        qr_layout.setContentsMargins(4, 4, 4, 4)
        qr_layout.setSpacing(4)

        self.lbl_qr_title = QLabel()
        self.lbl_qr_title.setStyleSheet("color: #38bdf8; font-weight: bold; font-size: 11px;")
        self.lbl_qr_title.setAlignment(Qt.AlignCenter)
        qr_layout.addWidget(self.lbl_qr_title)

        self.lbl_qr_img = QLabel()
        self.lbl_qr_img.setFixedSize(140, 140)
        self.lbl_qr_img.setAlignment(Qt.AlignCenter)
        self.lbl_qr_img.setStyleSheet("background: white; border-radius: 6px; padding: 2px;")
        qr_layout.addWidget(self.lbl_qr_img, alignment=Qt.AlignCenter)

        main_param_layout.addWidget(self.qr_card, 0, Qt.AlignRight | Qt.AlignVCenter)

        self._refresh_network_interfaces()
        layout.addWidget(self.grp_params)

        # 3. Actions & Calibration & Smoothing Filter
        self.grp_action = QGroupBox()
        act_col = QVBoxLayout(self.grp_action)

        btn_row = QHBoxLayout()
        self.btn_toggle_stream = QPushButton()
        self.btn_toggle_stream.setCheckable(True)
        self.btn_toggle_stream.setStyleSheet("background-color: #0284c7; color: white; font-weight: bold; padding: 6px;")
        self.btn_toggle_stream.toggled.connect(self._on_toggle_stream)
        btn_row.addWidget(self.btn_toggle_stream)

        self.btn_tare = QPushButton()
        self.btn_tare.setStyleSheet("background-color: #059669; color: white; font-weight: bold; padding: 6px;")
        self.btn_tare.clicked.connect(self._on_tare)
        btn_row.addWidget(self.btn_tare)

        self.btn_reset_tare = QPushButton()
        self.btn_reset_tare.setStyleSheet("padding: 6px;")
        self.btn_reset_tare.clicked.connect(self._on_reset_tare)
        btn_row.addWidget(self.btn_reset_tare)
        act_col.addLayout(btn_row)

        # Smoothing filter row
        smooth_row = QHBoxLayout()
        self.lbl_smoothing = QLabel()
        smooth_row.addWidget(self.lbl_smoothing)

        self.combo_smoothing = QComboBox()
        self.combo_smoothing.currentIndexChanged.connect(self._on_smoothing_changed)
        smooth_row.addWidget(self.combo_smoothing, stretch=2)
        act_col.addLayout(smooth_row)

        layout.addWidget(self.grp_action)

        # Status & Packet Counter
        stat_bar = QHBoxLayout()
        self.badge_status = QLabel(t("badge_state_stopped"))
        self.badge_status.setStyleSheet("background: #1e293b; padding: 3px 8px; border-radius: 4px; color: #94a3b8; font-weight: bold; font-size: 11px;")
        stat_bar.addWidget(self.badge_status)

        self.badge_packets = QLabel(t("badge_packets", count=0))
        self.badge_packets.setStyleSheet("background: #1e293b; padding: 3px 8px; border-radius: 4px; color: #38bdf8; font-size: 11px;")
        stat_bar.addWidget(self.badge_packets)

        self.badge_tare = QLabel("Tare: 0.0°")
        self.badge_tare.setStyleSheet("background: #1e293b; padding: 3px 8px; border-radius: 4px; color: #a855f7; font-size: 11px;")
        stat_bar.addWidget(self.badge_tare)

        stat_bar.addStretch()
        layout.addLayout(stat_bar)

    def _on_smoothing_changed(self, idx: int):
        lvl = self.combo_smoothing.itemData(idx) or "MEDIUM"
        self.receiver.set_smoothing_level(lvl)

    def retranslate_ui(self):
        self.grp_mode.setTitle(t("mobile_mode_group"))
        self.rad_web.setText(t("mode_web_qr"))
        self.rad_udp.setText(t("mode_udp"))
        self.rad_serial.setText(t("mode_serial"))

        self.grp_params.setTitle(t("mobile_connect_group"))
        self.lbl_net_iface.setText(t("network_iface_label"))
        self.btn_refresh_iface.setText(t("btn_refresh"))
        self.btn_open_web.setText(t("btn_open_pc"))
        self.btn_diag_net.setText(t("btn_diag_net"))
        self.chk_https.setText(t("chk_https"))
        self.lbl_https_tip.setText(t("https_tip"))
        self.lbl_port.setText(t("listening_port_label"))
        self.lbl_com.setText(t("com_port_label"))
        self.lbl_qr_title.setText(t("qr_card_title"))

        self.grp_action.setTitle(t("mobile_ctrl_group"))
        if self.btn_toggle_stream.isChecked():
            self.btn_toggle_stream.setText(t("btn_stop_receiver"))
        else:
            self.btn_toggle_stream.setText(t("btn_start_receiver"))
        self.btn_tare.setText(t("btn_tare"))
        self.btn_reset_tare.setText(t("btn_reset_tare"))
        self.lbl_smoothing.setText(t("smoothing_label"))

        cur_data = self.combo_smoothing.currentData()
        self.combo_smoothing.blockSignals(True)
        self.combo_smoothing.clear()
        self.combo_smoothing.addItem(t("smooth_med"), "MEDIUM")
        self.combo_smoothing.addItem(t("smooth_low"), "LOW")
        self.combo_smoothing.addItem(t("smooth_high"), "HIGH")
        self.combo_smoothing.addItem(t("smooth_off"), "RAW")

        for i in range(self.combo_smoothing.count()):
            if self.combo_smoothing.itemData(i) == cur_data:
                self.combo_smoothing.setCurrentIndex(i)
                break
        self.combo_smoothing.blockSignals(False)

        self._update_instructions_text()

    def _refresh_network_interfaces(self):
        current_data = self.combo_iface.currentData()
        self.combo_iface.clear()
        ifaces = get_network_interfaces()
        selected_idx = 0
        for idx, (label, ip) in enumerate(ifaces):
            self.combo_iface.addItem(label, ip)
            if current_data and current_data == ip:
                selected_idx = idx

        self.combo_iface.setCurrentIndex(selected_idx)
        self._update_instructions_text()

    def _refresh_com_ports(self):
        self.combo_com.clear()
        if SERIAL_AVAILABLE:
            ports = serial.tools.list_ports.comports()
            for p in ports:
                self.combo_com.addItem(f"{p.device} ({p.description})", p.device)
        if self.combo_com.count() == 0:
            self.combo_com.addItem("No COM Port Detected", "COM1")

    def _on_iface_changed(self, idx: int):
        self._update_instructions_text()

    def _on_iface_text_changed(self, text: str):
        self._update_instructions_text()

    def _on_https_toggled(self, checked: bool):
        if checked:
            self.spin_port.setValue(8443)
            self.lbl_https_tip.show()
        else:
            self.spin_port.setValue(8080)
            self.lbl_https_tip.hide()
        if self.receiver.is_running and self.rad_web.isChecked():
            self.receiver.start_web_server(port=self.spin_port.value(), use_https=checked)
        self._update_instructions_text()

    def _on_port_changed(self, port: int):
        if self.receiver.is_running and self.rad_web.isChecked():
            self.receiver.start_web_server(port=port, use_https=self.chk_https.isChecked())
        self._update_instructions_text()

    def _on_open_in_pc_browser(self):
        selected_ip = self._get_selected_ip()
        port = self.spin_port.value()
        proto = "https" if self.chk_https.isChecked() else "http"
        url = f"{proto}://{selected_ip}:{port}"
        try:
            webbrowser.open(url)
        except Exception:
            pass

    def _on_run_network_diagnostics(self):
        diag = self.receiver.run_network_diagnostics()
        dlg = QDialog(self)
        dlg.setWindowTitle(t("diag_dlg_title"))
        dlg.resize(580, 430)
        dlg_layout = QVBoxLayout(dlg)

        txt = QTextEdit()
        txt.setReadOnly(True)
        txt.setStyleSheet("background: #0f172a; color: #e2e8f0; font-family: Segoe UI; font-size: 11px; padding: 8px;")

        html_lines = [f"<h3>{t('diag_header')}</h3>"]
        status_text = f"<span style=\"color:#10b981;\">{t('diag_running', port=diag['port'])}</span>" if diag['web_server_active'] else f"<span style=\"color:#ef4444;\">{t('diag_stopped')}</span>"
        html_lines.append(f"<p><b>{t('diag_web_status')}</b> {status_text}</p>")

        probe_text = f"<span style=\"color:#10b981;\">{t('diag_passed')}</span>" if diag['loopback_test'] else f"<span style=\"color:#ef4444;\">{t('diag_failed')}</span>"
        html_lines.append(f"<p><b>{t('diag_loopback_probe', port=diag['port'])}</b> {probe_text}</p>")
        
        html_lines.append(f"<hr><h4>{t('diag_ifaces_title')}</h4><ul>")
        for lbl, ip in diag["interfaces"]:
            html_lines.append(f"<li><b>{lbl}</b></li>")
        html_lines.append("</ul>")

        html_lines.append(f"<hr><h4>{t('diag_recom_title')}</h4><ul>")
        if diag['loopback_test']:
            html_lines.append(f"<li style='margin-bottom:6px;'>{t('diag_rec_loopback_ok', port=diag['port'])}</li>")
        else:
            html_lines.append(f"<li style='margin-bottom:6px;'>{t('diag_rec_loopback_fail', port=diag['port'])}</li>")

        html_lines.append(f"<li style='margin-bottom:6px;'>{t('diag_rec_ap_isolation')}</li>")
        html_lines.append(f"<li style='margin-bottom:6px;'>{t('diag_rec_firewall')}</li>")
        html_lines.append(f"<li style='margin-bottom:6px;'>{t('diag_rec_permissions')}</li>")
        html_lines.append("</ul>")

        txt.setHtml("".join(html_lines))
        dlg_layout.addWidget(txt)

        btn_close = QPushButton(t("diag_btn_close"))
        btn_close.clicked.connect(dlg.accept)
        dlg_layout.addWidget(btn_close)
        dlg.exec()

    def _get_selected_ip(self) -> str:
        ip = self.combo_iface.currentData()
        if not ip:
            txt = self.combo_iface.currentText().strip()
            if ":" in txt:
                ip = txt.split(":")[-1].strip()
            else:
                ip = txt
        return ip if ip else "127.0.0.1"

    def _update_instructions_text(self):
        selected_ip = self._get_selected_ip()
        port = self.spin_port.value()
        proto = "https" if self.chk_https.isChecked() else "http"

        if self.rad_web.isChecked():
            full_url = f"{proto}://{selected_ip}:{port}"
            self.lbl_web_url.setText(f"<b>Web URL:</b> <a style='color:#38bdf8;' href='{full_url}'>{full_url}</a>")
            self.lbl_instructions.setText(t("web_instructions"))
            self.qr_card.show()
            self._render_qr_code(full_url)
            self.lbl_https_tip.setVisible(self.chk_https.isChecked())
        elif self.rad_udp.isChecked():
            self.lbl_web_url.setText(f"<b>UDP Target:</b> {selected_ip}:{port}")
            self.lbl_instructions.setText(t("udp_instructions", ip=selected_ip, port=port))
            self.qr_card.show()
            self._render_qr_code(f"udp://{selected_ip}:{port}")
            self.lbl_https_tip.hide()
        elif self.rad_serial.isChecked():
            self.lbl_web_url.setText(f"<b>Serial COM:</b> {self.combo_com.currentText()}")
            self.lbl_instructions.setText(t("serial_instructions"))
            self.qr_card.hide()
            self.lbl_https_tip.hide()

    def _render_qr_code(self, data: str):
        try:
            import qrcode
            from PIL.ImageQt import ImageQt
            
            qr = qrcode.QRCode(
                version=1,
                error_correction=qrcode.constants.ERROR_CORRECT_L,
                box_size=4,
                border=2,
            )
            qr.add_data(data)
            qr.make(fit=True)
            pil_img = qr.make_image(fill_color="black", back_color="white")
            
            qim = ImageQt(pil_img.convert("RGBA"))
            pixmap = QPixmap.fromImage(qim)
            self.lbl_qr_img.setPixmap(pixmap.scaled(140, 140, Qt.KeepAspectRatio, Qt.SmoothTransformation))
        except Exception:
            # Fallback simple QPainter in case qrcode is missing
            img_size = 140
            img = QImage(img_size, img_size, QImage.Format_RGB32)
            img.fill(QColor("white"))
            self.lbl_qr_img.setPixmap(QPixmap.fromImage(img))

    def _on_mode_toggled(self, btn, checked):
        if not checked:
            return
        if self.rad_web.isChecked():
            self.com_box.hide()
            self.spin_port.setValue(8443 if self.chk_https.isChecked() else 8080)
            self.chk_https.show()
        elif self.rad_udp.isChecked():
            self.com_box.hide()
            self.spin_port.setValue(5555)
            self.chk_https.hide()
        elif self.rad_serial.isChecked():
            self.com_box.show()
            self.chk_https.hide()

        self._update_instructions_text()
        if self.btn_toggle_stream.isChecked():
            self._restart_active_receiver()

    def _on_toggle_stream(self, checked: bool):
        if checked:
            self._restart_active_receiver()
            self.btn_toggle_stream.setText(t("btn_stop_receiver"))
            self.btn_toggle_stream.setStyleSheet("background-color: #dc2626; color: white; font-weight: bold; padding: 6px;")
        else:
            self.receiver.stop()
            self.btn_toggle_stream.setText(t("btn_start_receiver"))
            self.btn_toggle_stream.setStyleSheet("background-color: #0284c7; color: white; font-weight: bold; padding: 6px;")

    def _restart_active_receiver(self):
        port = self.spin_port.value()
        if self.rad_web.isChecked():
            self.receiver.start_web_server(port=port, use_https=self.chk_https.isChecked())
        elif self.rad_udp.isChecked():
            self.receiver.start_udp_listener(port=port)
        elif self.rad_serial.isChecked():
            com = self.combo_com.currentData() or "COM1"
            self.receiver.start_serial_listener(com)

    def _on_tare(self):
        self.receiver.tare_calibration()
        state = self.receiver.telemetry_mgr.get_state()
        self.badge_tare.setText(t("badge_tare_val", hdg=state.heading_deg, pitch=state.pitch_deg))
        QMessageBox.information(
            self,
            t("tare_dialog_title"),
            t("tare_dialog_msg", hdg=state.heading_deg, pitch=state.pitch_deg, roll=state.roll_deg)
        )

    def _on_reset_tare(self):
        self.receiver.reset_tare()
        self.badge_tare.setText("Tare: 0.0°")

    def _on_receiver_status_change(self, msg: str, is_ok: bool):
        """Worker-thread callback: safely dispatches status updates to the Qt main thread via signal."""
        self.status_change_signal.emit(msg, is_ok)

    @Slot(str, bool)
    def _apply_receiver_status(self, msg: str, is_ok: bool):
        """Executes safely on the Qt GUI main thread."""
        color = "#10b981" if is_ok else "#ef4444"
        self.badge_status.setText(f"{t('badge_state_active') if is_ok else t('badge_state_stopped')}: {msg}")
        self.badge_status.setStyleSheet(f"background: #1e293b; padding: 3px 8px; border-radius: 4px; color: {color}; font-weight: bold; font-size: 11px;")

    def _update_stats(self):
        self.badge_packets.setText(t("badge_packets", count=self.receiver.packet_count))
