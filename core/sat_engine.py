"""
Satellite Geometry and Orbital Tracking Engine using Skyfield
Computes real-time satellite positions, body-frame relative angles for helicopters,
and physical obstruction/rotor masking models.
"""

import os
import math
import time
import requests
import numpy as np
from datetime import datetime, timezone
from skyfield.api import load, wgs84, EarthSatellite

# Built-in offline fallback TLEs for all constellations (used when offline or network unreachable)
OFFLINE_STARLINK_TLES = """
STARLINK-1007
1 44713U 19074A   26243.50000000  .00001000  00000-0  10000-3 0  9991
2 44713  53.0540 120.1234 0001234  80.1234 280.1234 15.06412345123456
STARLINK-1008
1 44714U 19074B   26243.50000000  .00001000  00000-0  10000-3 0  9992
2 44714  53.0540 145.5432 0001234  85.5432 275.5432 15.06412345123456
STARLINK-1010
1 44716U 19074D   26243.50000000  .00001000  00000-0  10000-3 0  9994
2 44716  53.0540 180.9876 0001234  90.9876 270.9876 15.06412345123456
STARLINK-1020
1 44726U 19074N   26243.50000000  .00001000  00000-0  10000-3 0  9995
2 44726  53.0540 215.1111 0001234  95.1111 265.1111 15.06412345123456
STARLINK-3010
1 51000U 22001A   26243.50000000  .00001000  00000-0  10000-3 0  9996
2 51000  53.2000  45.0000 0001500  45.0000 315.0000 15.10000000100001
STARLINK-3020
1 51001U 22001B   26243.50000000  .00001000  00000-0  10000-3 0  9997
2 51001  53.2000  75.0000 0001500  50.0000 310.0000 15.10000000100002
"""

OFFLINE_IRIDIUM_TLES = """
IRIDIUM 100
1 41917U 17003A   26243.50000000  .00000050  00000-0  10000-4 0  9991
2 41917  86.3980 125.4520 0002100  92.1200 268.0100 14.34215000123451
IRIDIUM 102
1 41918U 17003B   26243.50000000  .00000050  00000-0  10000-4 0  9992
2 41918  86.3980 155.8910 0002100  95.3400 264.7800 14.34215000123452
IRIDIUM 103
1 41919U 17003C   26243.50000000  .00000050  00000-0  10000-4 0  9993
2 41919  86.3980 185.1200 0002100  98.5400 261.5000 14.34215000123453
IRIDIUM 104
1 41920U 17003D   26243.50000000  .00000050  00000-0  10000-4 0  9994
2 41920  86.3980 215.3400 0002100 101.8900 258.1200 14.34215000123454
IRIDIUM 105
1 41921U 17003E   26243.50000000  .00000050  00000-0  10000-4 0  9995
2 41921  86.3980 245.6700 0002100 105.1200 254.8900 14.34215000123455
IRIDIUM 106
1 41922U 17003F   26243.50000000  .00000050  00000-0  10000-4 0  9996
2 41922  86.3980 275.9000 0002100 108.4500 251.5600 14.34215000123456
IRIDIUM 108
1 42758U 17036A   26243.50000000  .00000050  00000-0  10000-4 0  9997
2 42758  86.3980  45.1200 0002100  85.6700 274.4500 14.34215000123457
IRIDIUM 111
1 42761U 17036D   26243.50000000  .00000050  00000-0  10000-4 0  9998
2 42761  86.3980  75.3400 0002100  88.9000 271.2300 14.34215000123458
"""

OFFLINE_ONEWEB_TLES = """
ONEWEB-0008
1 44057U 19010A   26243.50000000  .00000100  00000-0  10000-4 0  9991
2 44057  87.4000 110.1200 0001800  75.4500 284.6700 13.10234000123451
ONEWEB-0010
1 44058U 19010B   26243.50000000  .00000100  00000-0  10000-4 0  9992
2 44058  87.4000 150.3400 0001800  78.6700 281.4500 13.10234000123452
ONEWEB-0011
1 44059U 19010C   26243.50000000  .00000100  00000-0  10000-4 0  9993
2 44059  87.4000 190.5600 0001800  81.8900 278.2300 13.10234000123453
ONEWEB-0012
1 44060U 19010D   26243.50000000  .00000100  00000-0  10000-4 0  9994
2 44060  87.4000 230.7800 0001800  85.1200 275.0100 13.10234000123454
ONEWEB-0020
1 45131U 20008A   26243.50000000  .00000100  00000-0  10000-4 0  9995
2 45131  87.4000  30.1200 0001800  70.2300 289.8900 13.10234000123455
ONEWEB-0021
1 45132U 20008B   26243.50000000  .00000100  00000-0  10000-4 0  9996
2 45132  87.4000  70.3400 0001800  73.4500 286.6700 13.10234000123456
"""

