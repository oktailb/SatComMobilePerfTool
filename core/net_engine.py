"""
Network Performance Engine
Runs real-time iperf3 bandwidth tests, continuous AUTO 4-Mode Time-Division Multiplexed
(Round-Robin 3s) cycles, and high-frequency ICMP ping monitors.
Supports bandwidth limits from 10K (10 Kbps) to 10G (10,000,000 Kbps).
"""

import os
import re
import time
import json
import socket
import subprocess
import threading
from dataclasses import dataclass, field
from typing import Callable, Optional


def parse_bandwidth_kbps(bw_str: str) -> float:
    """Converts iperf bandwidth notation ('10K', '100M', '10G') into Kbps."""
    s = (bw_str or "100M").strip().upper()
    try:
        if s.endswith("G"):
            return float(s[:-1]) * 1_000_000.0
        if s.endswith("M"):
            return float(s[:-1]) * 1_000.0
        if s.endswith("K"):
            return float(s[:-1])
        return float(s) / 1000.0
    except ValueError:
        return 100_000.0


@dataclass
class LiveNetworkMetric:
    timestamp: float = field(default_factory=time.time)
    test_type: str = "IDLE"          # "TCP_UP", "TCP_DOWN", "UDP_UP", "UDP_DOWN", "IDLE"
    throughput_mbps: float = 0.0     # Holds throughput in Kbps in GUI charts; recorder exports both Kbps and Mbps
    throughput_kbps: float = 0.0
    target_bw_label: str = "100M"
    target_bw_kbps: float = 100000.0
    server_host: str = "89.187.160.1"
    server_port: int = 5201
    rtt_ms: float = 0.0
    jitter_ms: float = 0.0
    packet_loss_pct: float = 0.0
    retransmissions: int = 0
    raw_status: str = "Ready"

    def __post_init__(self):
        if self.throughput_kbps == 0.0 and self.throughput_mbps > 0.0:
            self.throughput_kbps = self.throughput_mbps
        elif self.throughput_mbps == 0.0 and self.throughput_kbps > 0.0:
            self.throughput_mbps = self.throughput_kbps


def parse_host_port(server: str, default_port: int = 5201) -> tuple[str, int]:
    """Extracts host and port from strings like 'hostname:port' or '1.2.3.4'."""
    s = server.strip()
    if not s:
        return "127.0.0.1", default_port
    if ":" in s and not s.startswith("["):
        parts = s.split(":")
        host = parts[0].strip()
        try:
            port = int(parts[1].strip())
            return host, port
        except ValueError:
            return host, default_port
    return s, default_port


