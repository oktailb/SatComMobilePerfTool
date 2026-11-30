"""
Constellation, Cockpit Tare & GPS Position Widget
Streamlined to match the flight philosophy:
- SatCom Constellation selector (Starlink, OneWeb, Iridium NEXT, GPS) with automatic & manual online TLE update
- 1-Click Cockpit Mounting Tare (0° Pitch/Roll calibration)
- GPS coordinates readout & Airbus Helicopters base presets (for ground bench testing when no phone GPS is streaming)
"""

from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QGridLayout, QLabel,
    QDoubleSpinBox, QComboBox, QGroupBox, QPushButton
)
from PySide6.QtCore import Signal
from core.telemetry import AttitudeState, TelemetryManager
from core.i18n import t, register_language_listener


AIRBUS_HELICOPTERS_SITES = {
    "Marignane (France - HQ)": (43.4367, 5.2150, 30.0),
    "Kobe (Japan - AH Japan)": (34.6328, 135.2289, 10.0),
    "Donauwörth (Germany - H135/H145)": (48.7118, 10.7767, 400.0),
    "Grand Prairie, TX (USA - AH NA)": (32.7001, -97.0475, 155.0),
    "Albacete (Spain - AH España)": (38.9486, -1.8636, 700.0),
    "Oxford / Kidlington (UK - AH UK)": (51.8368, -1.3200, 85.0),
    "Toulouse / Blagnac (France)": (43.6047, 1.4442, 250.0),
    "Custom GPS Coordinates": None,
}