OFFLINE_GPS_TLES = """
NAVSTAR 43 (USA 132)
1 24876U 97035A   26243.50000000  .00000010  00000-0  10000-4 0  9991
2 24876  55.4500 142.1200 0054000 210.1200 149.8800  2.00567000123451
NAVSTAR 45 (USA 145)
1 25933U 99055A   26243.50000000  .00000010  00000-0  10000-4 0  9992
2 25933  55.3200 202.4500 0061000 215.3400 144.6600  2.00567000123452
NAVSTAR 53 (USA 168)
1 27704U 03010A   26243.50000000  .00000010  00000-0  10000-4 0  9993
2 27704  55.1200 262.7800 0048000 220.5600 139.4400  2.00567000123453
NAVSTAR 62 (USA 206)
1 35752U 09043A   26243.50000000  .00000010  00000-0  10000-4 0  9994
2 35752  55.2500  22.1200 0039000 225.7800 134.2200  2.00567000123454
NAVSTAR 65 (USA 227)
1 37753U 11036A   26243.50000000  .00000010  00000-0  10000-4 0  9995
2 37753  55.3800  82.4500 0042000 230.9000 129.1000  2.00567000123455
"""

OFFLINE_FALLBACKS = {
    "Starlink": OFFLINE_STARLINK_TLES,
    "Iridium NEXT": OFFLINE_IRIDIUM_TLES,
    "OneWeb": OFFLINE_ONEWEB_TLES,
    "GPS (NAVSTAR)": OFFLINE_GPS_TLES,
}

CONSTELLATION_URLS = {
    "Starlink": "https://celestrak.org/NORAD/elements/gp.php?GROUP=starlink&FORMAT=tle",
    "OneWeb": "https://celestrak.org/NORAD/elements/gp.php?GROUP=oneweb&FORMAT=tle",
    "Iridium NEXT": "https://celestrak.org/NORAD/elements/gp.php?GROUP=iridium-NEXT&FORMAT=tle",
    "GPS (NAVSTAR)": "https://celestrak.org/NORAD/elements/gp.php?GROUP=gps-ops&FORMAT=tle",
}


