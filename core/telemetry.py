"""
Telemetry and Attitude Management for Helicopter Bench
Handles GPS coordinates, ground velocity vector, 3D attitude (Heading, Pitch, Roll),
raw vs tared sensor angles, angular rates, normal G-load, crab angle, and mounting Tare.
"""

import time
import math
import threading
from dataclasses import dataclass, field
from typing import Callable, Optional


@dataclass
class AttitudeState:
    timestamp: float = field(default_factory=time.time)
    lat: float = 43.4367          # Default: Marignane (Airbus Helicopters HQ)
    lon: float = 5.2150
    alt_m: float = 30.0
    gps_accuracy_m: float = 1.5

    # Ground velocity vector
    ground_speed_kmh: float = 0.0
    vertical_speed_mps: float = 0.0
    gps_track_deg: float = 0.0

    # Calibrated attitude (after cockpit mounting Tare)
    heading_deg: float = 0.0      # 0 to 360 (North = 0)
    pitch_deg: float = 0.0        # -90 to +90 (Nose Up > 0)
    roll_deg: float = 0.0         # -180 to +180 (Right Down > 0)

    # Raw sensor attitude (before Tare)
    raw_heading_deg: float = 0.0
    raw_pitch_deg: float = 0.0
    raw_roll_deg: float = 0.0

    # Applied Tare offsets
    tare_heading_offset_deg: float = 0.0
    tare_pitch_offset_deg: float = 0.0
    tare_roll_offset_deg: float = 0.0

    # Angular rates (deg/s) & normal load factor (G)
    yaw_rate_dps: float = 0.0
    pitch_rate_dps: float = 0.0
    roll_rate_dps: float = 0.0
    g_load_normal: float = 1.0

    # Antenna boresight in helicopter body frame
    antenna_boresight_el: float = 90.0  # Top mounted antenna (pointing UP)
    antenna_boresight_az: float = 0.0

    @property
    def ground_speed_kts(self) -> float:
        return self.ground_speed_kmh / 1.852

    @property
    def crab_angle_deg(self) -> float:
        diff = abs(self.heading_deg - self.gps_track_deg) % 360.0
        return 360.0 - diff if diff > 180.0 else diff

    @property
    def signed_drift_angle_deg(self) -> float:
        return (self.gps_track_deg - self.heading_deg + 540.0) % 360.0 - 180.0

    @property
    def total_tilt_deg(self) -> float:
        p_rad = math.radians(self.pitch_deg)
        r_rad = math.radians(self.roll_deg)
        cos_tilt = max(-1.0, min(1.0, math.cos(p_rad) * math.cos(r_rad)))
        return math.degrees(math.acos(cos_tilt))