class AttitudeControlWidget(QWidget):
    constellation_changed = Signal(str, bool)  # name, force_download
    tare_calibrated = Signal()

    def __init__(self, telemetry_mgr: TelemetryManager, parent=None):
        super().__init__(parent)
        self.telemetry_mgr = telemetry_mgr
        self._init_ui()
        self.retranslate_ui()
        register_language_listener(lambda _: self.retranslate_ui())

    def _init_ui(self):
        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(4, 4, 4, 4)
        main_layout.setSpacing(6)

        # 1. SatCom Constellation Configuration & Cockpit Tare
        self.grp_sat = QGroupBox()
        sat_vlayout = QVBoxLayout(self.grp_sat)
        sat_vlayout.setContentsMargins(6, 6, 6, 6)
        sat_vlayout.setSpacing(4)

        sat_row = QHBoxLayout()
        self.lbl_constellation = QLabel()
        sat_row.addWidget(self.lbl_constellation)

        self.combo_constellation = QComboBox()
        self.combo_constellation.addItems(["Starlink", "OneWeb", "Iridium NEXT", "GPS (NAVSTAR)"])
        self.combo_constellation.currentTextChanged.connect(
            lambda name: self.constellation_changed.emit(name, False)
        )
        sat_row.addWidget(self.combo_constellation, stretch=2)

        self.btn_update_tle = QPushButton()
        self.btn_update_tle.setStyleSheet(
            "background-color: #0284c7; color: white; font-weight: bold; padding: 4px 8px; border-radius: 4px;"
        )
        self.btn_update_tle.clicked.connect(
            lambda: self.constellation_changed.emit(self.combo_constellation.currentText(), True)
        )
        sat_row.addWidget(self.btn_update_tle, stretch=1)

        self.btn_tare = QPushButton("🎯 Tare 0°")
        self.btn_tare.setStyleSheet(
            "background-color: #059669; color: white; font-weight: bold; padding: 4px 8px; border-radius: 4px;"
        )
        self.btn_tare.clicked.connect(self._on_tare_clicked)
        sat_row.addWidget(self.btn_tare, stretch=1)

        self.btn_reset_tare = QPushButton("⟲ Reset Tare")
        self.btn_reset_tare.clicked.connect(self._on_reset_tare_clicked)
        sat_row.addWidget(self.btn_reset_tare)
        sat_vlayout.addLayout(sat_row)

        self.lbl_sat_count = QLabel("Loaded: 288 satellites")
        self.lbl_sat_count.setStyleSheet("color: #38bdf8; font-size: 10px; font-weight: bold;")
        sat_vlayout.addWidget(self.lbl_sat_count)

        main_layout.addWidget(self.grp_sat)

        # 2. Position GPS (Live Smartphone GPS or Airbus Helicopters Site Preset)
        self.grp_pos = QGroupBox()
        grid_pos = QGridLayout(self.grp_pos)
        grid_pos.setContentsMargins(6, 6, 6, 6)

        self.lbl_site = QLabel()
        grid_pos.addWidget(self.lbl_site, 0, 0)
        self.combo_site = QComboBox()
        self.combo_site.addItems(list(AIRBUS_HELICOPTERS_SITES.keys()))
        self.combo_site.activated.connect(self._on_site_activated)
        grid_pos.addWidget(self.combo_site, 0, 1, 1, 5)

        grid_pos.addWidget(QLabel("Lat:"), 1, 0)
        self.spin_lat = QDoubleSpinBox()
        self.spin_lat.setRange(-90.0, 90.0)
        self.spin_lat.setDecimals(4)
        self.spin_lat.setValue(43.4367)
        self.spin_lat.valueChanged.connect(self._on_pos_spin_changed)
        grid_pos.addWidget(self.spin_lat, 1, 1)

        grid_pos.addWidget(QLabel("Lon:"), 1, 2)
        self.spin_lon = QDoubleSpinBox()
        self.spin_lon.setRange(-180.0, 180.0)
        self.spin_lon.setDecimals(4)
        self.spin_lon.setValue(5.2150)
        self.spin_lon.valueChanged.connect(self._on_pos_spin_changed)
        grid_pos.addWidget(self.spin_lon, 1, 3)

        grid_pos.addWidget(QLabel("Alt (m):"), 1, 4)
        self.spin_alt = QDoubleSpinBox()
        self.spin_alt.setRange(0, 10000)
        self.spin_alt.setValue(30.0)
        self.spin_alt.valueChanged.connect(self._on_pos_spin_changed)
        grid_pos.addWidget(self.spin_alt, 1, 5)

        main_layout.addWidget(self.grp_pos)

    def _on_tare_clicked(self):
        self.telemetry_mgr.calibrate_pitch_roll_tare()
        self.tare_calibrated.emit()

    def _on_reset_tare_clicked(self):
        self.telemetry_mgr.reset_tare()
        self.tare_calibrated.emit()

    def set_constellation_info(self, count: int, name: str):
        self.lbl_sat_count.setText(f"Constellation active : {name} ({count} satellites TLE)")

    def retranslate_ui(self):
        self.grp_sat.setTitle("🛰️ " + t("constellation_label").replace(":", "").strip() + " & Tare Cabine")
        self.lbl_constellation.setText(t("constellation_label"))
        self.btn_update_tle.setText(t("btn_force_tle"))
        self.grp_pos.setTitle(t("site_label").replace(":", "").strip())
        self.lbl_site.setText(t("site_label"))

    def _on_site_activated(self, index: int):
        site_name = self.combo_site.itemText(index)
        coords = AIRBUS_HELICOPTERS_SITES.get(site_name)
        if coords:
            lat, lon, alt = coords
            self.spin_lat.blockSignals(True)
            self.spin_lon.blockSignals(True)
            self.spin_alt.blockSignals(True)
            self.spin_lat.setValue(lat)
            self.spin_lon.setValue(lon)
            self.spin_alt.setValue(alt)
            self.spin_lat.blockSignals(False)
            self.spin_lon.blockSignals(False)
            self.spin_alt.blockSignals(False)
            self.telemetry_mgr.update_manual(lat=lat, lon=lon, alt_m=alt)

    def _on_pos_spin_changed(self):
        idx_custom = self.combo_site.findText("Custom GPS Coordinates")
        if idx_custom >= 0 and self.combo_site.currentIndex() != idx_custom:
            self.combo_site.blockSignals(True)
            self.combo_site.setCurrentIndex(idx_custom)
            self.combo_site.blockSignals(False)

        self.telemetry_mgr.update_manual(
            lat=self.spin_lat.value(),
            lon=self.spin_lon.value(),
            alt_m=self.spin_alt.value()
        )

    def sync_from_state(self, state: AttitudeState):
        if not self.spin_lat.hasFocus():
            self.spin_lat.blockSignals(True)
            self.spin_lat.setValue(state.lat)
            self.spin_lat.blockSignals(False)

        if not self.spin_lon.hasFocus():
            self.spin_lon.blockSignals(True)
            self.spin_lon.setValue(state.lon)
            self.spin_lon.blockSignals(False)

        if not self.spin_alt.hasFocus():
            self.spin_alt.blockSignals(True)
            self.spin_alt.setValue(state.alt_m)
            self.spin_alt.blockSignals(False)

        cur_site = self.combo_site.currentText()
        preset_coords = AIRBUS_HELICOPTERS_SITES.get(cur_site)
        if preset_coords:
            p_lat, p_lon, _ = preset_coords
            if abs(state.lat - p_lat) > 0.002 or abs(state.lon - p_lon) > 0.002:
                live_label = "📱 Smartphone GPS (Live)"
                idx = self.combo_site.findText(live_label)
                if idx < 0:
                    self.combo_site.addItem(live_label)
                    idx = self.combo_site.count() - 1
                self.combo_site.blockSignals(True)
                self.combo_site.setCurrentIndex(idx)
                self.combo_site.blockSignals(False)