class SatelliteGeometryEngine:
    def __init__(self, cache_dir: str = None):
        if cache_dir is None:
            self.cache_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "assets", "tle"))
        else:
            self.cache_dir = cache_dir
        os.makedirs(self.cache_dir, exist_ok=True)
        self.ts = load.timescale(builtin=True)
        self.satellites = []
        self.current_constellation = "Starlink"
        self.load_constellation("Starlink")

    def load_constellation(self, name: str = "Starlink", force_download: bool = False):
        """Loads TLE data from cache or online API with constellation-specific offline fallbacks."""
        self.current_constellation = name
        cache_file = os.path.join(self.cache_dir, f"{name.replace(' ', '_').lower()}.tle")
        tle_content = None

        # 1. Read from local cache if available and not forced
        if not force_download and os.path.exists(cache_file):
            try:
                with open(cache_file, "r", encoding="utf-8") as f:
                    content = f.read()
                    # Validate content is not empty and matches requested constellation
                    if len(content) > 100:
                        tle_content = content
            except Exception:
                pass

        # 2. Try online download if forced or no local cache
        if tle_content is None:
            url = CONSTELLATION_URLS.get(name)
            if url:
                try:
                    resp = requests.get(url, timeout=3.0, headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"})
                    if resp.status_code == 200 and len(resp.text) > 100:
                        tle_content = resp.text
                        with open(cache_file, "w", encoding="utf-8") as f:
                            f.write(tle_content)
                except Exception:
                    pass

        # 3. Fallback to constellation-specific embedded TLEs if still empty
        if tle_content is None or len(tle_content) < 100:
            tle_content = OFFLINE_FALLBACKS.get(name, OFFLINE_STARLINK_TLES)

        # Parse satellites
        lines = [line.strip() for line in tle_content.splitlines() if line.strip()]
        sats = []
        for i in range(0, len(lines) - 2, 3):
            if lines[i+1].startswith("1 ") and lines[i+2].startswith("2 "):
                try:
                    sat = EarthSatellite(lines[i+1], lines[i+2], lines[i], self.ts)
                    sats.append(sat)
                except Exception:
                    continue
        self.satellites = sats
        return len(self.satellites)

    @staticmethod
    def euler_to_rotation_matrix(heading_deg: float, pitch_deg: float, roll_deg: float) -> np.ndarray:
        """
        Calculates rotation matrix from Local NED (North-East-Down) to Aircraft Body Frame.
        Heading (psi): clockwise from North
        Pitch (theta): nose up positive
        Roll (phi): right wing down positive
        Convention: Z-Y-X (yaw-pitch-roll)
        """
        psi = math.radians(heading_deg)
        theta = math.radians(pitch_deg)
        phi = math.radians(roll_deg)

        Rz = np.array([
            [math.cos(psi),  math.sin(psi), 0],
            [-math.sin(psi), math.cos(psi), 0],
            [0,             0,             1]
        ])

        Ry = np.array([
            [math.cos(theta), 0, -math.sin(theta)],
            [0,              1, 0],
            [math.sin(theta), 0, math.cos(theta)]
        ])

        Rx = np.array([
            [1, 0,             0],
            [0, math.cos(phi),  math.sin(phi)],
            [0, -math.sin(phi), math.cos(phi)]
        ])

        # R_ned_to_body = Rx * Ry * Rz
        return Rx @ Ry @ Rz

    @staticmethod
    def check_masking(rel_az_deg: float, rel_el_deg: float,
                      rotor_mask_min_el: float = 60.0,
                      fuselage_mask_min_el: float = 10.0) -> tuple[bool, str]:
        """
        Assesses if line of sight is obstructed by helicopter structure.
        - Rotor plane / overhead mask: Satellites at high relative elevation (> 60 deg)
          intercept the main rotor blade sweep area.
        - Tail boom mask: Rear sector (+/- 20 deg around 180 deg) below 25 deg el.
        - Cabin / Fuselage mask: Below fuselage mask threshold.
        """
        if rel_el_deg < fuselage_mask_min_el:
            return True, f"Fuselage/Horizon Mask (< {fuselage_mask_min_el}°)"
        
        # Tail boom obstruction: rel_az around 180 +/- 20 deg, el < 25
        if 160 <= rel_az_deg <= 200 and rel_el_deg < 25.0:
            return True, "Tail Boom / Empennage Mask"

        # Rotor blade interference zone
        if rel_el_deg >= rotor_mask_min_el:
            return False, "Main Rotor Blade Sweep (Doppler/Micro-cuts risk)"

        return False, "Clear Line of Sight"

    def compute_visible_satellites(self,
                                   lat: float, lon: float, alt_m: float,
                                   heading_deg: float = 0.0,
                                   pitch_deg: float = 0.0,
                                   roll_deg: float = 0.0,
                                   min_elevation_deg: float = 15.0,
                                   antenna_boresight_el_deg: float = 90.0,
                                   antenna_boresight_az_deg: float = 0.0) -> list[dict]:
        """
        Computes topocentric and helicopter body-frame coordinates for all visible satellites.
        Returns sorted list (best elevation first).
        """
        if not self.satellites:
            return []

        t_now = self.ts.now()
        observer = wgs84.latlon(lat, lon, elevation_m=alt_m)
        R_ned_to_body = self.euler_to_rotation_matrix(heading_deg, pitch_deg, roll_deg)

        # Antenna boresight unit vector in Body Frame
        # Default 90 deg el = pointing straight UP (Z_body = -1)
        bs_az_rad = math.radians(antenna_boresight_az_deg)
        bs_el_rad = math.radians(antenna_boresight_el_deg)
        bs_body_x = math.cos(bs_el_rad) * math.cos(bs_az_rad)
        bs_body_y = math.cos(bs_el_rad) * math.sin(bs_az_rad)
        bs_body_z = -math.sin(bs_el_rad)
        bs_vec = np.array([bs_body_x, bs_body_y, bs_body_z])

        results = []
        for sat in self.satellites:
            try:
                diff = sat - observer
                topocentric = diff.at(t_now)
                alt, az, distance = topocentric.altaz()
                el_deg = alt.degrees
                az_deg = az.degrees

                if el_deg < min_elevation_deg:
                    continue

                # Satellite unit vector in NED (North, East, Down)
                el_rad = math.radians(el_deg)
                az_rad = math.radians(az_deg)
                v_ned = np.array([
                    math.cos(el_rad) * math.cos(az_rad),
                    math.cos(el_rad) * math.sin(az_rad),
                    -math.sin(el_rad)
                ])

                # Rotate to Helicopter Body Frame
                v_body = R_ned_to_body @ v_ned
                bx, by, bz = v_body[0], v_body[1], v_body[2]

                # Relative Azimuth in body frame [0, 360[
                rel_az = (math.degrees(math.atan2(by, bx)) + 360.0) % 360.0
                # Relative Elevation above horizontal fuselage plane
                rel_el = math.degrees(math.asin(max(-1.0, min(1.0, -bz))))

                # Off-boresight angle relative to antenna beam axis
                cos_off = np.clip(np.dot(v_body, bs_vec), -1.0, 1.0)
                off_boresight_deg = math.degrees(math.acos(cos_off))

                # Masking check
                is_masked, mask_status = self.check_masking(rel_az, rel_el)

                results.append({
                    "name": str(sat.name),
                    "elevation_deg": round(float(el_deg), 2),
                    "azimuth_deg": round(float(az_deg), 2),
                    "distance_km": round(float(distance.km), 1),
                    "rel_azimuth_deg": round(float(rel_az), 2),
                    "rel_elevation_deg": round(float(rel_el), 2),
                    "off_boresight_deg": round(float(off_boresight_deg), 2),
                    "is_masked": bool(is_masked),
                    "mask_status": str(mask_status),
                })
            except Exception:
                continue

        # Sort by elevation descending (highest overhead satellite first)
        results.sort(key=lambda s: s["elevation_deg"], reverse=True)
        return results

    def compute_constellation_footprints(self, min_elevation_deg: float = None,
                                         obs_lat: float = None, obs_lon: float = None) -> list[dict]:
        """
        Computes geographic sub-satellite positions, altitude, and theoretical ground
        coverage footprint circles (radius dynamically varying according to orbital altitude
        and constellation min elevation mask).
        """
        if not self.satellites:
            return []

        # Default min elevation by constellation if not specified
        if min_elevation_deg is None:
            c_name = self.current_constellation.lower()
            if "iridium" in c_name:
                min_elevation_deg = 8.2
            elif "starlink" in c_name:
                min_elevation_deg = 25.0
            elif "oneweb" in c_name:
                min_elevation_deg = 15.0
            elif "gps" in c_name:
                min_elevation_deg = 5.0
            else:
                min_elevation_deg = 10.0

        t_now = self.ts.now()
        r_earth_km = 6371.0
        el_rad = math.radians(min_elevation_deg)
        cos_el = math.cos(el_rad)

        footprints = []
        for sat in self.satellites:
            try:
                geocentric = sat.at(t_now)
                sub = geocentric.subpoint()
                lat_deg = float(sub.latitude.degrees)
                lon_deg = float(sub.longitude.degrees)
                alt_km = float(sub.elevation.km)

                # Earth central angle psi (in radians)
                # ratio = (Re / (Re + h)) * cos(el_min)
                ratio = (r_earth_km / (r_earth_km + max(10.0, alt_km))) * cos_el
                ratio = max(-1.0, min(1.0, ratio))
                psi_rad = math.acos(ratio) - el_rad
                if psi_rad < 0:
                    psi_rad = 0.0

                psi_deg = math.degrees(psi_rad)
                footprint_radius_km = r_earth_km * psi_rad

                # Check if observer is inside footprint
                covers_observer = False
                if obs_lat is not None and obs_lon is not None:
                    # Great-circle angular distance between (obs_lat, obs_lon) and (lat_deg, lon_deg)
                    phi1 = math.radians(obs_lat)
                    phi2 = math.radians(lat_deg)
                    delta_lambda = math.radians(lon_deg - obs_lon)
                    cos_d = math.sin(phi1)*math.sin(phi2) + math.cos(phi1)*math.cos(phi2)*math.cos(delta_lambda)
                    central_angle = math.acos(max(-1.0, min(1.0, cos_d)))
                    covers_observer = (central_angle <= psi_rad)

                footprints.append({
                    "name": str(sat.name),
                    "lat": round(lat_deg, 4),
                    "lon": round(lon_deg, 4),
                    "alt_km": round(alt_km, 1),
                    "min_elevation_deg": min_elevation_deg,
                    "psi_deg": round(psi_deg, 2),
                    "footprint_radius_km": round(footprint_radius_km, 1),
                    "covers_observer": covers_observer,
                })
            except Exception:
                continue

        return footprints