class TelemetryManager:
    """Manages attitude state, cockpit tare calibration, and kinematic derivatives."""

    def __init__(self):
        self.state = AttitudeState()
        self._lock = threading.RLock()
        self._listeners: list[Callable[[AttitudeState], None]] = []

        # Tare offsets
        self._tare_heading_offset = 0.0
        self._tare_pitch_offset = 0.0
        self._tare_roll_offset = 0.0

        # Scenario generation (kept for legacy CLI/test compatibility)
        self._sim_thread: Optional[threading.Thread] = None
        self._sim_running = False
        self._sim_mode = "MANUAL"

    def register_listener(self, callback: Callable[[AttitudeState], None]):
        with self._lock:
            self._listeners.append(callback)

    def get_state(self) -> AttitudeState:
        with self._lock:
            return AttitudeState(
                timestamp=self.state.timestamp,
                lat=self.state.lat,
                lon=self.state.lon,
                alt_m=self.state.alt_m,
                gps_accuracy_m=self.state.gps_accuracy_m,
                ground_speed_kmh=self.state.ground_speed_kmh,
                vertical_speed_mps=self.state.vertical_speed_mps,
                gps_track_deg=self.state.gps_track_deg,
                heading_deg=self.state.heading_deg,
                pitch_deg=self.state.pitch_deg,
                roll_deg=self.state.roll_deg,
                raw_heading_deg=self.state.raw_heading_deg,
                raw_pitch_deg=self.state.raw_pitch_deg,
                raw_roll_deg=self.state.raw_roll_deg,
                tare_heading_offset_deg=self.state.tare_heading_offset_deg,
                tare_pitch_offset_deg=self.state.tare_pitch_offset_deg,
                tare_roll_offset_deg=self.state.tare_roll_offset_deg,
                yaw_rate_dps=self.state.yaw_rate_dps,
                pitch_rate_dps=self.state.pitch_rate_dps,
                roll_rate_dps=self.state.roll_rate_dps,
                g_load_normal=self.state.g_load_normal,
                antenna_boresight_el=self.state.antenna_boresight_el,
                antenna_boresight_az=self.state.antenna_boresight_az,
            )

    def calibrate_pitch_roll_tare(self):
        """Calibrates Pitch & Roll to 0.0° for the sensor's physical mounting angle."""
        with self._lock:
            self._tare_pitch_offset = self.state.raw_pitch_deg
            self._tare_roll_offset = self.state.raw_roll_deg
            self.state.tare_pitch_offset_deg = round(self._tare_pitch_offset, 2)
            self.state.tare_roll_offset_deg = round(self._tare_roll_offset, 2)
            self.state.pitch_deg = 0.0
            self.state.roll_deg = 0.0
            snapshot = self.get_state()
        self._notify_listeners(snapshot)

    def reset_tare(self):
        """Resets cockpit mounting tare offsets back to 0.0°."""
        with self._lock:
            self._tare_heading_offset = 0.0
            self._tare_pitch_offset = 0.0
            self._tare_roll_offset = 0.0
            self.state.tare_heading_offset_deg = 0.0
            self.state.tare_pitch_offset_deg = 0.0
            self.state.tare_roll_offset_deg = 0.0
            self.state.heading_deg = self.state.raw_heading_deg
            self.state.pitch_deg = self.state.raw_pitch_deg
            self.state.roll_deg = self.state.raw_roll_deg
            snapshot = self.get_state()
        self._notify_listeners(snapshot)

    def update_manual(self,
                      heading: Optional[float] = None,
                      pitch: Optional[float] = None,
                      roll: Optional[float] = None,
                      lat: Optional[float] = None,
                      lon: Optional[float] = None,
                      alt_m: Optional[float] = None,
                      ground_speed_kmh: Optional[float] = None,
                      vertical_speed_mps: Optional[float] = None,
                      gps_track_deg: Optional[float] = None,
                      gps_accuracy_m: Optional[float] = None,
                      raw_heading: Optional[float] = None,
                      raw_pitch: Optional[float] = None,
                      raw_roll: Optional[float] = None,
                      tare_heading_offset: Optional[float] = None,
                      tare_pitch_offset: Optional[float] = None,
                      tare_roll_offset: Optional[float] = None,
                      yaw_rate_dps: Optional[float] = None,
                      pitch_rate_dps: Optional[float] = None,
                      roll_rate_dps: Optional[float] = None,
                      g_load_normal: Optional[float] = None):
        with self._lock:
            now = time.time()
            dt = max(0.02, now - self.state.timestamp)
            prev_hdg = self.state.heading_deg
            prev_pitch = self.state.pitch_deg
            prev_roll = self.state.roll_deg
            prev_lat = self.state.lat
            prev_lon = self.state.lon
            prev_alt = self.state.alt_m

            self.state.timestamp = now

            if heading is not None:
                self.state.heading_deg = (heading + 360.0) % 360.0
                if raw_heading is None:
                    self.state.raw_heading_deg = (self.state.heading_deg + self._tare_heading_offset) % 360.0
            if pitch is not None:
                self.state.pitch_deg = max(-85.0, min(85.0, pitch))
                if raw_pitch is None:
                    self.state.raw_pitch_deg = self.state.pitch_deg + self._tare_pitch_offset
            if roll is not None:
                self.state.roll_deg = max(-180.0, min(180.0, roll))
                if raw_roll is None:
                    self.state.raw_roll_deg = self.state.roll_deg + self._tare_roll_offset

            if raw_heading is not None:
                self.state.raw_heading_deg = (raw_heading + 360.0) % 360.0
            if raw_pitch is not None:
                self.state.raw_pitch_deg = raw_pitch
            if raw_roll is not None:
                self.state.raw_roll_deg = raw_roll

            if tare_heading_offset is not None:
                self._tare_heading_offset = tare_heading_offset
                self.state.tare_heading_offset_deg = tare_heading_offset
            if tare_pitch_offset is not None:
                self._tare_pitch_offset = tare_pitch_offset
                self.state.tare_pitch_offset_deg = tare_pitch_offset
            if tare_roll_offset is not None:
                self._tare_roll_offset = tare_roll_offset
                self.state.tare_roll_offset_deg = tare_roll_offset

            if lat is not None:
                self.state.lat = lat
            if lon is not None:
                self.state.lon = lon
            if alt_m is not None:
                self.state.alt_m = alt_m
            if gps_accuracy_m is not None:
                self.state.gps_accuracy_m = gps_accuracy_m

            # Compute or set ground velocity & GPS track
            if ground_speed_kmh is not None:
                self.state.ground_speed_kmh = max(0.0, ground_speed_kmh)
            elif (lat is not None or lon is not None) and dt < 5.0:
                dlat_m = (self.state.lat - prev_lat) * 111320.0
                dlon_m = (self.state.lon - prev_lon) * 111320.0 * math.cos(math.radians(self.state.lat))
                dist_m = math.hypot(dlat_m, dlon_m)
                if dist_m > 0.2:
                    self.state.ground_speed_kmh = round((dist_m / dt) * 3.6, 1)
                    if gps_track_deg is None:
                        self.state.gps_track_deg = round((math.degrees(math.atan2(dlon_m, dlat_m)) + 360.0) % 360.0, 1)

            if gps_track_deg is not None:
                self.state.gps_track_deg = (gps_track_deg + 360.0) % 360.0
            elif self.state.ground_speed_kmh < 1.0:
                self.state.gps_track_deg = self.state.heading_deg

            if vertical_speed_mps is not None:
                self.state.vertical_speed_mps = vertical_speed_mps
            elif alt_m is not None and dt < 5.0:
                self.state.vertical_speed_mps = round((self.state.alt_m - prev_alt) / dt, 2)

            # Compute or set angular rates
            if yaw_rate_dps is not None:
                self.state.yaw_rate_dps = yaw_rate_dps
            elif heading is not None and dt < 2.0:
                d_hdg = (self.state.heading_deg - prev_hdg + 540.0) % 360.0 - 180.0
                self.state.yaw_rate_dps = round(d_hdg / dt, 2)

            if pitch_rate_dps is not None:
                self.state.pitch_rate_dps = pitch_rate_dps
            elif pitch is not None and dt < 2.0:
                self.state.pitch_rate_dps = round((self.state.pitch_deg - prev_pitch) / dt, 2)

            if roll_rate_dps is not None:
                self.state.roll_rate_dps = roll_rate_dps
            elif roll is not None and dt < 2.0:
                self.state.roll_rate_dps = round((self.state.roll_deg - prev_roll) / dt, 2)

            if g_load_normal is not None:
                self.state.g_load_normal = g_load_normal
            else:
                # Coordinated bank turn G-load approximation: 1 / cos(roll)
                cos_r = max(0.5, abs(math.cos(math.radians(self.state.roll_deg))))
                self.state.g_load_normal = round(1.0 / cos_r, 2)

            snapshot = self.get_state()

        self._notify_listeners(snapshot)

    def start_flight_simulation(self, mode: str = "360_YAW_SCAN", speed_factor: float = 1.0):
        self.stop_flight_simulation()
        self._sim_mode = mode
        self._sim_running = True
        self._sim_thread = threading.Thread(
            target=self._run_simulation_loop,
            args=(mode, speed_factor),
            daemon=True
        )
        self._sim_thread.start()

    def stop_flight_simulation(self):
        self._sim_running = False
        if self._sim_thread and self._sim_thread.is_alive():
            self._sim_thread.join(timeout=0.5)
        self._sim_thread = None

    def _run_simulation_loop(self, mode: str, speed: float):
        t0 = time.time()
        start_heading = self.state.heading_deg

        while self._sim_running:
            dt = time.time() - t0
            if mode == "360_YAW_SCAN":
                rate = 6.0 * speed
                new_hdg = (start_heading + dt * rate) % 360.0
                self.update_manual(heading=new_hdg, pitch=0.0, roll=0.0)
            elif mode == "PITCH_OSCILLATION":
                freq = 0.1 * speed
                new_pitch = 20.0 * math.sin(2 * math.pi * freq * dt)
                self.update_manual(pitch=new_pitch, roll=0.0)
            elif mode == "ROLL_BANK_TURN":
                bank_angle = 25.0 * math.sin(2 * math.pi * 0.05 * speed * dt)
                rate = (bank_angle / 30.0) * 10.0 * speed
                new_hdg = (self.state.heading_deg + rate * 0.1) % 360.0
                self.update_manual(heading=new_hdg, pitch=2.0, roll=bank_angle)
            time.sleep(0.1)

    def _notify_listeners(self, snapshot: AttitudeState):
        for listener in self._listeners:
            try:
                listener(snapshot)
            except Exception:
                pass