class NetworkBenchmarkEngine:
    """Manages iperf3 execution, continuous AUTO 4-Mode cycling, and ping telemetry."""

    def __init__(self, iperf_path: Optional[str] = None):
        if iperf_path is None:
            from core.paths import get_bundled_resource
            local_bin = get_bundled_resource("iperf3.exe")
            if os.name == "nt" and os.path.exists(local_bin):
                self.iperf_path = local_bin
            else:
                self.iperf_path = "iperf3"
        else:
            self.iperf_path = iperf_path

        self.current_metric = LiveNetworkMetric()
        self._listeners: list[Callable[[LiveNetworkMetric], None]] = []
        self._lock = threading.Lock()

        self.bind_ip: Optional[str] = None

        # Ping monitor
        self._ping_target = "8.8.8.8"
        self._ping_running = False
        self._ping_thread: Optional[threading.Thread] = None

        # Test runner
        self._iperf_proc: Optional[subprocess.Popen] = None
        self._iperf_thread: Optional[threading.Thread] = None
        self._server_proc: Optional[subprocess.Popen] = None
        self._test_running = False
        self._auto_cycle_running = False
        self.use_pure_python_fallback = False

    def start_local_server(self, port: int = 5201) -> tuple[bool, str]:
        self.stop_local_server()
        try:
            cmd = [self.iperf_path, "-s", "-p", str(port)]
            self._server_proc = subprocess.Popen(
                cmd,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                creationflags=subprocess.CREATE_NO_WINDOW if os.name == 'nt' else 0
            )
            time.sleep(0.1)
            if self._server_proc.poll() is not None:
                rc = self._server_proc.returncode
                self._server_proc = None
                return False, f"iperf3 server exited immediately (port {port} busy? code: {rc})"
            return True, f"Local iperf3 server started on port {port}"
        except Exception as e:
            return False, f"Failed to start local iperf3 server: {e}"

    def stop_local_server(self):
        if self._server_proc:
            try:
                self._server_proc.terminate()
            except Exception:
                pass
            self._server_proc = None

    def set_bind_interface(self, ip: Optional[str]):
        with self._lock:
            if ip and ip.strip() and not ip.startswith("127.") and ip != "auto":
                self.bind_ip = ip.strip()
            else:
                self.bind_ip = None

    def register_metric_listener(self, callback: Callable[[LiveNetworkMetric], None]):
        with self._lock:
            self._listeners.append(callback)

    def get_metric_snapshot(self) -> LiveNetworkMetric:
        with self._lock:
            return LiveNetworkMetric(
                timestamp=self.current_metric.timestamp,
                test_type=self.current_metric.test_type,
                throughput_mbps=self.current_metric.throughput_mbps,
                throughput_kbps=self.current_metric.throughput_kbps,
                target_bw_label=self.current_metric.target_bw_label,
                target_bw_kbps=self.current_metric.target_bw_kbps,
                server_host=self.current_metric.server_host,
                server_port=self.current_metric.server_port,
                rtt_ms=self.current_metric.rtt_ms,
                jitter_ms=self.current_metric.jitter_ms,
                packet_loss_pct=self.current_metric.packet_loss_pct,
                retransmissions=self.current_metric.retransmissions,
                raw_status=self.current_metric.raw_status,
            )

    def start_ping_monitor(self, target: str = "8.8.8.8", interval_sec: float = 1.0):
        self.stop_ping_monitor()
        host, port = parse_host_port(target)
        with self._lock:
            self.current_metric.server_host = host
            self.current_metric.server_port = port
        self._ping_target = host
        self._ping_running = True
        self._ping_thread = threading.Thread(
            target=self._ping_loop,
            args=(host, interval_sec),
            daemon=True
        )
        self._ping_thread.start()

    def stop_ping_monitor(self):
        self._ping_running = False
        if self._ping_thread and self._ping_thread.is_alive():
            self._ping_thread.join(timeout=0.5)
        self._ping_thread = None

    def _ping_loop(self, target: str, interval: float):
        ping_regex = re.compile(r"time[=<]([0-9\.]+)ms", re.IGNORECASE)
        last_rtt = None

        while self._ping_running:
            t_start = time.time()
            try:
                cmd = ["ping"]
                with self._lock:
                    active_bind = self.bind_ip

                if active_bind and os.name == 'nt':
                    cmd.extend(["-S", active_bind])
                elif active_bind and os.name != 'nt':
                    cmd.extend(["-I", active_bind])

                cmd.extend(["-n" if os.name == 'nt' else "-c", "1", "-w", "1000", target])

                res = subprocess.run(
                    cmd,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE,
                    text=True,
                    timeout=1.5,
                    creationflags=subprocess.CREATE_NO_WINDOW if os.name == 'nt' else 0
                )
                output = res.stdout
                match = ping_regex.search(output)

                with self._lock:
                    if not self._test_running:
                        if match:
                            rtt = float(match.group(1))
                            if last_rtt is not None:
                                self.current_metric.jitter_ms = round(abs(rtt - last_rtt), 2)
                            last_rtt = rtt
                            self.current_metric.rtt_ms = rtt
                            self.current_metric.packet_loss_pct = 0.0
                        else:
                            self.current_metric.rtt_ms = -1.0
                            self.current_metric.packet_loss_pct = 100.0
                    else:
                        if match:
                            self.current_metric.rtt_ms = float(match.group(1))

            except Exception:
                with self._lock:
                    if not self._test_running:
                        self.current_metric.rtt_ms = -1.0
                        self.current_metric.packet_loss_pct = 100.0

            self._emit_metric()
            elapsed = time.time() - t_start
            sleep_time = max(0.05, interval - elapsed)
            time.sleep(sleep_time)

    def start_iperf_test(self,
                          server: str,
                          protocol: str = "TCP",
                          direction: str = "UPLOAD",
                          bandwidth: str = "100M",
                          duration: int = 0,
                          on_complete: Optional[Callable[[dict], None]] = None):
        """
        Starts asynchronous benchmark (iperf3 executable or Pure Python fallback).
        If duration <= 0, runs continuously (up to 36000s = 10h) until stop_iperf_test() is called.
        """
        if self._test_running:
            return False

        self._test_running = True
        eff_dur = duration if duration > 0 else 36000
        host, port = parse_host_port(server, 5201)
        bw_kbps = parse_bandwidth_kbps(bandwidth)

        with self._lock:
            self.current_metric.server_host = host
            self.current_metric.server_port = port
            self.current_metric.target_bw_label = bandwidth
            self.current_metric.target_bw_kbps = bw_kbps

        has_binary = os.path.exists(self.iperf_path) or (
            os.name != 'nt' and subprocess.call(['which', 'iperf3'], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL) == 0
        )

        if self.use_pure_python_fallback or not has_binary:
            self._iperf_thread = threading.Thread(
                target=self._run_pure_python_socket_worker,
                args=(server, protocol, direction, bandwidth, eff_dur, on_complete),
                daemon=True
            )
        else:
            self._iperf_thread = threading.Thread(
                target=self._run_iperf_worker,
                args=(server, protocol, direction, bandwidth, eff_dur, on_complete),
                daemon=True
            )

        self._iperf_thread.start()
        return True

    def start_continuous_auto_cycle_4_modes(
        self,
        server: str,
        bandwidth: str = "100M",
        slice_seconds: int = 3,
        on_phase_change: Optional[Callable[[str], None]] = None,
        on_stopped: Optional[Callable[[], None]] = None,
    ) -> bool:
        """
        Runs a continuous Time-Division Multiplexed (Round-Robin) cycle across the 4 modes:
        UDP_DOWN -> UDP_UP -> TCP_DOWN -> TCP_UP (3s each in loop) until stop_iperf_test() is called.
        """
        if self._test_running or self._auto_cycle_running:
            return False

        self._auto_cycle_running = True

        def _cycle_worker():
            modes = [
                ("UDP", "DOWNLOAD", "UDP_DOWN"),
                ("UDP", "UPLOAD", "UDP_UP"),
                ("TCP", "DOWNLOAD", "TCP_DOWN"),
                ("TCP", "UPLOAD", "TCP_UP"),
            ]
            idx = 0
            while self._auto_cycle_running:
                proto, direction, code = modes[idx % len(modes)]
                idx += 1
                if on_phase_change:
                    on_phase_change(f"AUTO 4x • {code} ({bandwidth})")

                done_ev = threading.Event()
                self.start_iperf_test(
                    server=server,
                    protocol=proto,
                    direction=direction,
                    bandwidth=bandwidth,
                    duration=slice_seconds,
                    on_complete=lambda _: done_ev.set(),
                )
                done_ev.wait(timeout=slice_seconds + 5)
                if not self._auto_cycle_running:
                    break
                time.sleep(0.25)

            self._auto_cycle_running = False
            self._test_running = False
            with self._lock:
                self.current_metric.test_type = "IDLE"
                self.current_metric.throughput_mbps = 0.0
                self.current_metric.throughput_kbps = 0.0
                self.current_metric.raw_status = "Ready"
            self._emit_metric()
            if on_stopped:
                on_stopped()

        threading.Thread(target=_cycle_worker, daemon=True).start()
        return True

    def stop_iperf_test(self):
        self._auto_cycle_running = False
        self._test_running = False
        if self._iperf_proc:
            try:
                self._iperf_proc.terminate()
            except Exception:
                pass

    def probe_server(self, server: str, port: int = 5201, timeout_sec: float = 2.0) -> tuple[bool, str]:
        host, p = parse_host_port(server, port)
        s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        s.settimeout(timeout_sec)
        try:
            with self._lock:
                active_bind = self.bind_ip
            if active_bind:
                s.bind((active_bind, 0))
            s.connect((host, p))
            s.close()
            return True, f"Server {host}:{p} is reachable"
        except socket.timeout:
            return False, f"TCP connection to {host}:{p} timed out (Unreachable/Firewall)"
        except ConnectionRefusedError:
            return False, f"Connection refused by {host}:{p} (iperf3 daemon not running on port {p})"
        except Exception as e:
            return False, str(e)

    def set_ping_target(self, target: str):
        if target and target.strip():
            self.start_ping_monitor(target=target.strip())

    def _run_pure_python_socket_worker(self, server: str, protocol: str, direction: str,
                                       bandwidth: str, duration: int,
                                       on_complete: Optional[Callable[[dict], None]]):
        test_label = f"{protocol}_{'DOWN' if direction == 'DOWNLOAD' else 'UP'}"
        host, target_port = parse_host_port(server, 5201)
        target_kbps = parse_bandwidth_kbps(bandwidth)

        with self._lock:
            self.current_metric.test_type = test_label
            self.current_metric.raw_status = f"Running Pure Python {test_label}..."
            active_bind = self.bind_ip

        chunk_size = 1024 if target_kbps <= 500 else (8192 if target_kbps <= 10000 else 32768)
        payload = b"X" * chunk_size
        bytes_per_sec_target = (target_kbps * 1000.0) / 8.0
        bytes_per_slice = max(128.0, bytes_per_sec_target / 20.0)

        t_start = time.time()
        t_end = t_start + duration
        bytes_sent_total = 0
        error_msg = ""
        success = True

        try:
            if protocol.upper() == "TCP":
                s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
                if active_bind:
                    s.bind((active_bind, 0))
                s.settimeout(3.0)
                s.connect((host, target_port))

                last_time = time.time()
                last_bytes = 0

                while self._test_running and time.time() < t_end:
                    slice_t0 = time.time()
                    sent_slice = 0
                    while sent_slice < bytes_per_slice and self._test_running:
                        rem = min(chunk_size, max(128, int(bytes_per_slice - sent_slice)))
                        s.sendall(payload[:rem])
                        bytes_sent_total += rem
                        sent_slice += rem

                    now = time.time()
                    dt = now - last_time
                    if dt >= 0.5:
                        kbps = min(target_kbps, ((bytes_sent_total - last_bytes) * 8.0) / (dt * 1e3))
                        last_bytes = bytes_sent_total
                        last_time = now
                        with self._lock:
                            self.current_metric.throughput_kbps = round(kbps, 2)
                            self.current_metric.throughput_mbps = round(kbps, 2)
                        self._emit_metric()

                    el = time.time() - slice_t0
                    if el < 0.05:
                        time.sleep(0.05 - el)
                s.close()
            else:
                s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
                if active_bind:
                    s.bind((active_bind, 0))
                last_time = time.time()
                last_bytes = 0
                udp_chunk = b"U" * (256 if target_kbps < 100 else 1400)

                while self._test_running and time.time() < t_end:
                    slice_t0 = time.time()
                    sent_slice = 0
                    while sent_slice < bytes_per_slice and self._test_running:
                        s.sendto(udp_chunk, (host, target_port))
                        bytes_sent_total += len(udp_chunk)
                        sent_slice += len(udp_chunk)

                    now = time.time()
                    dt = now - last_time
                    if dt >= 0.5:
                        kbps = min(target_kbps, ((bytes_sent_total - last_bytes) * 8.0) / (dt * 1e3))
                        last_bytes = bytes_sent_total
                        last_time = now
                        with self._lock:
                            self.current_metric.throughput_kbps = round(kbps, 2)
                            self.current_metric.throughput_mbps = round(kbps, 2)
                        self._emit_metric()

                    el = time.time() - slice_t0
                    if el < 0.05:
                        time.sleep(0.05 - el)
                s.close()

        except Exception as e:
            success = False
            error_msg = str(e)
            with self._lock:
                self.current_metric.raw_status = f"Pure Python Error: {e}"

        self._test_running = False
        if not self._auto_cycle_running:
            with self._lock:
                self.current_metric.test_type = "IDLE"
                self.current_metric.throughput_mbps = 0.0
                self.current_metric.throughput_kbps = 0.0
                self.current_metric.raw_status = "Completed" if success else f"Failed: {error_msg}"
            self._emit_metric()

        if on_complete:
            on_complete({
                "server": server,
                "protocol": protocol,
                "direction": direction,
                "duration": duration,
                "success": success,
                "error": error_msg,
                "raw_output": f"Pure Python to {server}: Sent {bytes_sent_total / (1024*1024):.2f} MB"
            })

    def _run_iperf_worker(self, server: str, protocol: str, direction: str,
                          bandwidth: str, duration: int,
                          on_complete: Optional[Callable[[dict], None]]):
        test_label = f"{protocol}_{'DOWN' if direction == 'DOWNLOAD' else 'UP'}"
        host, port = parse_host_port(server, 5201)
        bw_kbps = parse_bandwidth_kbps(bandwidth)

        with self._lock:
            self.current_metric.test_type = test_label
            self.current_metric.server_host = host
            self.current_metric.server_port = port
            self.current_metric.target_bw_label = bandwidth
            self.current_metric.target_bw_kbps = bw_kbps
            self.current_metric.raw_status = f"Running {test_label}..."
            active_bind = self.bind_ip

        args = [
            self.iperf_path, "-c", host, "-p", str(port),
            "-t", str(duration), "-i", "1", "-b", bandwidth,
            "--forceflush",
            "--connect-timeout", "3000",
            "--json-stream"
        ]
        if active_bind:
            args.extend(["-B", active_bind])
        if protocol.upper() == "UDP":
            args.append("-u")
        if direction.upper() == "DOWNLOAD":
            args.append("-R")

        bw_regex = re.compile(r"([0-9\.]+)\s+([KMGT]?bits/sec)", re.IGNORECASE)
        retrans_regex = re.compile(r"([KMGT]?bits/sec)\s+(\d+)", re.IGNORECASE)
        udp_loss_regex = re.compile(r"(\d+)/(\d+)\s+\(([0-9\.]+)%\)", re.IGNORECASE)
        jitter_regex = re.compile(r"([0-9\.]+)\s+ms", re.IGNORECASE)

        full_stdout = []
        has_error = False
        error_msg = ""

        try:
            self._iperf_proc = subprocess.Popen(
                args,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                bufsize=1,
                creationflags=subprocess.CREATE_NO_WINDOW if os.name == 'nt' else 0
            )

            for line in iter(self._iperf_proc.stdout.readline, ''):
                if not self._test_running:
                    break
                full_stdout.append(line)
                l_str = line.strip()
                if not l_str:
                    continue

                if l_str.startswith("{") and l_str.endswith("}"):
                    try:
                        obj = json.loads(l_str)
                        if obj.get("event") == "error":
                            has_error = True
                            error_msg = str(obj.get("data", "iperf3 error"))
                        elif obj.get("error"):
                            has_error = True
                            error_msg = str(obj["error"])
                        elif obj.get("event") == "interval":
                            s_data = obj.get("data", {}).get("sum", {})
                            bps = s_data.get("bits_per_second", 0.0)
                            retrans = s_data.get("retransmits", 0)
                            jitter = s_data.get("jitter_ms", 0.0)
                            loss = s_data.get("lost_percent", 0.0)
                            kbps_val = round(bps / 1e3, 2)
                            with self._lock:
                                self.current_metric.throughput_kbps = kbps_val
                                self.current_metric.throughput_mbps = kbps_val
                                self.current_metric.retransmissions = int(retrans)
                                self.current_metric.jitter_ms = round(float(jitter), 2)
                                self.current_metric.packet_loss_pct = round(float(loss), 2)
                            self._emit_metric()
                        elif obj.get("event") == "end":
                            e_data = obj.get("data", {})
                            sum_rec = e_data.get("sum_received", {}) or e_data.get("sum", {})
                            if sum_rec:
                                jitter = sum_rec.get("jitter_ms")
                                loss = sum_rec.get("lost_percent")
                                with self._lock:
                                    if jitter is not None:
                                        self.current_metric.jitter_ms = round(float(jitter), 2)
                                    if loss is not None:
                                        self.current_metric.packet_loss_pct = round(float(loss), 2)
                                self._emit_metric()
                    except Exception:
                        pass
                else:
                    if any(kw in l_str.lower() for kw in ("error", "busy", "failed", "refused", "unable", "timed out")):
                        has_error = True
                        if not error_msg:
                            error_msg = l_str

                    bw_match = bw_regex.search(line)
                    retrans_match = retrans_regex.search(line)
                    loss_match = udp_loss_regex.search(line)
                    jit_match = jitter_regex.search(line)

                    with self._lock:
                        if bw_match:
                            val = float(bw_match.group(1))
                            unit = bw_match.group(2).lower()
                            if "g" in unit:
                                kbps = val * 1e6
                            elif "m" in unit:
                                kbps = val * 1e3
                            elif "k" in unit:
                                kbps = val
                            else:
                                kbps = val / 1e3
                            self.current_metric.throughput_kbps = round(kbps, 2)
                            self.current_metric.throughput_mbps = round(kbps, 2)

                        if retrans_match:
                            self.current_metric.retransmissions = int(retrans_match.group(2))
                        if loss_match:
                            self.current_metric.packet_loss_pct = float(loss_match.group(3))
                        if jit_match:
                            self.current_metric.jitter_ms = float(jit_match.group(1))

                    self._emit_metric()

            self._iperf_proc.wait()

        except Exception as e:
            full_stdout.append(f"Error: {e}")
            has_error = True
            error_msg = str(e)

        ret_code = self._iperf_proc.poll() if self._iperf_proc else 0
        raw_text = "".join(full_stdout)
        if ret_code != 0 and not has_error:
            has_error = True
            for l in full_stdout:
                if any(kw in l.lower() for kw in ("error", "busy", "unable", "failed", "refused", "reset")):
                    error_msg = l.strip()
                    break
            if not error_msg and full_stdout:
                error_msg = full_stdout[-1].strip()

        self._test_running = False
        if not self._auto_cycle_running:
            with self._lock:
                self.current_metric.test_type = "IDLE"
                self.current_metric.throughput_mbps = 0.0
                self.current_metric.throughput_kbps = 0.0
                self.current_metric.raw_status = f"Error: {error_msg}" if has_error else "Completed"
            self._emit_metric()

        if on_complete:
            summary = {
                "server": server,
                "protocol": protocol,
                "direction": direction,
                "duration": duration,
                "success": not has_error,
                "error": error_msg,
                "cmd_label": " ".join(args),
                "raw_output": raw_text
            }
            on_complete(summary)

    def _emit_metric(self):
        snapshot = self.get_metric_snapshot()
        for listener in self._listeners:
            try:
                listener(snapshot)
            except Exception:
                pass
