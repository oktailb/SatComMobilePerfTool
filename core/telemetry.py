"""
Telemetry and Attitude Management for Helicopter Bench
Handles GPS coordinates, Heading, Pitch, Roll and flight scenario generator.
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
    heading_deg: float = 0.0      # 0 to 360 (North = 0)
    pitch_deg: float = 0.0        # -45 to +45 (Nose Up > 0)
    roll_deg: float = 0.0         # -60 to +60 (Right Down > 0)
    antenna_boresight_el: float = 90.0  # Top mounted antenna (pointing UP)
    antenna_boresight_az: float = 0.0


class TelemetryManager:
    """Manages attitude state, manual overrides, and simulated flight patterns."""

    def __init__(self):
        self.state = AttitudeState()
        self._lock = threading.RLock()
        self._listeners: list[Callable[[AttitudeState], None]] = []

        # Scenario generation
        self._sim_thread: Optional[threading.Thread] = None
        self._sim_running = False
        self._sim_mode = "MANUAL"  # MANUAL, 360_YAW_SCAN, PITCH_OSCILLATION, ROLL_BANK_TURN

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
                heading_deg=self.state.heading_deg,
                pitch_deg=self.state.pitch_deg,
                roll_deg=self.state.roll_deg,
                antenna_boresight_el=self.state.antenna_boresight_el,
                antenna_boresight_az=self.state.antenna_boresight_az,
            )

    def update_manual(self,
                      heading: Optional[float] = None,
                      pitch: Optional[float] = None,
                      roll: Optional[float] = None,
                      lat: Optional[float] = None,
                      lon: Optional[float] = None,
                      alt_m: Optional[float] = None):
        with self._lock:
            self.state.timestamp = time.time()
            if heading is not None:
                self.state.heading_deg = (heading + 360.0) % 360.0
            if pitch is not None:
                self.state.pitch_deg = max(-45.0, min(45.0, pitch))
            if roll is not None:
                self.state.roll_deg = max(-60.0, min(60.0, roll))
            if lat is not None:
                self.state.lat = lat
            if lon is not None:
                self.state.lon = lon
            if alt_m is not None:
                self.state.alt_m = alt_m

            snapshot = AttitudeState(
                timestamp=self.state.timestamp,
                lat=self.state.lat,
                lon=self.state.lon,
                alt_m=self.state.alt_m,
                heading_deg=self.state.heading_deg,
                pitch_deg=self.state.pitch_deg,
                roll_deg=self.state.roll_deg,
                antenna_boresight_el=self.state.antenna_boresight_el,
                antenna_boresight_az=self.state.antenna_boresight_az,
            )

        self._notify_listeners(snapshot)

    def start_flight_simulation(self, mode: str = "360_YAW_SCAN", speed_factor: float = 1.0):
        """Starts automated attitude pattern simulation (e.g. 360 turn bench test)."""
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
                # Rotates 360 degrees in 60s / speed
                rate = 6.0 * speed  # 6 deg/sec -> 60s for full circle
                new_hdg = (start_heading + dt * rate) % 360.0
                self.update_manual(heading=new_hdg, pitch=0.0, roll=0.0)

            elif mode == "PITCH_OSCILLATION":
                # Sine wave pitch between -20 and +20 deg
                freq = 0.1 * speed
                new_pitch = 20.0 * math.sin(2 * math.pi * freq * dt)
                self.update_manual(pitch=new_pitch, roll=0.0)

            elif mode == "ROLL_BANK_TURN":
                # Coordinated bank turn: 30 deg bank with heading rate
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
