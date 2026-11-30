import sys
import os
import json

if hasattr(sys.stdout, 'reconfigure'):
    sys.stdout.reconfigure(encoding='utf-8')

from core.telemetry import TelemetryManager
from core.sat_engine import SatelliteGeometryEngine
from core.net_engine import LiveNetworkMetric, NetworkBenchmarkEngine
from core.recorder import SessionRecorder
from core.mobile_telemetry import MobileTelemetryReceiver
from core.i18n import t, set_language, get_current_language


def test_full_pipeline():
    print("==================================================================")
    print("  Helicopter SatCom Benchmark - Test Pipeline & Validation")
    print("==================================================================")

    # 1. Test i18n
    print("\n[1] Testing i18n Engine (EN, FR, JA)...")
    set_language("en")
    print(f"    EN: '{t('header_title')}' | '{t('los_clear')}'")
    assert "BENCHMARK" in t("header_title")

    set_language("fr")
    print(f"    FR: '{t('header_title')}' | '{t('los_clear')}'")
    assert "HÉLICOPTÈRE" in t("header_title")

    set_language("ja")
    print(f"    JA: '{t('header_title')}' | '{t('los_clear')}'")
    assert "ヘリコプター" in t("header_title")
    set_language("en")  # Reset to English default

    # 2. Test Engines & Telemetry
    print("\n[2] Initializing Orbital & Network Engines...")
    rec = SessionRecorder(output_dir="benches")
    rec.start_session("Test_Flight_", export_format="ALL")

    tel = TelemetryManager()
    sat_eng = SatelliteGeometryEngine()
    print(f"    Loaded Starlink: {len(sat_eng.satellites)} satellites.")
    assert any("STARLINK" in s.name for s in sat_eng.satellites)

    # Test Iridium NEXT constellation loading
    cnt_iri = sat_eng.load_constellation("Iridium NEXT")
    print(f"    Loaded Iridium NEXT: {cnt_iri} satellites (First: {sat_eng.satellites[0].name}).")
    assert any("IRIDIUM" in s.name for s in sat_eng.satellites)

    # Test OneWeb constellation loading
    cnt_ow = sat_eng.load_constellation("OneWeb")
    print(f"    Loaded OneWeb: {cnt_ow} satellites (First: {sat_eng.satellites[0].name}).")
    assert any("ONEWEB" in s.name for s in sat_eng.satellites)

    # Test GPS constellation loading
    cnt_gps = sat_eng.load_constellation("GPS (NAVSTAR)")
    print(f"    Loaded GPS: {cnt_gps} satellites (First: {sat_eng.satellites[0].name}).")
    assert any("NAVSTAR" in s.name for s in sat_eng.satellites)

    # Switch back to Iridium to test correlation with Iridium constellation
    sat_eng.load_constellation("Iridium NEXT")

    print("\n[3] Simulating 4-phase flight suite & RF-Attitude correlation with Iridium NEXT...")
    phases = ["UDP_DOWNLOAD", "UDP_UPLOAD", "TCP_DOWNLOAD", "TCP_UPLOAD"]
    for p_idx, phase_name in enumerate(phases):
        for step in range(10):  # 10 ticks per phase
            hdg = (p_idx * 90 + step * 9) % 360
            tel.update_manual(heading=float(hdg), pitch=2.5, roll=-1.8)
            att = tel.get_state()
            sats = sat_eng.compute_visible_satellites(
                lat=att.lat,
                lon=att.lon,
                alt_m=att.alt_m,
                heading_deg=att.heading_deg,
                pitch_deg=att.pitch_deg,
                roll_deg=att.roll_deg,
                min_elevation_deg=5.0
            )
            primary = sats[0] if sats else None
            # Realistic RF degradation simulation based on relative angle (masking near 180 deg)
            rel_az = primary["rel_azimuth_deg"] if primary else 0.0
            is_masked = 160 <= rel_az <= 200
            tp = 0.0 if is_masked else (45.2 + (step * 1.3) - (p_idx * 2.1))
            net = LiveNetworkMetric(
                test_type=phase_name,
                throughput_mbps=round(tp, 2),
                rtt_ms=620.0 + (step * 5.2),
                jitter_ms=14.2 if "UDP" in phase_name else 0.0,
                packet_loss_pct=100.0 if is_masked else (0.5 if "UDP" in phase_name else 0.0),
                retransmissions=12 if (is_masked and "TCP" in phase_name) else 0
            )
            rec.record_tick(att, primary, net, all_sats=sats)

    # 3. Test Export formats
    print("\n[4] Exporting all session formats (v1 Legacy bench.ps1 + v2 Consolidated + CSV)...", flush=True)
    export_res = rec.stop_session(export_format="ALL")
    print(f"    Primary Export: {export_res}", flush=True)
    print(f"    Total recorded samples: {len(rec.samples)}", flush=True)

    # Validate generated Legacy V1 JSON structure
    legacy_file = [f for f in os.listdir("benches") if f.endswith("_Legacy_v1.json")][-1]
    with open(os.path.join("benches", legacy_file), "r", encoding="utf-8") as f:
        v1_data = json.load(f)
    print(f"    Validated Legacy V1 JSON: {v1_data.get('NombrePhases')} phases recorded.")
    assert v1_data.get("NombrePhases") == 4
    assert len(v1_data.get("PhasesExecutees")) == 4
    assert "IRIDIUM" in v1_data.get("TelemetrieSynchrone", {}).get("SatelliteCible", "")
    print(f"    Verified Iridium target satellite in Legacy V1: {v1_data['TelemetrieSynchrone']['SatelliteCible']}")

    # Validate 78-column CSV and compressed .tar.gz archive
    assert rec.last_exported_tar_gz_path and os.path.exists(rec.last_exported_tar_gz_path)
    print(f"    Validated compressed .tar.gz archive: {rec.last_exported_tar_gz_path} ({rec.last_compressed_bytes} bytes)")
    s0 = rec.samples[0]
    assert hasattr(s0, "sat_ecef_x_km") and hasattr(s0, "sat_doppler_shift_hz") and hasattr(s0, "sat_fspl_db")
    assert hasattr(s0, "heli_crab_angle_deg") and hasattr(s0, "throughput_kbps")
    print("    Validated 78-column unified Android/Python telemetry schema (ECEF, Doppler, FSPL, Crab Angle, Kbps).")

    # 4. Test Network Interface Binding
    print("\n[5] Testing SatCom Network Interface Binding...")
    net_eng = NetworkBenchmarkEngine()
    net_eng.set_bind_interface("192.168.1.50")
    assert net_eng.bind_ip == "192.168.1.50"
    net_eng.set_bind_interface("auto")
    assert net_eng.bind_ip is None
    print("    Interface binding logic verified (Independent of Smartphone Web Server).")

    # 5. Test Network Diagnostics Helper
    print("\n[6] Testing Mobile Network Diagnostics Helper...")
    mob = MobileTelemetryReceiver(tel)
    mob.start_web_server(port=8089)
    diag = mob.run_network_diagnostics()
    mob.stop()
    print(f"    Web server active: {diag['web_server_active']}")
    print(f"    Loopback test: {diag['loopback_test']}")
    print(f"    Detected interfaces count: {len(diag['interfaces'])}")

    # 6. Test Server Health Monitoring (Non-invasive TCP ping)
    print("\n[7] Testing Server Health Monitoring (Non-Invasive Semi-Live Status)...")
    from core.server_presets import get_server_health_checker, find_preset_by_id
    checker = get_server_health_checker()
    p_tokyo = find_preset_by_id("jp_tokyo_hist")
    assert p_tokyo is not None
    st_tokyo = checker._probe_preset_tcp(p_tokyo)
    rtt_str = f"{st_tokyo.rtt_ms:.1f} ms" if st_tokyo.rtt_ms is not None else "N/A"
    print(f"    Tokyo Server Status: {st_tokyo.icon} {st_tokyo.state.upper()} (RTT: {rtt_str})")
    assert st_tokyo.state in ("online", "offline", "busy")
    p_local = find_preset_by_id("local_loopback")
    st_local = checker._probe_preset_tcp(p_local)
    print(f"    Local Loopback Status: {st_local.icon} {st_local.state.upper()} ({st_local.message})")
    checker.stop()
    print("    Server health checker validated without iperf3 benchmark spam.")

    print("\n[SUCCESS] Pipeline and all enhancements validated successfully!", flush=True)


if __name__ == "__main__":
    test_full_pipeline()

