"""
Session Recorder and RF-Attitude Correlator
Correlates flight attitude, satellite geometry, and network performance in real time.
Exports structured CSV, JSON v2 (Consolidated Telemetry), and JSON v1 (Legacy bench.ps1 format).
"""

import os
import csv
import json
import time
import socket
from dataclasses import dataclass, asdict
from typing import Optional
from core.telemetry import AttitudeState
from core.net_engine import LiveNetworkMetric


@dataclass
class CorrelatedSample:
    timestamp: float
    time_iso: str
    # Helicopter Attitude
    heli_lat: float
    heli_lon: float
    heli_alt_m: float
    heli_heading_deg: float
    heli_pitch_deg: float
    heli_roll_deg: float
    # Constellation Visibility & Target Satellite
    visible_sat_count: int
    sat_name: str
    sat_azimuth_deg: float
    sat_elevation_deg: float
    sat_distance_km: float
    sat_rel_azimuth_deg: float
    sat_rel_elevation_deg: float
    antenna_off_boresight_deg: float
    is_masked: bool
    mask_status: str
    # Network Performance
    test_type: str
    throughput_mbps: float
    rtt_ms: float
    jitter_ms: float
    packet_loss_pct: float
    retransmissions: int
    # Full Visible Satellites Array (Topocentric + Body frame + Distance)
    all_visible_satellites: Optional[list[dict]] = None


