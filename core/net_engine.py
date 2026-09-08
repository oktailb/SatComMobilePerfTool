"""
Network Performance Engine
Runs real-time iperf3 bandwidth tests and high-frequency ICMP ping monitors.
Supports interface binding (Source IP / Specific SatCom Adapter) independently from Web Server.
Includes built-in Pure Python Socket fallback engine for 100% portable zero-binary benchmarking.
Extracts instantaneous throughput, retransmissions, packet loss, jitter, and RTT.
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


@dataclass
class LiveNetworkMetric:
    timestamp: float = field(default_factory=time.time)
    test_type: str = "IDLE"          # "TCP_UP", "TCP_DOWN", "UDP_UP", "UDP_DOWN", "PING_ONLY", "PY_TCP_UP"
    throughput_mbps: float = 0.0
    rtt_ms: float = 0.0
    jitter_ms: float = 0.0
    packet_loss_pct: float = 0.0
    retransmissions: int = 0
    raw_status: str = "Ready"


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
    """Manages iperf3 execution and continuous ping telemetry with interface binding and pure Python fallback."""

    def __init__(self, iperf_path: Optional[str] = None):
        if iperf_path is None:
            # Default to local bundled iperf3.exe
            local_bin = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "iperf3.exe"))
            if os.path.exists(local_bin):
                self.iperf_path = local_bin
            else:
                self.iperf_path = "iperf3"
        else:
            self.iperf_path = iperf_path

        self.current_metric = LiveNetworkMetric()
        self._listeners: list[Callable[[LiveNetworkMetric], None]] = []
        self._lock = threading.Lock()

        # Specific SatCom / Benchmark interface to bind to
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
        self.use_pure_python_fallback = False

    def start_local_server(self, port: int = 5201) -> bool:
        """Starts an embedded background iperf3 server for local test validation."""
        self.stop_local_server()
        try:
            cmd = [self.iperf_path, "-s", "-p", str(port)]
            self._server_proc = subprocess.Popen(
                cmd,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                creationflags=subprocess.CREATE_NO_WINDOW if os.name == 'nt' else 0
            )
            return True
        except Exception:
            return False

    def stop_local_server(self):
        """Stops embedded background iperf3 server."""
        if self._server_proc:
            try:
                self._server_proc.terminate()
            except Exception:
                pass
            self._server_proc = None

    def set_bind_interface(self, ip: Optional[str]):
        """Sets source network interface IP for ICMP ping (-S) and iperf3 benchmark (-B)."""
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
                rtt_ms=self.current_metric.rtt_ms,
                jitter_ms=self.current_metric.jitter_ms,
                packet_loss_pct=self.current_metric.packet_loss_pct,
                retransmissions=self.current_metric.retransmissions,
                raw_status=self.current_metric.raw_status,
            )

    def start_ping_monitor(self, target: str = "8.8.8.8", interval_sec: float = 1.0):
        """Runs continuous ICMP ping to measure RTT and micro-cuts."""
        self.stop_ping_monitor()
        self._ping_target = target
        self._ping_running = True
        self._ping_thread = threading.Thread(
            target=self._ping_loop,
            args=(target, interval_sec),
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
        
        while self._ping_running:
            t_start = time.time()
            try:
                # Add -S <source_ip> if bound to a specific network adapter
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
                    if match:
                        rtt = float(match.group(1))
                        self.current_metric.rtt_ms = rtt
                        self.current_metric.packet_loss_pct = 0.0
                    else:
                        self.current_metric.rtt_ms = -1.0
                        self.current_metric.packet_loss_pct = 100.0

            except Exception:
                with self._lock:
                    self.current_metric.rtt_ms = -1.0
                    self.current_metric.packet_loss_pct = 100.0

            self._emit_metric()
            elapsed = time.time() - t_start
            sleep_time = max(0.05, interval - elapsed)
            time.sleep(sleep_time)

    def start_iperf_test(self,
                          server: str,
                          protocol: str = "TCP",       # "TCP" or "UDP"
                          direction: str = "UPLOAD",   # "UPLOAD" or "DOWNLOAD"
                          bandwidth: str = "100M",
                          duration: int = 10,
                          on_complete: Optional[Callable[[dict], None]] = None):
        """Starts asynchronous benchmark (iperf3 executable or Pure Python fallback)."""
        if self._test_running:
            return False

        self._test_running = True
        
        has_binary = os.path.exists(self.iperf_path) or (os.name != 'nt' and subprocess.call(['which', 'iperf3'], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL) == 0)
        
        if self.use_pure_python_fallback or not has_binary:
            self._iperf_thread = threading.Thread(
                target=self._run_pure_python_socket_worker,
                args=(server, protocol, direction, bandwidth, duration, on_complete),
                daemon=True
            )
        else:
            self._iperf_thread = threading.Thread(
                target=self._run_iperf_worker,
                args=(server, protocol, direction, bandwidth, duration, on_complete),
                daemon=True
            )
            
        self._iperf_thread.start()
        return True

    def stop_iperf_test(self):
        self._test_running = False
        if self._iperf_proc:
            try:
                self._iperf_proc.terminate()
            except Exception:
                pass

    def probe_server(self, server: str, port: int = 5201, timeout_sec: float = 2.5) -> tuple[bool, str]:
        """Checks if target iperf3 server is reachable and accepting connections."""
        host, p = parse_host_port(server, port)
        # 1. Fast TCP connectivity check
        s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        s.settimeout(timeout_sec)
        try:
            with self._lock:
                active_bind = self.bind_ip
            if active_bind:
                s.bind((active_bind, 0))
            s.connect((host, p))
            s.close()
        except socket.timeout:
            return False, f"TCP connection to {host}:{p} timed out (Unreachable/Firewall)"
        except ConnectionRefusedError:
            return False, f"Connection refused by {host}:{p} (iperf3 daemon not running)"
        except Exception as e:
            return False, str(e)

        # 2. iperf3 protocol handshake test (checks if server is busy or accepting connections)
        if os.path.exists(self.iperf_path):
            try:
                cmd = [
                    self.iperf_path, "-c", host, "-p", str(p),
                    "-t", "1", "-b", "50K",
                    "--forceflush", "--connect-timeout", "2000"
                ]
                res = subprocess.run(
                    cmd,
                    capture_output=True,
                    text=True,
                    timeout=timeout_sec + 1.0,
                    creationflags=subprocess.CREATE_NO_WINDOW if os.name == 'nt' else 0
                )
                combined = (res.stdout + " " + res.stderr).lower()
                if "busy" in combined:
                    return False, f"Server {host}:{p} is BUSY running another test (Try later or use Local Server)"
                if "unable to connect" in combined or "timed out" in combined:
                    return False, f"Server {host}:{p} accepted TCP but rejected iperf3 control handshake"
                if res.returncode == 0 or "bits/sec" in combined:
                    return True, f"Server {host}:{p} is online and ready for benchmark"
            except subprocess.TimeoutExpired:
                return False, f"iperf3 control handshake to {host}:{p} timed out (Server unresponsive)"
            except Exception:
                pass

        return True, f"Server {host}:{p} is reachable"

    def set_ping_target(self, target: str):
        """Dynamically updates ICMP ping target to match current benchmark server."""
        if target and target.strip():
            host, _ = parse_host_port(target.strip())
            self.start_ping_monitor(target=host)

    def _run_pure_python_socket_worker(self, server: str, protocol: str, direction: str,
                                       bandwidth: str, duration: int,
                                       on_complete: Optional[Callable[[dict], None]]):
        test_label = f"PY_{protocol}_{'DOWN' if direction == 'DOWNLOAD' else 'UP'}"
        with self._lock:
            self.current_metric.test_type = test_label
            self.current_metric.raw_status = f"Running Pure Python {test_label}..."
            active_bind = self.bind_ip

        target_port = 5201
        chunk_size = 64 * 1024
        payload = b"X" * chunk_size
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
                s.connect((server, target_port))
                
                last_time = time.time()
                last_bytes = 0

                while self._test_running and time.time() < t_end:
                    s.sendall(payload)
                    bytes_sent_total += chunk_size
                    
                    now = time.time()
                    dt = now - last_time
                    if dt >= 1.0:
                        mbps = ((bytes_sent_total - last_bytes) * 8.0) / (dt * 1e6)
                        last_bytes = bytes_sent_total
                        last_time = now
                        with self._lock:
                            self.current_metric.throughput_mbps = round(mbps, 2)
                        self._emit_metric()
                s.close()
            else:
                # UDP
                s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
                if active_bind:
                    s.bind((active_bind, 0))
                last_time = time.time()
                last_bytes = 0
                udp_chunk = b"U" * 1400
                
                while self._test_running and time.time() < t_end:
                    s.sendto(udp_chunk, (server, target_port))
                    bytes_sent_total += len(udp_chunk)
                    
                    now = time.time()
                    dt = now - last_time
                    if dt >= 1.0:
                        mbps = ((bytes_sent_total - last_bytes) * 8.0) / (dt * 1e6)
                        last_bytes = bytes_sent_total
                        last_time = now
                        with self._lock:
                            self.current_metric.throughput_mbps = round(mbps, 2)
                        self._emit_metric()
                s.close()

        except Exception as e:
            success = False
            error_msg = str(e)
            with self._lock:
                self.current_metric.raw_status = f"Pure Python Error: {e}"

        self._test_running = False
        with self._lock:
            self.current_metric.test_type = "IDLE"
            self.current_metric.throughput_mbps = 0.0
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
                "raw_output": f"Pure Python to {server}: Sent {bytes_sent_total / (1024*1024):.2f} MB" + (f" | Error: {error_msg}" if error_msg else "")
            })

    def _run_iperf_worker(self, server: str, protocol: str, direction: str,
                          bandwidth: str, duration: int,
                          on_complete: Optional[Callable[[dict], None]]):
        test_label = f"{protocol}_{'DOWN' if direction == 'DOWNLOAD' else 'UP'}"
        with self._lock:
            self.current_metric.test_type = test_label
            self.current_metric.raw_status = f"Running {test_label}..."
            active_bind = self.bind_ip

        host, port = parse_host_port(server, 5201)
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

        # Multi-unit bandwidth regex fallback (Gbits/sec, Mbits/sec, Kbits/sec, bits/sec)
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

                # 1. High-precision real-time JSON stream parsing
                if l_str.startswith("{") and l_str.endswith("}"):
                    try:
                        obj = json.loads(l_str)
                        if obj.get("error"):
                            has_error = True
                            error_msg = str(obj["error"])
                        elif obj.get("event") == "interval":
                            s_data = obj.get("data", {}).get("sum", {})
                            bps = s_data.get("bits_per_second", 0.0)
                            retrans = s_data.get("retransmits", 0)
                            jitter = s_data.get("jitter_ms", 0.0)
                            loss = s_data.get("lost_percent", 0.0)
                            with self._lock:
                                self.current_metric.throughput_mbps = round(bps / 1e6, 2)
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
                    # 2. Text line regex parsing fallback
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
                                mbps = val * 1000.0
                            elif "k" in unit:
                                mbps = val / 1000.0
                            elif "m" in unit:
                                mbps = val
                            else:
                                mbps = val / 1e6
                            self.current_metric.throughput_mbps = round(mbps, 2)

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

        # Check return code and detect explicit error messages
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
        with self._lock:
            self.current_metric.test_type = "IDLE"
            self.current_metric.throughput_mbps = 0.0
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
        with self._lock:
            snapshot = LiveNetworkMetric(
                timestamp=time.time(),
                test_type=self.current_metric.test_type,
                throughput_mbps=self.current_metric.throughput_mbps,
                rtt_ms=self.current_metric.rtt_ms,
                jitter_ms=self.current_metric.jitter_ms,
                packet_loss_pct=self.current_metric.packet_loss_pct,
                retransmissions=self.current_metric.retransmissions,
                raw_status=self.current_metric.raw_status,
            )
        for listener in self._listeners:
            try:
                listener(snapshot)
            except Exception:
                pass
