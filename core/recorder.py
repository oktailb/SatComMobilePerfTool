"""
Session Recorder and RF-Attitude Correlator
Correlates flight attitude, full satellite orbital/ECEF/RF geometry (Primary + Handover Satellites),
and network performance in real time using the unified 78-column schema shared with Android.
Exports structured CSV, JSON v2.2 (Consolidated Telemetry), JSON v1 (Legacy bench.ps1 format),
and automatically packs a level-9 compressed `.tar.gz` archive.
"""

import os
import csv
import json
import time
import socket
import tarfile
from datetime import datetime, timezone
from dataclasses import dataclass, asdict
from typing import Optional
from core.telemetry import AttitudeState
from core.net_engine import LiveNetworkMetric


@dataclass
class CorrelatedSample:
    timestamp_ms: int
    time_iso: str

    # --- Aircraft Position, Velocity & 3D Attitude (24 fields) ---
    heli_lat: float
    heli_lon: float
    heli_alt_m: float
    heli_gps_accuracy_m: float
    heli_ground_speed_kmh: float
    heli_ground_speed_kts: float
    heli_vertical_speed_mps: float
    heli_gps_track_deg: float
    heli_heading_deg: float
    heli_raw_heading_deg: float
    heli_pitch_deg: float
    heli_raw_pitch_deg: float
    heli_roll_deg: float
    heli_raw_roll_deg: float
    heli_crab_angle_deg: float
    heli_signed_drift_deg: float
    heli_total_tilt_deg: float
    heli_yaw_rate_dps: float
    heli_pitch_rate_dps: float
    heli_roll_rate_dps: float
    heli_g_load: float
    tare_heading_offset_deg: float
    tare_pitch_offset_deg: float
    tare_roll_offset_deg: float

    # --- Constellation Summary (4 fields) ---
    constellation: str
    visible_sat_count: int
    unmasked_sat_count: int
    rotor_zone_sat_count: int

    # --- Primary Serving Satellite (#1) Full Geometry, ECEF & RF (25 fields) ---
    sat_name: str
    sat_norad_id: int
    sat_sub_lat: float
    sat_sub_lon: float
    sat_orbital_alt_km: float
    sat_ecef_x_km: float
    sat_ecef_y_km: float
    sat_ecef_z_km: float
    sat_vel_ecef_x_kms: float
    sat_vel_ecef_y_kms: float
    sat_vel_ecef_z_kms: float
    sat_azimuth_deg: float
    sat_elevation_deg: float
    sat_distance_km: float
    sat_central_earth_angle_deg: float
    sat_range_rate_km_s: float
    sat_doppler_shift_hz: float
    sat_propagation_delay_ms: float
    sat_fspl_db: float
    sat_rel_azimuth_deg: float
    sat_rel_elevation_deg: float
    antenna_off_boresight_deg: float
    is_masked: bool
    in_rotor_zone: bool
    mask_status: str

    # --- Secondary Candidate Satellite (#2) for Handover Analysis (7 fields) ---
    sat2_name: str
    sat2_azimuth_deg: float
    sat2_elevation_deg: float
    sat2_distance_km: float
    sat2_rel_azimuth_deg: float
    sat2_rel_elevation_deg: float
    sat2_is_masked: bool

    # --- Tertiary Candidate Satellite (#3) for Handover Analysis (7 fields) ---
    sat3_name: str
    sat3_azimuth_deg: float
    sat3_elevation_deg: float
    sat3_distance_km: float
    sat3_rel_azimuth_deg: float
    sat3_rel_elevation_deg: float
    sat3_is_masked: bool

    # --- Network Benchmark Metrics (11 fields) ---
    test_type: str
    server_host: str
    server_port: int
    target_bw_label: str
    target_bw_kbps: float
    throughput_kbps: float
    throughput_mbps: float
    rtt_ms: float
    jitter_ms: float
    packet_loss_pct: float
    retransmissions: int

    # --- Full Visible Satellites Array (stored in JSON export) ---
    all_visible_satellites: Optional[list[dict]] = None