class SessionRecorder:
    def __init__(self, output_dir: str = None):
        if output_dir is None:
            self.output_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "benches"))
        else:
            self.output_dir = output_dir
        os.makedirs(self.output_dir, exist_ok=True)
        self.samples: list[CorrelatedSample] = []
        self.phase_summaries: list[dict] = []
        self.is_recording = False
        self.session_name = "Session"
        self.start_time: Optional[float] = None
        self.last_iperf_raw_summary: Optional[dict] = None
        self.export_format = "CONSOLIDATED_V2"  # "CONSOLIDATED_V2", "LEGACY_V1", "ALL"

    def start_session(self, session_name: str = "Helicopter_Bench", export_format: str = "CONSOLIDATED_V2"):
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
        """Stores raw iperf3 execution details for Legacy v1 JSON compatibility."""
        self.last_iperf_raw_summary = summary
        self.phase_summaries.append(summary)

    def record_tick(self,
                    att: AttitudeState,
                    sat_info: Optional[dict],
                    net: LiveNetworkMetric,
                    all_sats: Optional[list[dict]] = None):
        if not self.is_recording:
            return

        now = time.time()
        iso = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(now))

        sample = CorrelatedSample(
            timestamp=round(now, 3),
            time_iso=iso,
            heli_lat=round(att.lat, 6),
            heli_lon=round(att.lon, 6),
            heli_alt_m=round(att.alt_m, 1),
            heli_heading_deg=round(att.heading_deg, 2),
            heli_pitch_deg=round(att.pitch_deg, 2),
            heli_roll_deg=round(att.roll_deg, 2),
            visible_sat_count=len(all_sats) if all_sats else (1 if sat_info else 0),
            sat_name=sat_info["name"] if sat_info else "N/A",
            sat_azimuth_deg=sat_info.get("azimuth_deg", 0.0) if sat_info else 0.0,
            sat_elevation_deg=sat_info.get("elevation_deg", 0.0) if sat_info else 0.0,
            sat_distance_km=sat_info.get("distance_km", 0.0) if sat_info else 0.0,
            sat_rel_azimuth_deg=sat_info.get("rel_azimuth_deg", 0.0) if sat_info else 0.0,
            sat_rel_elevation_deg=sat_info.get("rel_elevation_deg", 0.0) if sat_info else 0.0,
            antenna_off_boresight_deg=sat_info.get("off_boresight_deg", 0.0) if sat_info else 0.0,
            is_masked=sat_info.get("is_masked", False) if sat_info else False,
            mask_status=sat_info.get("mask_status", "N/A") if sat_info else "N/A",
            test_type=net.test_type,
            throughput_mbps=round(net.throughput_mbps, 2),
            rtt_ms=round(net.rtt_ms, 2),
            jitter_ms=round(net.jitter_ms, 2),
            packet_loss_pct=round(net.packet_loss_pct, 2),
            retransmissions=net.retransmissions,
            all_visible_satellites=all_sats if all_sats else ([sat_info] if sat_info else [])
        )
        self.samples.append(sample)

    def export_all(self, export_format: str = "CONSOLIDATED_V2") -> str:
        timestamp_str = time.strftime("%Y%m%d_%H%M%S")
        base_name = f"{self.session_name}_{timestamp_str}"
        primary_export_path = ""

        # 1. Export CSV (Always generated when Consolidated or All)
        if export_format in ("CONSOLIDATED_V2", "ALL") and self.samples:
            csv_path = os.path.join(self.output_dir, f"{base_name}.csv")
            # Exclude full list object from tabular CSV row columns
            sample_dict = asdict(self.samples[0])
            fieldnames = [k for k in sample_dict.keys() if k != "all_visible_satellites"]
            with open(csv_path, "w", newline="", encoding="utf-8") as f:
                writer = csv.DictWriter(f, fieldnames=fieldnames, extrasaction='ignore')
                writer.writeheader()
                for s in self.samples:
                    writer.writerow(asdict(s))
            primary_export_path = csv_path

        # 2. Export Consolidated JSON (v2) with full multi-satellite arrays
        if export_format in ("CONSOLIDATED_V2", "ALL"):
            json_v2_path = os.path.join(self.output_dir, f"{base_name}.json")
            data_v2 = {
                "session_name": self.session_name,
                "start_time": self.start_time,
                "sample_count": len(self.samples),
                "samples": [asdict(s) for s in self.samples],
                "antenna_pattern_summary": self.compute_polar_matrix()
            }
            with open(json_v2_path, "w", encoding="utf-8") as f:
                json.dump(data_v2, f, indent=2)
            if not primary_export_path:
                primary_export_path = json_v2_path

        # 3. Export Legacy iperf JSON (v1 bench.ps1 format)
        if export_format in ("LEGACY_V1", "ALL"):
            json_v1_path = os.path.join(self.output_dir, f"{base_name}_Legacy_v1.json")
            date_test_str = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(self.start_time or time.time()))
            computer_name = os.environ.get("COMPUTERNAME", socket.gethostname())

            # Group samples by test phase/type (ignore IDLE background ticks when test phases exist)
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

                # Build 1-second intervals for this phase
                p_intervals = []
                # Group 20 Hz ticks into 1-second interval chunks
                chunk_size = 20  # 20 ticks = 1 second
                for sec_idx, i in enumerate(range(0, len(phase_samples), chunk_size)):
                    chunk = phase_samples[i:i+chunk_size]
                    avg_tp = sum(c.throughput_mbps for c in chunk) / len(chunk)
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
                            "bytes": int(avg_tp * 125000),
                            "bits_per_second": avg_tp * 1e6,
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
                            "bytes": int(avg_tp * 125000),
                            "bits_per_second": avg_tp * 1e6,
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

                avg_phase_tp = (sum(s.throughput_mbps for s in phase_samples) / len(phase_samples)) if phase_samples else 0.0
                avg_phase_loss = (sum(s.packet_loss_pct for s in phase_samples) / len(phase_samples)) if phase_samples else 0.0

                phases_data.append({
                    "PhaseNom": ptype,
                    "Duree_s": len(phase_samples) / 20.0,
                    "DebitMoyen_Mbps": round(avg_phase_tp, 2),
                    "PertesMoyennes_pct": round(avg_phase_loss, 2),
                    "Echantillons": len(phase_samples),
                    "ResultatsIperf": {
                        "intervals": p_intervals,
                        "end": {
                            "sum_sent": {
                                "seconds": len(phase_samples) / 20.0,
                                "bits_per_second": avg_phase_tp * 1e6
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

            primary_cmd = "iperf3.exe -c target (Full Suite 4-Phase)" if len(distinct_types) > 1 else f"iperf3.exe -c target -t {len(self.samples)/20:.0f}"
            if self.last_iperf_raw_summary and "cmd_label" in self.last_iperf_raw_summary:
                primary_cmd = self.last_iperf_raw_summary["cmd_label"]

            avg_total_tp = (sum(s.throughput_mbps for s in self.samples) / len(self.samples)) if self.samples else 0.0

            legacy_data = {
                "DateTest": date_test_str,
                "CommandeLabel": primary_cmd,
                "MachineDeTest": computer_name,
                "NombrePhases": len(phases_data),
                "PhasesExecutees": phases_data,
                "ResultatsIperf": {
                    "start": {
                        "connected": [],
                        "version": "iperf 3.21 (EC135 SatCom Flight Bench)",
                        "system_info": f"CYGWIN_NT-10.0 {computer_name}"
                    },
                    "intervals": all_intervals,
                    "end": {
                        "sum_sent": {
                            "seconds": len(self.samples) / 20.0,
                            "bits_per_second": avg_total_tp * 1e6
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
        """
        Aggregates average throughput and loss per relative azimuth and elevation bin
        to construct a 2D polar antenna performance pattern.
        """
        if not self.samples:
            return {}

        az_step = 360.0 / az_bins
        el_step = 90.0 / el_bins

        grid = {}
        for sample in self.samples:
            if sample.throughput_mbps <= 0 and sample.rtt_ms <= 0:
                continue

            az_idx = int(sample.sat_rel_azimuth_deg // az_step) % az_bins
            el_idx = min(el_bins - 1, max(0, int(sample.sat_rel_elevation_deg // el_step)))
            key = f"Az_{int(az_idx*az_step)}-{int((az_idx+1)*az_step)}_El_{int(el_idx*el_step)}-{int((el_idx+1)*el_step)}"

            if key not in grid:
                grid[key] = {"count": 0, "total_mbps": 0.0, "total_rtt": 0.0, "samples": []}

            grid[key]["count"] += 1
            grid[key]["total_mbps"] += sample.throughput_mbps
            grid[key]["total_rtt"] += max(0.0, sample.rtt_ms)

        summary = {}
        for k, v in grid.items():
            cnt = v["count"]
            summary[k] = {
                "sample_count": cnt,
                "avg_throughput_mbps": round(v["total_mbps"] / cnt, 2) if cnt else 0.0,
                "avg_rtt_ms": round(v["total_rtt"] / cnt, 2) if cnt else 0.0,
            }
        return summary
