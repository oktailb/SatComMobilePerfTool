"""
Helicopter SatCom Benchmark & Orientation Qualifier
Entry point for the application (GUI mode or headless CLI mode).
"""

import sys
import argparse
from PySide6.QtWidgets import QApplication
from gui.app_window import HelicopterSatComBenchWindow
from core.sat_engine import SatelliteGeometryEngine
from core.net_engine import NetworkBenchmarkEngine


def run_cli_mode(args):
    print("==================================================================")
    print("  Helicopter SatCom Benchmark - Headless CLI Mode")
    print("==================================================================")
    
    sat_engine = SatelliteGeometryEngine()
    print(f"[*] Loaded {len(sat_engine.satellites)} satellites ({sat_engine.current_constellation})")
    
    sats = sat_engine.compute_visible_satellites(
        lat=args.lat,
        lon=args.lon,
        alt_m=args.alt,
        heading_deg=args.heading,
        pitch_deg=args.pitch,
        roll_deg=args.roll
    )
    
    print(f"\n[+] Top Satellites in View (Heading: {args.heading}°, Pitch: {args.pitch}°, Roll: {args.roll}°):")
    for s in sats[:5]:
        mask_flag = "[MASKED]" if s["is_masked"] else ("[ROTOR]" if s["elevation_deg"] >= 60 else "[CLEAR]")
        print(f"  - {s['name']:<16} El: {s['elevation_deg']:>5.1f}° | Az: {s['azimuth_deg']:>5.1f}° | Rel Az: {s['rel_azimuth_deg']:>5.1f}° {mask_flag}")

    if args.run_iperf:
        print(f"\n[*] Running iperf3 benchmark to {args.server} ({args.duration}s)...")
        net = NetworkBenchmarkEngine()
        if args.bind_ip:
            net.set_bind_interface(args.bind_ip)
            print(f"[*] Bound to network adapter IP: {args.bind_ip}")
        
        def on_done(summary):
            print("\n[+] Benchmark finished:")
            print(summary["raw_output"])

        net.start_iperf_test(
            server=args.server,
            protocol=args.proto,
            direction=args.dir,
            duration=args.duration,
            on_complete=on_done
        )
        if net._iperf_thread:
            net._iperf_thread.join()


def main():
    parser = argparse.ArgumentParser(description="Helicopter SatCom Benchmark & Qualification Suite")
    parser.add_argument("--cli", action="store_true", help="Run in headless CLI mode instead of GUI")
    parser.add_argument("--server", type=str, default="89.187.160.1", help="iperf3 server IP")
    parser.add_argument("--bind-ip", type=str, default=None, help="Specific local network adapter IP to bind for SatCom ping & iperf3 tests")
    parser.add_argument("--duration", type=int, default=10, help="Test duration in seconds")
    parser.add_argument("--proto", type=str, default="TCP", choices=["TCP", "UDP"], help="Protocol")
    parser.add_argument("--dir", type=str, default="UPLOAD", choices=["UPLOAD", "DOWNLOAD"], help="Direction")
    parser.add_argument("--run-iperf", action="store_true", help="Execute iperf3 test in CLI mode")
    parser.add_argument("--site", type=str, default=None, help="Airbus Helicopters Site (marignane, kobe, donauworth, grand_prairie, albacete, oxford, toulouse)")
    parser.add_argument("--lat", type=float, default=43.4367, help="Observer latitude (default: Marignane)")
    parser.add_argument("--lon", type=float, default=5.2150, help="Observer longitude (default: Marignane)")
    parser.add_argument("--alt", type=float, default=30.0, help="Observer altitude (m) (default: Marignane)")
    parser.add_argument("--heading", type=float, default=0.0, help="Helicopter Heading (deg)")
    parser.add_argument("--pitch", type=float, default=0.0, help="Helicopter Pitch (deg)")
    parser.add_argument("--roll", type=float, default=0.0, help="Helicopter Roll (deg)")
    
    parsed_args, unknown = parser.parse_known_args()

    if parsed_args.site:
        s = parsed_args.site.lower()
        sites_map = {
            "marignane": (43.4367, 5.2150, 30.0),
            "kobe": (34.6328, 135.2289, 10.0),
            "donauworth": (48.7118, 10.7767, 400.0),
            "donauwörth": (48.7118, 10.7767, 400.0),
            "grand_prairie": (32.7001, -97.0475, 155.0),
            "albacete": (38.9486, -1.8636, 700.0),
            "oxford": (51.8368, -1.3200, 85.0),
            "toulouse": (43.6047, 1.4442, 250.0),
        }
        if s in sites_map:
            parsed_args.lat, parsed_args.lon, parsed_args.alt = sites_map[s]
            print(f"[*] Selected Site: {parsed_args.site.upper()} (Lat: {parsed_args.lat}, Lon: {parsed_args.lon}, Alt: {parsed_args.alt}m)")

    if parsed_args.cli:
        run_cli_mode(parsed_args)
    else:
        app = QApplication(sys.argv)
        app.setApplicationName("Helicopter SatCom Benchmark")
        window = HelicopterSatComBenchWindow()
        window.show()
        sys.exit(app.exec())


if __name__ == "__main__":
    main()