class SessionRecorder:
    def __init__(self, output_dir: str = None):
        if output_dir is None:
            from core.paths import get_writable_dir
            self.output_dir = get_writable_dir("benches")
        else:
            self.output_dir = output_dir
            os.makedirs(self.output_dir, exist_ok=True)
        self.samples: list[CorrelatedSample] = []
        self.phase_summaries: list[dict] = []
        self.is_recording = False
        self.session_name = "Session"
        self.start_time: Optional[float] = None
        self.last_iperf_raw_summary: Optional[dict] = None
        self.export_format = "ALL"  # "CONSOLIDATED_V2", "LEGACY_V1", "ALL"
        self.last_exported_tar_gz_path: Optional[str] = None
        self.last_raw_bytes: int = 0
        self.last_compressed_bytes: int = 0

    def start_session(self, session_name: str = "Helicopter_Bench", export_format: str = "ALL"):
        self.session_name = session_name
        self.export_format = export_format
        self.samples.clear()
        self.phase_summaries.clear()
        self.start_time = time.time()
        self.is_recording = True

    def stop_session(self, export_format: Optional[str] = None) -> str:
        self.is_recording = False
        if not self.samples:
            return ""
        fmt = export_format or self.export_format
        return self.export_all(fmt)

    def set_last_iperf_summary(self, summary: dict):
        self.last_iperf_raw_summary = summary
        self.phase_summaries.append(summary)

    def record_tick(self,
                    att: AttitudeState,
                    sat_info: Optional[dict],
                    net: LiveNetworkMetric,
                    all_sats: Optional[list[dict]] = None,
                    constellation: str = "Starlink"):
        if not self.is_recording:
            return

        now = time.time()
        now_ms = int(round(now * 1000))
        iso = datetime.fromtimestamp(now, tz=timezone.utc).isoformat()

        sats_list = all_sats if all_sats is not None else ([sat_info] if sat_info else [])
        p = sat_info or (sats_list[0] if sats_list else None)
        s2 = sats_list[1] if len(sats_list) > 1 else None
        s3 = sats_list[2] if len(sats_list) > 2 else None

        unmasked_cnt = sum(1 for s in sats_list if not s.get("is_masked", False))
        rotor_cnt = sum(1 for s in sats_list if s.get("in_rotor_zone", s.get("rel_elevation_deg", 0.0) >= 60.0))

        # Ensure consistent Kbps and Mbps fields
        tp_kbps = round(float(net.throughput_kbps if net.throughput_kbps > 0 else net.throughput_mbps), 2)
        tp_mbps = round(tp_kbps / 1000.0, 4)

        sample = CorrelatedSample(
            timestamp_ms=now_ms,
            time_iso=iso,
            heli_lat=round(att.lat, 6),
            heli_lon=round(att.lon, 6),
            heli_alt_m=round(att.alt_m, 1),
            heli_gps_accuracy_m=round(getattr(att, "gps_accuracy_m", 1.5), 1),
            heli_ground_speed_kmh=round(getattr(att, "ground_speed_kmh", 0.0), 1),
            heli_ground_speed_kts=round(getattr(att, "ground_speed_kts", 0.0), 2),
            heli_vertical_speed_mps=round(getattr(att, "vertical_speed_mps", 0.0), 2),
            heli_gps_track_deg=round(getattr(att, "gps_track_deg", att.heading_deg), 1),
            heli_heading_deg=round(att.heading_deg, 2),
            heli_raw_heading_deg=round(getattr(att, "raw_heading_deg", att.heading_deg), 2),
            heli_pitch_deg=round(att.pitch_deg, 2),
            heli_raw_pitch_deg=round(getattr(att, "raw_pitch_deg", att.pitch_deg), 2),
            heli_roll_deg=round(att.roll_deg, 2),
            heli_raw_roll_deg=round(getattr(att, "raw_roll_deg", att.roll_deg), 2),
            heli_crab_angle_deg=round(getattr(att, "crab_angle_deg", 0.0), 2),
            heli_signed_drift_deg=round(getattr(att, "signed_drift_angle_deg", 0.0), 2),
            heli_total_tilt_deg=round(getattr(att, "total_tilt_deg", 0.0), 2),
            heli_yaw_rate_dps=round(getattr(att, "yaw_rate_dps", 0.0), 2),
            heli_pitch_rate_dps=round(getattr(att, "pitch_rate_dps", 0.0), 2),
            heli_roll_rate_dps=round(getattr(att, "roll_rate_dps", 0.0), 2),
            heli_g_load=round(getattr(att, "g_load_normal", 1.0), 2),
            tare_heading_offset_deg=round(getattr(att, "tare_heading_offset_deg", 0.0), 2),
            tare_pitch_offset_deg=round(getattr(att, "tare_pitch_offset_deg", 0.0), 2),
            tare_roll_offset_deg=round(getattr(att, "tare_roll_offset_deg", 0.0), 2),
            constellation=constellation,
            visible_sat_count=len(sats_list),
            unmasked_sat_count=unmasked_cnt,
            rotor_zone_sat_count=rotor_cnt,
            sat_name=p["name"] if p else "N/A",
            sat_norad_id=int(p.get("norad_id", 0)) if p else 0,
            sat_sub_lat=float(p.get("sub_lat", 0.0)) if p else 0.0,
            sat_sub_lon=float(p.get("sub_lon", 0.0)) if p else 0.0,
            sat_orbital_alt_km=float(p.get("orbital_alt_km", 0.0)) if p else 0.0,
            sat_ecef_x_km=float(p.get("ecef_x_km", 0.0)) if p else 0.0,
            sat_ecef_y_km=float(p.get("ecef_y_km", 0.0)) if p else 0.0,
            sat_ecef_z_km=float(p.get("ecef_z_km", 0.0)) if p else 0.0,
            sat_vel_ecef_x_kms=float(p.get("vel_ecef_x_kms", 0.0)) if p else 0.0,
            sat_vel_ecef_y_kms=float(p.get("vel_ecef_y_kms", 0.0)) if p else 0.0,
            sat_vel_ecef_z_kms=float(p.get("vel_ecef_z_kms", 0.0)) if p else 0.0,
            sat_azimuth_deg=float(p.get("azimuth_deg", 0.0)) if p else 0.0,
            sat_elevation_deg=float(p.get("elevation_deg", 0.0)) if p else 0.0,
            sat_distance_km=float(p.get("distance_km", 0.0)) if p else 0.0,
            sat_central_earth_angle_deg=float(p.get("central_earth_angle_deg", 0.0)) if p else 0.0,
            sat_range_rate_km_s=float(p.get("range_rate_km_s", 0.0)) if p else 0.0,
            sat_doppler_shift_hz=float(p.get("doppler_shift_hz", 0.0)) if p else 0.0,
            sat_propagation_delay_ms=float(p.get("propagation_delay_ms", 0.0)) if p else 0.0,
            sat_fspl_db=float(p.get("fspl_db", 0.0)) if p else 0.0,
            sat_rel_azimuth_deg=float(p.get("rel_azimuth_deg", 0.0)) if p else 0.0,
            sat_rel_elevation_deg=float(p.get("rel_elevation_deg", 0.0)) if p else 0.0,
            antenna_off_boresight_deg=float(p.get("off_boresight_deg", 0.0)) if p else 0.0,
            is_masked=bool(p.get("is_masked", False)) if p else False,
            in_rotor_zone=bool(p.get("in_rotor_zone", p.get("rel_elevation_deg", 0.0) >= 60.0)) if p else False,
            mask_status=str(p.get("mask_status", "N/A")) if p else "N/A",
            sat2_name=s2["name"] if s2 else "N/A",
            sat2_azimuth_deg=float(s2.get("azimuth_deg", 0.0)) if s2 else 0.0,
            sat2_elevation_deg=float(s2.get("elevation_deg", 0.0)) if s2 else 0.0,
            sat2_distance_km=float(s2.get("distance_km", 0.0)) if s2 else 0.0,
            sat2_rel_azimuth_deg=float(s2.get("rel_azimuth_deg", 0.0)) if s2 else 0.0,
            sat2_rel_elevation_deg=float(s2.get("rel_elevation_deg", 0.0)) if s2 else 0.0,
            sat2_is_masked=bool(s2.get("is_masked", False)) if s2 else False,
            sat3_name=s3["name"] if s3 else "N/A",
            sat3_azimuth_deg=float(s3.get("azimuth_deg", 0.0)) if s3 else 0.0,
            sat3_elevation_deg=float(s3.get("elevation_deg", 0.0)) if s3 else 0.0,
            sat3_distance_km=float(s3.get("distance_km", 0.0)) if s3 else 0.0,
            sat3_rel_azimuth_deg=float(s3.get("rel_azimuth_deg", 0.0)) if s3 else 0.0,
            sat3_rel_elevation_deg=float(s3.get("rel_elevation_deg", 0.0)) if s3 else 0.0,
            sat3_is_masked=bool(s3.get("is_masked", False)) if s3 else False,
            test_type=net.test_type,
            server_host=getattr(net, "server_host", "89.187.160.1"),
            server_port=int(getattr(net, "server_port", 5201)),
            target_bw_label=getattr(net, "target_bw_label", "100M"),
            target_bw_kbps=float(getattr(net, "target_bw_kbps", 100000.0)),
            throughput_kbps=tp_kbps,
            throughput_mbps=tp_mbps,
            rtt_ms=round(net.rtt_ms, 2),
            jitter_ms=round(net.jitter_ms, 2),
            packet_loss_pct=round(net.packet_loss_pct, 2),
            retransmissions=net.retransmissions,
            all_visible_satellites=sats_list
        )
        self.samples.append(sample)

    def export_all(self, export_format: str = "ALL") -> str:
        timestamp_str = time.strftime("%Y%m%d_%H%M%S")
        base_name = f"{self.session_name}_{timestamp_str}"
        primary_export_path = ""
        csv_path = None
        json_v2_path = None

        # 1. Export 78-column CSV
        if export_format in ("CONSOLIDATED_V2", "ALL") and self.samples:
            csv_path = os.path.join(self.output_dir, f"{base_name}.csv")
            sample_dict = asdict(self.samples[0])
            fieldnames = [k for k in sample_dict.keys() if k != "all_visible_satellites"]
            with open(csv_path, "w", newline="", encoding="utf-8") as f:
                writer = csv.DictWriter(f, fieldnames=fieldnames, extrasaction='ignore')
                writer.writeheader()
                for s in self.samples:
                    writer.writerow(asdict(s))
            primary_export_path = csv_path

        # 2. Export Consolidated JSON (v2.2-raw-flight schema identical to Android)
        if export_format in ("CONSOLIDATED_V2", "ALL") and self.samples:
            json_v2_path = os.path.join(self.output_dir, f"{base_name}.json")
            sample_dict = asdict(self.samples[0])
            columns_recorded = [k for k in sample_dict.keys() if k != "all_visible_satellites"]
            data_v2 = {
                "schema_version": "2.2-raw-flight",
                "session_name": self.session_name,
                "start_time": self.start_time,
                "start_time_utc": datetime.fromtimestamp(self.start_time or time.time(), tz=timezone.utc).isoformat(),
                "end_time_utc": datetime.now(tz=timezone.utc).isoformat(),
                "sample_count": len(self.samples),
                "columns_recorded": columns_recorded,
                "samples": [asdict(s) for s in self.samples],
                "antenna_pattern_summary": self.compute_polar_matrix()
            }
            with open(json_v2_path, "w", encoding="utf-8") as f:
                json.dump(data_v2, f, indent=2)
            if not primary_export_path:
                primary_export_path = json_v2_path

        # 3. Automatically compress CSV + JSON into a single level-9 `.tar.gz` archive (same as Android)
        if csv_path and json_v2_path and os.path.exists(csv_path) and os.path.exists(json_v2_path):
            tar_gz_path = os.path.join(self.output_dir, f"{base_name}.tar.gz")
            try:
                with tarfile.open(tar_gz_path, "w:gz", compresslevel=9) as tar:
                    tar.add(csv_path, arcname=os.path.basename(csv_path))
                    tar.add(json_v2_path, arcname=os.path.basename(json_v2_path))
                self.last_exported_tar_gz_path = tar_gz_path
                self.last_raw_bytes = os.path.getsize(csv_path) + os.path.getsize(json_v2_path)
                self.last_compressed_bytes = os.path.getsize(tar_gz_path)
                primary_export_path = tar_gz_path
            except Exception:
                pass

        # 4. Export Legacy iperf JSON (v1 bench.ps1 format)
        if export_format in ("LEGACY_V1", "ALL"):
            json_v1_path = os.path.join(self.output_dir, f"{base_name}_Legacy_v1.json")
            date_test_str = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(self.start_time or time.time()))
            computer_name = os.environ.get("COMPUTERNAME", socket.gethostname())

            phases_data = []
            distinct_types = []
            for s in self.samples:
                if s.test_type != "IDLE" and s.test_type not in distinct_types:
                    distinct_types.append(s.test_type)
            if not distinct_types:
                distinct_types = ["IDLE"]

            all_intervals = []
            for phase_idx, ptype in enumerate(distinct_types):
                phase_samples = [s for s in self.samples if s.test_type == ptype]
                if not phase_samples:
                    continue

                p_intervals = []
                chunk_size = 20
                for sec_idx, i in enumerate(range(0, len(phase_samples), chunk_size)):
                    chunk = phase_samples[i:i + chunk_size]
                    avg_kbps = sum(c.throughput_kbps for c in chunk) / len(chunk)
                    avg_rtt = sum(c.rtt_ms for c in chunk) / len(chunk)
                    avg_jit = sum(c.jitter_ms for c in chunk) / len(chunk)
                    avg_loss = sum(c.packet_loss_pct for c in chunk) / len(chunk)
                    retrans = max(c.retransmissions for c in chunk) if chunk else 0

                    interval_obj = {
                        "streams": [{
                            "socket": phase_idx + 1,
                            "start": sec_idx,
                            "end": sec_idx + 1,
                            "seconds": 1.0,
                            "bytes": int(avg_kbps * 125),
                            "bits_per_second": avg_kbps * 1e3,
                            "retransmits": retrans,
                            "rtt": avg_rtt,
                            "jitter_ms": avg_jit,
                            "lost_percent": avg_loss,
                            "omitted": False
                        }],
                        "sum": {
                            "start": sec_idx,
                            "end": sec_idx + 1,
                            "seconds": 1.0,
                            "bytes": int(avg_kbps * 125),
                            "bits_per_second": avg_kbps * 1e3,
                            "retransmits": retrans,
                            "rtt": avg_rtt,
                            "jitter_ms": avg_jit,
                            "lost_percent": avg_loss,
                            "phase": ptype,
                            "omitted": False
                        }
                    }
                    p_intervals.append(interval_obj)
                    all_intervals.append(interval_obj)

                avg_phase_kbps = (sum(s.throughput_kbps for s in phase_samples) / len(phase_samples)) if phase_samples else 0.0
                avg_phase_loss = (sum(s.packet_loss_pct for s in phase_samples) / len(phase_samples)) if phase_samples else 0.0

                phases_data.append({
                    "PhaseNom": ptype,
                    "Duree_s": len(phase_samples) / 20.0,
                    "DebitMoyen_Kbps": round(avg_phase_kbps, 2),
                    "DebitMoyen_Mbps": round(avg_phase_kbps / 1000.0, 3),
                    "PertesMoyennes_pct": round(avg_phase_loss, 2),
                    "Echantillons": len(phase_samples),
                    "ResultatsIperf": {
                        "intervals": p_intervals,
                        "end": {
                            "sum_sent": {
                                "seconds": len(phase_samples) / 20.0,
                                "bits_per_second": avg_phase_kbps * 1e3
                            }
                        }
                    },
                    "TelemetrieSynchrone": {
                        "CapMoyen": round(sum(s.heli_heading_deg for s in phase_samples) / len(phase_samples), 1) if phase_samples else 0.0,
                        "TangageMoyen": round(sum(s.heli_pitch_deg for s in phase_samples) / len(phase_samples), 1) if phase_samples else 0.0,
                        "RoulisMoyen": round(sum(s.heli_roll_deg for s in phase_samples) / len(phase_samples), 1) if phase_samples else 0.0,
                        "SatelliteCible": phase_samples[0].sat_name if phase_samples else "N/A",
                        "GisementRelatifMoyen": round(sum(s.sat_rel_azimuth_deg for s in phase_samples) / len(phase_samples), 1) if phase_samples else 0.0,
                        "TauxMasquageGlobal_pct": round(sum(1 for s in phase_samples if s.is_masked) / len(phase_samples) * 100.0, 1) if phase_samples else 0.0,
                    }
                })

            primary_cmd = "iperf3.exe -c target (AUTO 4-Mode Cycle)" if len(distinct_types) > 1 else f"iperf3.exe -c target -t {len(self.samples)/20:.0f}"
            if self.last_iperf_raw_summary and "cmd_label" in self.last_iperf_raw_summary:
                primary_cmd = self.last_iperf_raw_summary["cmd_label"]

            avg_total_kbps = (sum(s.throughput_kbps for s in self.samples) / len(self.samples)) if self.samples else 0.0

            legacy_data = {
                "DateTest": date_test_str,
                "CommandeLabel": primary_cmd,
                "MachineDeTest": computer_name,
                "NombrePhases": len(phases_data),
                "PhasesExecutees": phases_data,
                "ResultatsIperf": {
                    "start": {
                        "connected": [],
                        "version": "iperf 3.21",
                        "system_info": f"CYGWIN_NT-10.0 {computer_name}"
                    },
                    "intervals": all_intervals,
                    "end": {
                        "sum_sent": {
                            "seconds": len(self.samples) / 20.0,
                            "bits_per_second": avg_total_kbps * 1e3
                        }
                    }
                },
                "TelemetrieSynchrone": {
                    "EchantillonsTotaux": len(self.samples),
                    "SatelliteCible": self.samples[0].sat_name if self.samples else "N/A",
                    "CapMoyen": round(sum(s.heli_heading_deg for s in self.samples) / len(self.samples), 1) if self.samples else 0.0,
                    "GisementRelatifMoyen": round(sum(s.sat_rel_azimuth_deg for s in self.samples) / len(self.samples), 1) if self.samples else 0.0,
                    "TauxMasquageGlobal_pct": round(sum(1 for s in self.samples if s.is_masked) / len(self.samples) * 100.0, 1) if self.samples else 0.0
                }
            }

            with open(json_v1_path, "w", encoding="utf-8") as f:
                json.dump(legacy_data, f, indent=2)

            if not primary_export_path:
                primary_export_path = json_v1_path

        return primary_export_path

    def compute_polar_matrix(self, az_bins: int = 12, el_bins: int = 6) -> dict:
        if not self.samples:
            return {}

        az_step = 360.0 / az_bins
        el_step = 90.0 / el_bins

        grid = {}
        for sample in self.samples:
            if sample.throughput_kbps <= 0 and sample.rtt_ms <= 0:
                continue

            az_idx = int(sample.sat_rel_azimuth_deg // az_step) % az_bins
            el_idx = min(el_bins - 1, max(0, int(sample.sat_rel_elevation_deg // el_step)))
            key = f"Az_{int(az_idx*az_step)}-{int((az_idx+1)*az_step)}_El_{int(el_idx*el_step)}-{int((el_idx+1)*el_step)}"

            if key not in grid:
                grid[key] = {"count": 0, "total_kbps": 0.0, "total_rtt": 0.0}

            grid[key]["count"] += 1
            grid[key]["total_kbps"] += sample.throughput_kbps
            grid[key]["total_rtt"] += max(0.0, sample.rtt_ms)

        summary = {}
        for k, v in grid.items():
            cnt = v["count"]
            avg_kbps = round(v["total_kbps"] / cnt, 2) if cnt else 0.0
            summary[k] = {
                "sample_count": cnt,
                "avg_throughput_kbps": avg_kbps,
                "avg_throughput_mbps": round(avg_kbps / 1000.0, 3),
                "avg_rtt_ms": round(v["total_rtt"] / cnt, 2) if cnt else 0.0,
            }
        return summary
