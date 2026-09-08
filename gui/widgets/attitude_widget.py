"""
Attitude and Telemetry Control Widget
Provides manual attitude manipulation (Heading, Pitch, Roll), GPS coordinates,
and automated flight pattern profile generator.
Supports dynamic internationalization (EN, FR, JA).
"""

from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QGridLayout, QLabel,
    QSlider, QDoubleSpinBox, QComboBox, QGroupBox, QPushButton
)
from PySide6.QtCore import Qt, Signal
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
    attitude_changed = Signal(float, float, float)

    def __init__(self, telemetry_mgr: TelemetryManager, parent=None):
        super().__init__(parent)
        self.telemetry_mgr = telemetry_mgr
        self._updating_site = False
        self._init_ui()
        self.retranslate_ui()
        register_language_listener(lambda _: self.retranslate_ui())

    def _init_ui(self):
        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(4, 4, 4, 4)
        main_layout.setSpacing(8)

        # 1. Flight / Bench Scenario Selector
        self.grp_scenario = QGroupBox()
        scen_layout = QHBoxLayout(self.grp_scenario)
        self.combo_scenario = QComboBox()
        self.combo_scenario.activated.connect(self._on_scenario_changed)
        scen_layout.addWidget(self.combo_scenario)
        main_layout.addWidget(self.grp_scenario)

        # 2. Attitude Controls (Heading, Pitch, Roll)
        self.grp_att = QGroupBox()
        grid = QGridLayout(self.grp_att)

        # Heading
        self.lbl_hdg = QLabel()
        grid.addWidget(self.lbl_hdg, 0, 0)
        self.slider_hdg = QSlider(Qt.Horizontal)
        self.slider_hdg.setRange(0, 360)
        self.slider_hdg.setValue(0)
        self.slider_hdg.valueChanged.connect(self._on_slider_hdg)
        grid.addWidget(self.slider_hdg, 0, 1)
        self.spin_hdg = QDoubleSpinBox()
        self.spin_hdg.setRange(0, 360)
        self.spin_hdg.setSuffix(" °")
        self.spin_hdg.valueChanged.connect(self._on_spin_hdg)
        grid.addWidget(self.spin_hdg, 0, 2)

        # Pitch
        self.lbl_pitch = QLabel()
        grid.addWidget(self.lbl_pitch, 1, 0)
        self.slider_pitch = QSlider(Qt.Horizontal)
        self.slider_pitch.setRange(-45, 45)
        self.slider_pitch.setValue(0)
        self.slider_pitch.valueChanged.connect(self._on_slider_pitch)
        grid.addWidget(self.slider_pitch, 1, 1)
        self.spin_pitch = QDoubleSpinBox()
        self.spin_pitch.setRange(-45, 45)
        self.spin_pitch.setSuffix(" °")
        self.spin_pitch.valueChanged.connect(self._on_spin_pitch)
        grid.addWidget(self.spin_pitch, 1, 2)

        # Roll
        self.lbl_roll = QLabel()
        grid.addWidget(self.lbl_roll, 2, 0)
        self.slider_roll = QSlider(Qt.Horizontal)
        self.slider_roll.setRange(-60, 60)
        self.slider_roll.setValue(0)
        self.slider_roll.valueChanged.connect(self._on_slider_roll)
        grid.addWidget(self.slider_roll, 2, 1)
        self.spin_roll = QDoubleSpinBox()
        self.spin_roll.setRange(-60, 60)
        self.spin_roll.setSuffix(" °")
        self.spin_roll.valueChanged.connect(self._on_spin_roll)
        grid.addWidget(self.spin_roll, 2, 2)

        # Quick reset button
        self.btn_level = QPushButton()
        self.btn_level.clicked.connect(self._on_level_flight)
        grid.addWidget(self.btn_level, 3, 0, 1, 3)

        main_layout.addWidget(self.grp_att)

        # 3. Position GPS (Airbus Helicopters Sites Presets)
        self.grp_pos = QGroupBox()
        grid_pos = QGridLayout(self.grp_pos)

        # Preset Sites Selector
        self.lbl_site = QLabel()
        grid_pos.addWidget(self.lbl_site, 0, 0)
        self.combo_site = QComboBox()
        self.combo_site.addItems(list(AIRBUS_HELICOPTERS_SITES.keys()))
        self.combo_site.activated.connect(self._on_site_activated)
        grid_pos.addWidget(self.combo_site, 0, 1, 1, 3)
        
        # Coordinates (Lat, Lon, Alt)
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

        grid_pos.addWidget(QLabel("Alt (m):"), 2, 0)
        self.spin_alt = QDoubleSpinBox()
        self.spin_alt.setRange(0, 10000)
        self.spin_alt.setValue(30.0)
        self.spin_alt.valueChanged.connect(self._on_pos_spin_changed)
        grid_pos.addWidget(self.spin_alt, 2, 1)

        main_layout.addWidget(self.grp_pos)

    def retranslate_ui(self):
        self.grp_scenario.setTitle(t("sim_profiles"))
        cur_scen = self.combo_scenario.currentIndex()
        self.combo_scenario.clear()
        self.combo_scenario.addItems([
            t("sim_manual"),
            t("sim_yaw_360"),
            t("sim_pitch_osc"),
            t("sim_bank_turn")
        ])
        if cur_scen >= 0:
            self.combo_scenario.setCurrentIndex(cur_scen)

        self.grp_att.setTitle(t("attitude_group"))
        self.lbl_hdg.setText(t("heading_slider"))
        self.lbl_pitch.setText(t("pitch_slider"))
        self.lbl_roll.setText(t("roll_slider"))
        self.btn_level.setText(t("btn_reset_attitude"))
        self.grp_pos.setTitle(t("site_label"))
        self.lbl_site.setText(t("site_label"))

    def _on_slider_hdg(self, val):
        self.spin_hdg.blockSignals(True)
        self.spin_hdg.setValue(val)
        self.spin_hdg.blockSignals(False)
        self.telemetry_mgr.update_manual(heading=float(val))

    def _on_spin_hdg(self, val):
        self.slider_hdg.blockSignals(True)
        self.slider_hdg.setValue(int(val))
        self.slider_hdg.blockSignals(False)
        self.telemetry_mgr.update_manual(heading=val)

    def _on_slider_pitch(self, val):
        self.spin_pitch.blockSignals(True)
        self.spin_pitch.setValue(val)
        self.spin_pitch.blockSignals(False)
        self.telemetry_mgr.update_manual(pitch=float(val))

    def _on_spin_pitch(self, val):
        self.slider_pitch.blockSignals(True)
        self.slider_pitch.setValue(int(val))
        self.slider_pitch.blockSignals(False)
        self.telemetry_mgr.update_manual(pitch=val)

    def _on_slider_roll(self, val):
        self.spin_roll.blockSignals(True)
        self.spin_roll.setValue(val)
        self.spin_roll.blockSignals(False)
        self.telemetry_mgr.update_manual(roll=float(val))

    def _on_spin_roll(self, val):
        self.slider_roll.blockSignals(True)
        self.slider_roll.setValue(int(val))
        self.slider_roll.blockSignals(False)
        self.telemetry_mgr.update_manual(roll=val)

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

    def _on_level_flight(self):
        self.slider_hdg.setValue(0)
        self.slider_pitch.setValue(0)
        self.slider_roll.setValue(0)

    def _on_scenario_changed(self, idx):
        if idx == 0:
            self.telemetry_mgr.stop_flight_simulation()
        elif idx == 1:
            self.telemetry_mgr.start_flight_simulation("360_YAW_SCAN", speed_factor=1.0)
        elif idx == 2:
            self.telemetry_mgr.start_flight_simulation("PITCH_OSCILLATION", speed_factor=1.0)
        elif idx == 3:
            self.telemetry_mgr.start_flight_simulation("ROLL_BANK_TURN", speed_factor=1.0)

    def sync_from_state(self, state: AttitudeState):
        # Sync Heading if not actively being dragged by mouse
        if not self.slider_hdg.isSliderDown():
            self.slider_hdg.blockSignals(True)
            self.spin_hdg.blockSignals(True)
            self.slider_hdg.setValue(int(state.heading_deg))
            self.spin_hdg.setValue(state.heading_deg)
            self.slider_hdg.blockSignals(False)
            self.spin_hdg.blockSignals(False)

        # Sync Pitch
        if not self.slider_pitch.isSliderDown():
            self.slider_pitch.blockSignals(True)
            self.spin_pitch.blockSignals(True)
            self.slider_pitch.setValue(int(state.pitch_deg))
            self.spin_pitch.setValue(state.pitch_deg)
            self.slider_pitch.blockSignals(False)
            self.spin_pitch.blockSignals(False)

        # Sync Roll
        if not self.slider_roll.isSliderDown():
            self.slider_roll.blockSignals(True)
            self.spin_roll.blockSignals(True)
            self.slider_roll.setValue(int(state.roll_deg))
            self.spin_roll.setValue(state.roll_deg)
            self.slider_roll.blockSignals(False)
            self.spin_roll.blockSignals(False)

        # Sync GPS coordinates if altered externally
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
