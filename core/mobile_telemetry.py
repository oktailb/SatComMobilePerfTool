"""
Mobile Telemetry Receiver (iOS & Android)
Supports:
1. Zero-Install Web Sensor Streamer (HTTPS / HTTP)
   - Built-in HTTPS with automatic self-signed SSL certificate unlocking Mobile GPS & Gyroscopes on iOS & Android!
2. UDP Real-time streams (Phyphox, HyperIMU, Sensor Logger, NMEA)
3. Bluetooth Serial (COM Port SPP)
Includes mounting tare calibration, network diagnostics helper, and multi-language support (EN, FR, JA).
"""

import os
import ssl
import math
import time
import json
import socket
import select
import datetime
import urllib.request
import threading
import socketserver
from http.server import HTTPServer, BaseHTTPRequestHandler
from typing import Optional, Callable
from core.telemetry import TelemetryManager
from core.i18n import t, get_current_language

try:
    import serial
    import serial.tools.list_ports
    SERIAL_AVAILABLE = True
except ImportError:
    SERIAL_AVAILABLE = False

try:
    from cryptography import x509
    from cryptography.x509.oid import NameOID
    from cryptography.hazmat.primitives import hashes
    from cryptography.hazmat.primitives.asymmetric import rsa
    from cryptography.hazmat.primitives import serialization
    import ipaddress
    CRYPTOGRAPHY_AVAILABLE = True
except ImportError:
    CRYPTOGRAPHY_AVAILABLE = False


class AttitudeSmoother:
    """
    Applies Exponential Moving Average (EMA) with circular trigonometry smoothing for Heading
    to prevent sensor jitter and 0°/360° discontinuity jumps.
    """
    def __init__(self, alpha: float = 0.25):
        self.alpha = alpha
        self.smoothed_pitch: Optional[float] = None
        self.smoothed_roll: Optional[float] = None
        self.smoothed_hx: Optional[float] = None
        self.smoothed_hy: Optional[float] = None

    def set_alpha(self, alpha: float):
        self.alpha = max(0.01, min(1.0, alpha))

    def reset(self):
        self.smoothed_pitch = None
        self.smoothed_roll = None
        self.smoothed_hx = None
        self.smoothed_hy = None

    def filter(self, raw_hdg: float, raw_pitch: float, raw_roll: float) -> tuple[float, float, float]:
        if self.alpha >= 1.0:
            return (raw_hdg + 360.0) % 360.0, raw_pitch, raw_roll

        rad = math.radians(raw_hdg)
        hx = math.cos(rad)
        hy = math.sin(rad)

        if self.smoothed_hx is None:
            self.smoothed_hx = hx
            self.smoothed_hy = hy
            self.smoothed_pitch = raw_pitch
            self.smoothed_roll = raw_roll
        else:
            self.smoothed_hx = self.alpha * hx + (1.0 - self.alpha) * self.smoothed_hx
            self.smoothed_hy = self.alpha * hy + (1.0 - self.alpha) * self.smoothed_hy
            self.smoothed_pitch = self.alpha * raw_pitch + (1.0 - self.alpha) * self.smoothed_pitch
            self.smoothed_roll = self.alpha * raw_roll + (1.0 - self.alpha) * self.smoothed_roll

        smooth_hdg = (math.degrees(math.atan2(self.smoothed_hy, self.smoothed_hx)) + 360.0) % 360.0
        return smooth_hdg, self.smoothed_pitch, self.smoothed_roll


def ensure_ssl_certificate() -> tuple[Optional[str], Optional[str]]:
    """
    Ensures a valid self-signed SSL certificate exists in assets/ssl.
    Generates a new 10-year validity certificate with SAN for localhost and LAN IPs if missing.
    """
    ssl_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "assets", "ssl"))
    os.makedirs(ssl_dir, exist_ok=True)
    cert_path = os.path.join(ssl_dir, "bench_cert.pem")
    key_path = os.path.join(ssl_dir, "bench_key.pem")

    if os.path.exists(cert_path) and os.path.exists(key_path):
        return cert_path, key_path

    if not CRYPTOGRAPHY_AVAILABLE:
        return None, None

    try:
        key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        subject = issuer = x509.Name([
            x509.NameAttribute(NameOID.COUNTRY_NAME, "FR"),
            x509.NameAttribute(NameOID.ORGANIZATION_NAME, "Airbus Helicopters"),
            x509.NameAttribute(NameOID.COMMON_NAME, "Helicopter SatCom Bench"),
        ])

        san_list = [
            x509.DNSName("localhost"),
            x509.IPAddress(ipaddress.IPv4Address("127.0.0.1")),
        ]
        # Add local interface IPs to SAN
        for _, ip in get_network_interfaces():
            try:
                if not ip.startswith("127."):
                    san_list.append(x509.IPAddress(ipaddress.IPv4Address(ip)))
            except Exception:
                pass

        cert = x509.CertificateBuilder().subject_name(
            subject
        ).issuer_name(
            issuer
        ).public_key(
            key.public_key()
        ).serial_number(
            x509.random_serial_number()
        ).not_valid_before(
            datetime.datetime.now(datetime.timezone.utc)
        ).not_valid_after(
            datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(days=3650)
        ).add_extension(
            x509.SubjectAlternativeName(san_list),
            critical=False,
        ).sign(key, hashes.SHA256())

        with open(key_path, "wb") as f:
            f.write(key.private_bytes(
                encoding=serialization.Encoding.PEM,
                format=serialization.PrivateFormat.TraditionalOpenSSL,
                encryption_algorithm=serialization.NoEncryption()
            ))

        with open(cert_path, "wb") as f:
            f.write(cert.public_bytes(serialization.Encoding.PEM))

        return cert_path, key_path
    except Exception:
        return None, None


def get_default_outbound_ip() -> Optional[str]:
    """Determines the local IP address associated with the primary outbound network route."""
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.settimeout(0.5)
        s.connect(("8.8.8.8", 80))
        ip = s.getsockname()[0]
        s.close()
        return ip
    except Exception:
        return None


def get_network_interfaces() -> list[tuple[str, str]]:
    """
    Exhaustively discovers all available network interfaces on the Windows PC:
    Wi-Fi, Ethernet, Windows Mobile Hotspot, USB Tethering, Tailscale/VPN, and Localhost.
    """
    interfaces: list[tuple[str, str]] = []
    seen_ips = set()
    default_ip = get_default_outbound_ip()

    import subprocess
    import os
    import re

    ip_to_label = {}
    try:
        res = subprocess.run(
            ["ipconfig"],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            timeout=1.0,
            encoding="oem",
            errors="ignore",
            creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
        )
        current_adapter = "Réseau"
        for line in res.stdout.splitlines():
            line_str = line.strip()
            if line and not line.startswith(" ") and (line_str.endswith(":") or ":" in line_str):
                header_part = line_str.split(":")[0].strip()
                if header_part:
                    current_adapter = header_part
            elif "IPv4" in line_str or "Adresse IPv4" in line_str or "IP Address" in line_str:
                m = re.search(r"([0-9]{1,3}\.[0-9]{1,3}\.[0-9]{1,3}\.[0-9]{1,3})", line_str)
                if m:
                    found_ip = m.group(1)
                    if not found_ip.startswith("127."):
                        ip_to_label[found_ip] = current_adapter
    except Exception:
        pass

    try:
        hostname = socket.gethostname()
        for item in socket.getaddrinfo(hostname, None, socket.AF_INET):
            ip = item[4][0]
            if ip and not ip.startswith("127.") and ip not in seen_ips:
                seen_ips.add(ip)
                adapter_name = ip_to_label.get(ip, "Network Adapter")
                
                ad_low = adapter_name.lower()
                if any(w in ad_low for w in ["wi-fi", "wireless", "sans fil", "wlan"]):
                    icon = "📶 [Wi-Fi]"
                elif any(w in ad_low for w in ["hotspot", "point d'accès", "ap"]):
                    icon = "📱 [Hotspot]"
                elif any(w in ad_low for w in ["usb", "rndis", "apple mobile"]):
                    icon = "🔌 [USB Tethering]"
                elif any(w in ad_low for w in ["tailscale", "vpn", "wireguard", "tap"]):
                    icon = "🛡️ [VPN / Tailscale]"
                elif any(w in ad_low for w in ["ethernet", "lan", "local"]):
                    icon = "🏢 [Ethernet]"
                else:
                    icon = "🌐 [Network]"

                if ip == default_ip:
                    icon = "⭐ " + icon + " (Active Route)"

                label = f"{icon} {adapter_name} : {ip}"
                interfaces.append((label, ip))
    except Exception:
        pass

    for ip, adapter_name in ip_to_label.items():
        if ip not in seen_ips and not ip.startswith("127."):
            seen_ips.add(ip)
            label = f"🌐 {adapter_name} : {ip}"
            interfaces.append((label, ip))

    interfaces.append(("💻 PC Localhost : 127.0.0.1", "127.0.0.1"))

    def sort_key(item):
        lbl, ip = item
        if ip == default_ip:
            return 0
        if any(w in lbl.lower() for w in ["wi-fi", "sans fil", "wireless", "hotspot"]):
            return 1
        if "usb" in lbl.lower():
            return 2
        if "ethernet" in lbl.lower():
            return 3
        if "127.0.0.1" in ip:
            return 9
        return 4

    interfaces.sort(key=sort_key)
    return interfaces


def get_local_ip_addresses() -> list[str]:
    return [ip for _, ip in get_network_interfaces()]


# Embedded HTML5 Mobile Web Sensor App with Full Gyroscope, Magnetometer, Accelerometer & Geolocation
HTML_MOBILE_SENSOR_APP = """<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0, user-scalable=no">
    <title>Airbus Helicopters - SatCom IMU</title>
    <style>
        * { box-sizing: border-box; margin: 0; padding: 0; }
        body {
            font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif;
            background: #0b1120;
            color: #f8fafc;
            padding: 12px;
            display: flex;
            flex-direction: column;
            align-items: center;
            min-height: 100vh;
        }
        .card {
            background: #1e293b;
            border: 1px solid #334155;
            border-radius: 12px;
            padding: 14px;
            width: 100%;
            max-width: 440px;
            margin-bottom: 10px;
            box-shadow: 0 4px 12px rgba(0,0,0,0.3);
        }
        h1 { color: #38bdf8; font-size: 1.15rem; text-align: center; margin-bottom: 2px; }
        .sub { color: #94a3b8; font-size: 0.75rem; text-align: center; margin-bottom: 10px; }
        .btn {
            background: #0284c7;
            color: #fff;
            border: none;
            border-radius: 8px;
            padding: 14px 18px;
            font-size: 1rem;
            font-weight: bold;
            width: 100%;
            cursor: pointer;
            transition: 0.2s;
            margin-bottom: 8px;
        }
        .btn:active { transform: scale(0.98); }
        .btn-active { background: #059669; }
        .grid {
            display: grid;
            grid-template-columns: repeat(3, 1fr);
            gap: 6px;
            margin-top: 8px;
        }
        .metric-box {
            background: #0f172a;
            border-radius: 8px;
            padding: 8px;
            text-align: center;
        }
        .metric-val { font-size: 1.25rem; font-weight: bold; color: #38bdf8; }
        .metric-lbl { font-size: 0.65rem; color: #94a3b8; text-transform: uppercase; margin-top: 2px; }
        .status-badge {
            display: block;
            padding: 6px 10px;
            border-radius: 6px;
            font-size: 0.75rem;
            font-weight: bold;
            background: #334155;
            color: #94a3b8;
            text-align: center;
            margin: 6px 0;
            word-break: break-all;
        }
        .status-live { background: #065f46; color: #6ee7b7; border: 1px solid #10b981; }
        .status-error { background: #7f1d1d; color: #fca5a5; border: 1px solid #ef4444; }
        .info-row { display: flex; justify-content: space-between; font-size: 0.75rem; color: #94a3b8; margin: 4px 0; }
        .info-val { color: #f8fafc; font-weight: 600; }
        .lang-switch { display: flex; justify-content: center; gap: 6px; margin-bottom: 8px; }
        .lang-btn { background: #334155; border: 1px solid #475569; color: #cbd5e1; padding: 4px 8px; border-radius: 4px; font-size: 0.75rem; cursor: pointer; }
        .lang-btn.active { background: #0284c7; color: white; border-color: #38bdf8; font-weight: bold; }
        .slider-row { margin: 8px 0; }
        .slider-lbl { display: flex; justify-content: space-between; font-size: 0.75rem; color: #cbd5e1; margin-bottom: 2px; }
        input[type=range] { width: 100%; accent-color: #38bdf8; }
        .btn-mini { background: #334155; border: 1px solid #475569; color: #f8fafc; padding: 6px; border-radius: 4px; font-size: 0.75rem; cursor: pointer; }
    </style>
</head>
<body>
    <div class="card">
        <div class="lang-switch">
            <button class="lang-btn active" onclick="setLang('en')">English</button>
            <button class="lang-btn" onclick="setLang('fr')">Français</button>
            <button class="lang-btn" onclick="setLang('ja')">日本語</button>
        </div>
        <h1>AIRBUS HELICOPTERS</h1>
        <div class="sub" id="txtSub">EC135 SatCom IMU & GPS Mobile Streamer</div>
        
        <button id="btnStart" class="btn" onclick="startSensors()">▶ ACTIVATE SENSORS (iOS / Android)</button>
        <div id="statusBadge" class="status-badge">WAITING FOR ACTIVATION</div>
    </div>

    <div class="card">
        <div style="font-weight: bold; color: #38bdf8; font-size: 0.8rem; margin-bottom: 4px;" id="txtOrient">LIVE ATTITUDE STREAM TO PC</div>
        <div class="grid">
            <div class="metric-box">
                <div id="valHdg" class="metric-val">000°</div>
                <div class="metric-lbl" id="lblHdg">Heading (HDG)</div>
            </div>
            <div class="metric-box">
                <div id="valPitch" class="metric-val">+0.0°</div>
                <div class="metric-lbl" id="lblPitch">Pitch</div>
            </div>
            <div class="metric-box">
                <div id="valRoll" class="metric-val">+0.0°</div>
                <div class="metric-lbl" id="lblRoll">Roll</div>
            </div>
        </div>
    </div>

    <div class="card">
        <div style="font-weight: bold; color: #38bdf8; font-size: 0.8rem; margin-bottom: 4px;" id="txtDiag">TRANSMISSION & SENSOR METRICS</div>
        <div class="info-row"><span>Sent Packets (PC) :</span><span id="valPackets" class="info-val">0 (0 Hz)</span></div>
        <div class="info-row"><span>Server Response :</span><span id="valServerResp" class="info-val" style="color: #10b981;">Ready</span></div>
        <div class="info-row"><span>Sensor Engine :</span><span id="valSensorType" class="info-val">Standby</span></div>
        <div class="info-row"><span id="lblWakeLock">Anti-Sleep (Awake) :</span><span id="valWakeLock" class="info-val" style="color: #94a3b8;">Standby</span></div>
        <div class="info-row"><span>GPS Latitude :</span><span id="valLat" class="info-val">--</span></div>
        <div class="info-row"><span>GPS Longitude :</span><span id="valLon" class="info-val">--</span></div>
        <div class="info-row"><span>GPS Altitude :</span><span id="valAlt" class="info-val">-- m</span></div>
    </div>

    <!-- Manual Test Controls (Allows testing communication immediately) -->
    <div class="card">
        <div style="display: flex; justify-content: space-between; align-items: center; margin-bottom: 6px;">
            <span style="font-weight: bold; color: #f59e0b; font-size: 0.8rem;">🛠️ MANUAL TEST CONTROLS</span>
            <button class="btn-mini" onclick="toggleManualMode()" id="btnManualToggle">Enable Manual Sliders</button>
        </div>
        <div id="manualControls" style="display: none; margin-top: 8px;">
            <div class="slider-row">
                <div class="slider-lbl"><span>Heading (Cap)</span><span id="lblManHdg">0°</span></div>
                <input type="range" id="rngHdg" min="0" max="360" value="0" oninput="onManualInput()">
            </div>
            <div class="slider-row">
                <div class="slider-lbl"><span>Pitch (Tangage)</span><span id="lblManPitch">0°</span></div>
                <input type="range" id="rngPitch" min="-45" max="45" value="0" oninput="onManualInput()">
            </div>
            <div class="slider-row">
                <div class="slider-lbl"><span>Roll (Roulis)</span><span id="lblManRoll">0°</span></div>
                <input type="range" id="rngRoll" min="-60" max="60" value="0" oninput="onManualInput()">
            </div>
            <div style="display: grid; grid-template-columns: repeat(3, 1fr); gap: 4px; margin-top: 6px;">
                <button class="btn-mini" onclick="setPreset(0,0,0)">Level (0°)</button>
                <button class="btn-mini" onclick="setPreset(90,5,15)">Turn 90°</button>
                <button class="btn-mini" onclick="setPreset(180,-10,-20)">Turn 180°</button>
            </div>
        </div>
    </div>

    <script>
        let isStreaming = false;
        let isManual = false;
        let hdg = 0, pitch = 0, roll = 0;
        let lat = null, lon = null, alt = null;
        let packetCount = 0;
        let lastCount = 0;
        let streamTimer = null;
        let currentLang = 'en';
        let sensorEventsCount = 0;

        let wakeLock = null;
        let isWakeLockActive = false;
        let fallbackVideo = null;

        const i18n = {
            en: {
                start: "▶ ACTIVATE SENSORS (iOS / Android)",
                live: "✔ SENSORS ACTIVE & STREAMING (20 Hz)",
                wait: "WAITING FOR ACTIVATION",
                connected: "🟢 CONNECTED TO PC - STREAMING (20 Hz)",
                permErr: "❌ Sensor permission denied by browser",
                orient: "LIVE ATTITUDE STREAM TO PC",
                hdg: "Heading (HDG)", pitch: "Pitch", roll: "Roll",
                wakeLbl: "Anti-Sleep (Awake) :",
                wakeActive: "Active (Screen Kept On)",
                wakeStandby: "Standby",
            },
            fr: {
                start: "▶ ACTIVER LES CAPTEURS (iOS / Android)",
                live: "✔ CAPTEURS ACTIFS & ENVOI (20 Hz)",
                wait: "EN ATTENTE D'ACTIVATION",
                connected: "🟢 CONNECTÉ AU PC - ENVOI EN COURS (20 Hz)",
                permErr: "❌ Permission capteurs refusée par le navigateur",
                orient: "ORIENTATION TRANSMIS AU PC",
                hdg: "Cap (HDG)", pitch: "Tangage", roll: "Roulis",
                wakeLbl: "Anti-Veille (Écran) :",
                wakeActive: "Actif (Écran allumé)",
                wakeStandby: "En veille",
            },
            ja: {
                start: "▶ センサーを有効化 (iOS / Android)",
                live: "✔ センサー稼働中・リアルタイム送信 (20 Hz)",
                wait: "有効化待機中",
                connected: "🟢 PC接続完了 - リアルタイム送信中 (20 Hz)",
                permErr: "❌ ブラウザのセンサー許可が拒否されました",
                orient: "PC送信中の姿勢データ",
                hdg: "方位 (HDG)", pitch: "ピッチ", roll: "ロール",
                wakeLbl: "画面スリープ防止 :",
                wakeActive: "有効 (点灯維持中)",
                wakeStandby: "待機中",
            }
        };

        async function requestNativeWakeLock() {
            if ('wakeLock' in navigator && typeof navigator.wakeLock.request === 'function') {
                try {
                    wakeLock = await navigator.wakeLock.request('screen');
                    wakeLock.addEventListener('release', () => {
                        console.log('Screen Wake Lock released');
                        isWakeLockActive = false;
                        updateWakeLockUI(false);
                    });
                    console.log('Native Screen Wake Lock acquired successfully');
                    isWakeLockActive = true;
                    updateWakeLockUI(true, 'Screen WakeLock API');
                    return true;
                } catch (err) {
                    console.warn('Native Wake Lock request failed:', err);
                    isWakeLockActive = false;
                    updateWakeLockUI(false);
                    return false;
                }
            }
            return false;
        }

        async function enableVideoWakeLockFallback() {
            try {
                if (!fallbackVideo) {
                    fallbackVideo = document.createElement('video');
                    fallbackVideo.setAttribute('playsinline', '');
                    fallbackVideo.setAttribute('muted', '');
                    fallbackVideo.setAttribute('loop', '');
                    fallbackVideo.muted = true;
                    fallbackVideo.loop = true;
                    fallbackVideo.style.position = 'fixed';
                    fallbackVideo.style.top = '-1000px';
                    fallbackVideo.style.left = '-1000px';
                    fallbackVideo.style.width = '1px';
                    fallbackVideo.style.height = '1px';
                    fallbackVideo.style.opacity = '0';
                    fallbackVideo.style.pointerEvents = 'none';
                    document.body.appendChild(fallbackVideo);

                    const canvas = document.createElement('canvas');
                    canvas.width = 4;
                    canvas.height = 4;
                    const ctx = canvas.getContext('2d');
                    ctx.fillStyle = '#000000';
                    ctx.fillRect(0, 0, 4, 4);

                    if (canvas.captureStream) {
                        fallbackVideo.srcObject = canvas.captureStream(1);
                    }
                }
                await fallbackVideo.play();
                isWakeLockActive = true;
                updateWakeLockUI(true, 'Media Playback Loop');
                return true;
            } catch (e) {
                console.warn('Video wake lock fallback failed:', e);
                return false;
            }
        }

        async function activateWakeLock() {
            const ok = await requestNativeWakeLock();
            if (!ok) {
                await enableVideoWakeLockFallback();
            }
        }

        function updateWakeLockUI(active, method = '') {
            const el = document.getElementById('valWakeLock');
            if (!el) return;
            const d = i18n[currentLang];
            if (active) {
                el.textContent = '☀️ ' + (d.wakeActive || 'Active') + (method ? ' [' + method + ']' : '');
                el.style.color = '#10b981';
            } else {
                el.textContent = d.wakeStandby || 'Standby';
                el.style.color = '#94a3b8';
            }
        }

        document.addEventListener('visibilitychange', async () => {
            if (document.visibilityState === 'visible' && isStreaming) {
                if (!wakeLock || wakeLock.released) {
                    await activateWakeLock();
                }
            }
        });

        function setLang(lang) {
            currentLang = lang;
            document.querySelectorAll('.lang-btn').forEach(b => b.classList.remove('active'));
            event.target.classList.add('active');
            const d = i18n[lang];
            if (!isStreaming) {
                document.getElementById('btnStart').textContent = d.start;
                document.getElementById('statusBadge').textContent = d.wait;
            }
            document.getElementById('txtOrient').textContent = d.orient;
            document.getElementById('lblHdg').textContent = d.hdg;
            document.getElementById('lblPitch').textContent = d.pitch;
            document.getElementById('lblRoll').textContent = d.roll;
            const lblWk = document.getElementById('lblWakeLock');
            if (lblWk) lblWk.textContent = d.wakeLbl;
            updateWakeLockUI(isWakeLockActive);
        }

        setInterval(() => {
            const hz = packetCount - lastCount;
            document.getElementById('valPackets').textContent = packetCount + ' pkts (' + hz + ' Hz)';
            lastCount = packetCount;
        }, 1000);

        function updateUI() {
            document.getElementById('valHdg').textContent = Math.round((hdg + 360) % 360).toString().padStart(3, '0') + '°';
            document.getElementById('valPitch').textContent = (pitch >= 0 ? '+' : '') + pitch.toFixed(1) + '°';
            document.getElementById('valRoll').textContent = (roll >= 0 ? '+' : '') + roll.toFixed(1) + '°';
        }

        function toggleManualMode() {
            isManual = !isManual;
            const pnl = document.getElementById('manualControls');
            const btn = document.getElementById('btnManualToggle');
            if (isManual) {
                pnl.style.display = 'block';
                btn.textContent = 'Disable Manual Sliders';
                document.getElementById('valSensorType').textContent = 'Manual Sliders Override';
                if (!isStreaming) startSensors();
            } else {
                pnl.style.display = 'none';
                btn.textContent = 'Enable Manual Sliders';
            }
        }

        function onManualInput() {
            if (!isManual) return;
            hdg = parseFloat(document.getElementById('rngHdg').value);
            pitch = parseFloat(document.getElementById('rngPitch').value);
            roll = parseFloat(document.getElementById('rngRoll').value);
            document.getElementById('lblManHdg').textContent = hdg + '°';
            document.getElementById('lblManPitch').textContent = (pitch >= 0 ? '+' : '') + pitch + '°';
            document.getElementById('lblManRoll').textContent = (roll >= 0 ? '+' : '') + roll + '°';
            updateUI();
        }

        function setPreset(h, p, r) {
            document.getElementById('rngHdg').value = h;
            document.getElementById('rngPitch').value = p;
            document.getElementById('rngRoll').value = r;
            onManualInput();
        }

        let activeSensorMode = null; // 'IOS_COMPASS', 'ABSOLUTE_GYRO', 'GENERIC_SENSOR', 'RELATIVE_GYRO', 'ACCEL'

        function startSensors() {
            const btn = document.getElementById('btnStart');
            const badge = document.getElementById('statusBadge');
            const d = i18n[currentLang];

            // 1. High-priority Absolute Orientation (Android Chrome / Firefox Mobile)
            function handleAbsoluteOrientation(e) {
                sensorEventsCount++;
                if (isManual) return;
                if (e.alpha !== null && e.alpha !== undefined) {
                    activeSensorMode = 'ABSOLUTE_GYRO';
                    hdg = (360 - e.alpha) % 360;
                    if (e.beta !== null && e.beta !== undefined) pitch = e.beta;
                    if (e.gamma !== null && e.gamma !== undefined) roll = e.gamma;
                    document.getElementById('valSensorType').textContent = '🧭 Absolute Gyro (North)';
                    updateUI();
                }
            }

            // 2. Standard Orientation (iOS Safari or Relative Fallback)
            function handleStandardOrientation(e) {
                sensorEventsCount++;
                if (isManual) return;

                // Priority A: iOS Compass True North
                if (typeof e.webkitCompassHeading !== 'undefined' && e.webkitCompassHeading !== null) {
                    activeSensorMode = 'IOS_COMPASS';
                    hdg = e.webkitCompassHeading;
                    if (e.beta !== null && e.beta !== undefined) pitch = e.beta;
                    if (e.gamma !== null && e.gamma !== undefined) roll = e.gamma;
                    document.getElementById('valSensorType').textContent = '🧭 iOS Compass (North)';
                    updateUI();
                    return;
                }

                // If absolute orientation is already locked, ignore relative gyro to prevent flickering/jumping
                if (activeSensorMode === 'ABSOLUTE_GYRO' || activeSensorMode === 'IOS_COMPASS' || activeSensorMode === 'GENERIC_SENSOR') {
                    return;
                }

                // Priority B: Relative orientation
                if (e.alpha !== null && e.alpha !== undefined) {
                    activeSensorMode = 'RELATIVE_GYRO';
                    hdg = (360 - e.alpha) % 360;
                    if (e.beta !== null && e.beta !== undefined) pitch = e.beta;
                    if (e.gamma !== null && e.gamma !== undefined) roll = e.gamma;
                    document.getElementById('valSensorType').textContent = '🧭 Gyroscope (Relative)';
                    updateUI();
                }
            }

            // 3. Accelerometer Gravity Fallback (for pitch & roll if no orientation events)
            function handleMotion(e) {
                if (isManual) return;
                if (activeSensorMode !== null) return; // Orientation is already handling pitch/roll

                if (e.accelerationIncludingGravity) {
                    const ax = e.accelerationIncludingGravity.x || 0;
                    const ay = e.accelerationIncludingGravity.y || 0;
                    const az = e.accelerationIncludingGravity.z || 0;
                    if (ax !== 0 || ay !== 0 || az !== 0) {
                        pitch = Math.atan2(ay, Math.sqrt(ax * ax + az * az)) * (180 / Math.PI);
                        roll = Math.atan2(-ax, az) * (180 / Math.PI);
                        document.getElementById('valSensorType').textContent = '🧭 Accelerometer Gravity (Active)';
                        updateUI();
                    }
                }
            }

            function attachListeners() {
                window.addEventListener('deviceorientationabsolute', handleAbsoluteOrientation, false);
                window.addEventListener('deviceorientation', handleStandardOrientation, false);
                window.addEventListener('devicemotion', handleMotion, false);
            }

            // iOS 13+ synchronous permission request
            if (typeof DeviceOrientationEvent !== 'undefined' && typeof DeviceOrientationEvent.requestPermission === 'function') {
                DeviceOrientationEvent.requestPermission().then(res => {
                    if (res === 'granted') {
                        attachListeners();
                    }
                }).catch(e => console.warn(e));
            } else {
                attachListeners();
            }

            if (typeof DeviceMotionEvent !== 'undefined' && typeof DeviceMotionEvent.requestPermission === 'function') {
                DeviceMotionEvent.requestPermission().then(res => {
                    if (res === 'granted') {
                        window.addEventListener('devicemotion', handleMotion, false);
                    }
                }).catch(e => console.warn(e));
            }

            // Geolocation (Fast coarse fix + continuous high-accuracy tracking)
            if ('geolocation' in navigator) {
                try {
                    // 1. Immediate fast coarse fix (network / Wi-Fi / cell tower)
                    navigator.geolocation.getCurrentPosition((pos) => {
                        if (pos && pos.coords) {
                            lat = pos.coords.latitude;
                            lon = pos.coords.longitude;
                            if (pos.coords.altitude !== null && !isNaN(pos.coords.altitude)) alt = pos.coords.altitude;
                            document.getElementById('valLat').textContent = lat.toFixed(5) + '°';
                            document.getElementById('valLon').textContent = lon.toFixed(5) + '°';
                            document.getElementById('valAlt').textContent = (alt !== null ? alt.toFixed(1) + ' m' : '0.0 m');
                            updateUI();
                        }
                    }, (err) => {
                        console.warn('Fast GPS err:', err);
                    }, { enableHighAccuracy: false, maximumAge: 60000, timeout: 10000 });

                    // 2. Continuous precision satellite tracking
                    navigator.geolocation.watchPosition((pos) => {
                        if (pos && pos.coords) {
                            lat = pos.coords.latitude;
                            lon = pos.coords.longitude;
                            if (pos.coords.altitude !== null && !isNaN(pos.coords.altitude)) alt = pos.coords.altitude;
                            if (pos.coords.heading !== null && !isNaN(pos.coords.heading) && pos.coords.heading >= 0) {
                                if (activeSensorMode === null || hdg === 0) hdg = pos.coords.heading;
                            }
                            document.getElementById('valLat').textContent = lat.toFixed(5) + '°';
                            document.getElementById('valLon').textContent = lon.toFixed(5) + '°';
                            document.getElementById('valAlt').textContent = (alt !== null ? alt.toFixed(1) + ' m' : '0.0 m');
                            updateUI();
                        }
                    }, (err) => {
                        console.warn('High precision GPS err:', err);
                        if (lat === null) {
                            if (err.code === 1) document.getElementById('valLat').textContent = 'Permission Denied';
                            else if (err.code === 2) document.getElementById('valLat').textContent = 'Position Unavailable';
                            else if (err.code === 3) document.getElementById('valLat').textContent = 'GPS Acquiring Fix...';
                        }
                    }, { enableHighAccuracy: true, maximumAge: 5000, timeout: 30000 });
                } catch (e) {
                    console.warn('Geolocation exception:', e);
                }
            }

            isStreaming = true;
            btn.textContent = d.live;
            btn.className = "btn btn-active";
            badge.className = "status-badge status-live";
            badge.textContent = d.connected;

            // Automatically lock screen awake to prevent sleep / heading interruption
            activateWakeLock();

            if (streamTimer) clearInterval(streamTimer);
            streamTimer = setInterval(sendTelemetry, 50); // 20 Hz
        }

        function sendTelemetry() {
            if (!isStreaming) return;
            const payload = {
                heading: hdg,
                pitch: pitch,
                roll: roll,
                lat: lat,
                lon: lon,
                alt_m: alt,
                timestamp: Date.now() / 1000
            };

            fetch('/telemetry', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify(payload)
            }).then((res) => {
                if (res.ok) {
                    packetCount++;
                    document.getElementById('valServerResp').textContent = '🟢 200 OK (' + packetCount + ')';
                    document.getElementById('valServerResp').style.color = '#10b981';
                } else {
                    document.getElementById('valServerResp').textContent = '⚠️ HTTP ' + res.status;
                    document.getElementById('valServerResp').style.color = '#f59e0b';
                }
            }).catch((err) => {
                document.getElementById('valServerResp').textContent = '❌ ' + err.message;
                document.getElementById('valServerResp').style.color = '#ef4444';
            });
        }
    </script>
</body>
</html>
"""


class _ThreadedHTTPServer(socketserver.ThreadingMixIn, HTTPServer):
    daemon_threads = True
    allow_reuse_address = True


class _TelemetryHTTPHandler(BaseHTTPRequestHandler):
    def log_message(self, format, *args):
        pass

    def do_OPTIONS(self):
        self.send_response(200)
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type, Authorization, X-Requested-With")
        self.end_headers()

    def do_GET(self):
        if self.path == "/" or self.path.startswith("/index"):
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Access-Control-Allow-Origin", "*")
            self.end_headers()
            self.wfile.write(HTML_MOBILE_SENSOR_APP.encode("utf-8"))
        elif self.path == "/ping" or self.path == "/health":
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Access-Control-Allow-Origin", "*")
            self.end_headers()
            self.wfile.write(b'{"status":"ok","server":"Helicopter SatCom Bench"}')
        else:
            self.send_response(404)
            self.end_headers()

    def do_POST(self):
        if self.path == "/telemetry":
            content_len = int(self.headers.get("Content-Length", 0))
            post_body = self.rfile.read(content_len)
            try:
                data = json.loads(post_body.decode("utf-8"))
                receiver = getattr(self.server, "receiver", None)
                if receiver:
                    receiver._handle_parsed_dict(data)
            except Exception:
                pass
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Access-Control-Allow-Origin", "*")
            self.end_headers()
            self.wfile.write(b'{"status":"ok"}')
        else:
            self.send_response(404)
            self.end_headers()


class MobileTelemetryReceiver:
    def __init__(self, telemetry_mgr: TelemetryManager):
        self.telemetry_mgr = telemetry_mgr
        self.is_running = False
        self.mode = "WEB"  # "WEB", "UDP", "BLUETOOTH_SERIAL"
        self.http_port = 8443
        self.use_https = True
        self.udp_port = 5555
        self.serial_port = "COM4"
        self.baudrate = 115200

        # Tare / Mounting Offset Calibration
        self.offset_heading = 0.0
        self.offset_pitch = 0.0
        self.offset_roll = 0.0

        # Attitude Smoother (Circular EMA anti-jitter filter)
        self.smoother = AttitudeSmoother(alpha=0.20)

        # Threading & Servers
        self._worker_thread: Optional[threading.Thread] = None
        self._http_server: Optional[_ThreadedHTTPServer] = None
        self._socket: Optional[socket.socket] = None
        self._serial: Optional[serial.Serial] = None

        # Callbacks
        self.on_status_change: Optional[Callable[[str, bool], None]] = None
        self.packet_count = 0
        self._last_packet_time = 0.0

    def set_smoothing_level(self, level: str):
        """Sets the responsiveness vs smoothing of the attitude filter."""
        lvl = level.upper()
        if lvl in ["RAW", "OFF", "BRUT"]:
            self.smoother.set_alpha(1.0)
        elif lvl in ["LOW", "FAIBLE"]:
            self.smoother.set_alpha(0.45)
        elif lvl in ["MEDIUM", "MOYEN"]:
            self.smoother.set_alpha(0.20)
        elif lvl in ["HIGH", "FORT"]:
            self.smoother.set_alpha(0.08)

    def start_web_server(self, port: int = 8443, use_https: bool = True):
        self.stop()
        self.mode = "WEB"
        self.http_port = port
        self.use_https = use_https
        self.is_running = True
        self.packet_count = 0

        self._worker_thread = threading.Thread(target=self._web_worker_loop, daemon=True)
        self._worker_thread.start()

    def start_udp_listener(self, port: int = 5555):
        self.stop()
        self.mode = "UDP"
        self.udp_port = port
        self.is_running = True
        self.packet_count = 0

        self._worker_thread = threading.Thread(target=self._udp_worker_loop, daemon=True)
        self._worker_thread.start()

    def start_serial_listener(self, port_name: str, baudrate: int = 115200):
        if not SERIAL_AVAILABLE:
            if self.on_status_change:
                self.on_status_change("pyserial not available", False)
            return

        self.stop()
        self.mode = "BLUETOOTH_SERIAL"
        self.serial_port = port_name
        self.baudrate = baudrate
        self.is_running = True
        self.packet_count = 0

        self._worker_thread = threading.Thread(target=self._serial_worker_loop, daemon=True)
        self._worker_thread.start()

    def stop(self):
        self.is_running = False
        srv = self._http_server
        self._http_server = None
        if srv:
            try:
                threading.Thread(target=srv.shutdown, daemon=True).start()
                srv.server_close()
            except Exception:
                pass

        if self._socket:
            try:
                self._socket.close()
            except Exception:
                pass
            self._socket = None

        if self._serial:
            try:
                self._serial.close()
            except Exception:
                pass
            self._serial = None

        if self._worker_thread and self._worker_thread.is_alive():
            self._worker_thread.join(timeout=0.3)
        self._worker_thread = None

        if self.on_status_change:
            self.on_status_change(t("badge_state_stopped"), False)

    def tare_calibration(self):
        state = self.telemetry_mgr.get_state()
        self.offset_heading = state.heading_deg
        self.offset_pitch = state.pitch_deg
        self.offset_roll = state.roll_deg

    def reset_tare(self):
        self.offset_heading = 0.0
        self.offset_pitch = 0.0
        self.offset_roll = 0.0

    def run_network_diagnostics(self) -> dict:
        results = {
            "web_server_active": self.is_running and self.mode == "WEB",
            "port": self.http_port,
            "use_https": self.use_https,
            "loopback_test": False,
            "interfaces": get_network_interfaces(),
            "recommendations": []
        }

        if results["web_server_active"]:
            try:
                proto = "https" if self.use_https else "http"
                url = f"{proto}://127.0.0.1:{self.http_port}/health"
                ctx = ssl._create_unverified_context() if self.use_https else None
                req = urllib.request.Request(url, headers={"User-Agent": "BenchDiag/1.0"})
                with urllib.request.urlopen(req, timeout=1.0, context=ctx) as resp:
                    if resp.status == 200:
                        results["loopback_test"] = True
            except Exception as e:
                results["loopback_error"] = str(e)

        if not results["loopback_test"] and results["web_server_active"]:
            results["recommendations"].append(
                "❌ Local web server loopback failed. Check if port " + str(self.http_port) + " is already occupied by another software."
            )
        else:
            proto_label = "HTTPS (Secure SSL)" if self.use_https else "HTTP"
            results["recommendations"].append(
                f"✔ Local Web Service is listening and responding properly ({proto_label}) on 0.0.0.0:{self.http_port}"
            )

        results["recommendations"].append(
            "💡 <b>Corporate Wi-Fi AP Isolation</b>: Corporate or guest Wi-Fi networks usually isolate client devices from seeing each other. "
            "To bypass this restriction, enable <b>Windows Mobile Hotspot (Point d'accès mobile)</b> on your PC and connect the phone directly to it, or use <b>Phone USB Tethering (Partage de connexion USB)</b>."
        )
        results["recommendations"].append(
            "💡 <b>Windows Firewall</b>: Ensure Python is allowed in Windows Defender Firewall rules for Private and Public networks."
        )
        results["recommendations"].append(
            "💡 <b>iOS / Android Permissions</b>: Ensure you tap 'ACTIVATE SENSORS' on the smartphone web page and allow motion/orientation permissions."
        )

        return results

    def _web_worker_loop(self):
        try:
            self._http_server = _ThreadedHTTPServer(("0.0.0.0", self.http_port), _TelemetryHTTPHandler)
            self._http_server.receiver = self

            if self.use_https:
                cert_file, key_file = ensure_ssl_certificate()
                if cert_file and key_file:
                    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
                    context.load_cert_chain(certfile=cert_file, keyfile=key_file)
                    self._http_server.socket = context.wrap_socket(self._http_server.socket, server_side=True)
                    proto_str = "HTTPS (SSL Enabled)"
                else:
                    proto_str = "HTTP (SSL Certificate Unavailable)"
                    self.use_https = False
            else:
                proto_str = "HTTP"

            if self.on_status_change:
                self.on_status_change(f"{proto_str} Server Active on port {self.http_port} (0.0.0.0)", True)
            self._http_server.serve_forever(poll_interval=0.2)
        except Exception as e:
            self.is_running = False
            if self.on_status_change:
                self.on_status_change(f"Web Error: {e}", False)

    def _udp_worker_loop(self):
        try:
            self._socket = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            self._socket.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            self._socket.bind(("0.0.0.0", self.udp_port))
            self._socket.setblocking(False)
            if self.on_status_change:
                self.on_status_change(f"Listening UDP :{self.udp_port}", True)
        except Exception as e:
            self.is_running = False
            if self.on_status_change:
                self.on_status_change(f"UDP Error: {e}", False)
            return

        while self.is_running:
            try:
                ready = select.select([self._socket], [], [], 0.2)
                if ready[0]:
                    data, addr = self._socket.recvfrom(8192)
                    self._parse_raw_telemetry(data.decode('utf-8', errors='ignore'))
            except Exception:
                pass

    def _serial_worker_loop(self):
        try:
            self._serial = serial.Serial(self.serial_port, self.baudrate, timeout=0.2)
            if self.on_status_change:
                self.on_status_change(f"Connected to {self.serial_port}", True)
        except Exception as e:
            self.is_running = False
            if self.on_status_change:
                self.on_status_change(f"Serial Error: {e}", False)
            return

        while self.is_running and self._serial and self._serial.is_open:
            try:
                line = self._serial.readline().decode('utf-8', errors='ignore').strip()
                if line:
                    self._parse_raw_telemetry(line)
            except Exception:
                pass

    def _handle_parsed_dict(self, data: dict):
        self.packet_count += 1
        self._last_packet_time = time.time()

        raw_hdg = data.get("heading", data.get("yaw"))
        raw_pitch = data.get("pitch")
        raw_roll = data.get("roll")

        lat = data.get("lat", data.get("latitude"))
        lon = data.get("lon", data.get("longitude"))
        alt = data.get("alt", data.get("alt_m", data.get("altitude")))

        # Support Sensor Logger array payload: [{"name": "location", "values": {...}}, ...]
        if "payload" in data and isinstance(data["payload"], list):
            for item in data["payload"]:
                if isinstance(item, dict):
                    vals = item.get("values", {})
                    name = str(item.get("name", "")).lower()
                    if any(k in name for k in ("location", "gps")):
                        if lat is None: lat = vals.get("latitude", vals.get("lat"))
                        if lon is None: lon = vals.get("longitude", vals.get("lon"))
                        if alt is None: alt = vals.get("altitude", vals.get("alt"))
                    elif any(k in name for k in ("orientation", "attitude")):
                        if raw_hdg is None: raw_hdg = vals.get("yaw", vals.get("heading"))
                        if raw_pitch is None: raw_pitch = vals.get("pitch")
                        if raw_roll is None: raw_roll = vals.get("roll")

        # Support nested "values" dict (Sensor Logger / HyperIMU)
        elif "values" in data and isinstance(data["values"], dict):
            vals = data["values"]
            name = str(data.get("name", "")).lower()
            if any(k in name for k in ("location", "gps")):
                if lat is None: lat = vals.get("latitude", vals.get("lat"))
                if lon is None: lon = vals.get("longitude", vals.get("lon"))
                if alt is None: alt = vals.get("altitude", vals.get("alt"))
            elif any(k in name for k in ("orientation", "attitude")):
                if raw_hdg is None: raw_hdg = vals.get("yaw", vals.get("heading"))
                if raw_pitch is None: raw_pitch = vals.get("pitch")
                if raw_roll is None: raw_roll = vals.get("roll")
            else:
                if lat is None: lat = vals.get("latitude", vals.get("lat"))
                if lon is None: lon = vals.get("longitude", vals.get("lon"))
                if alt is None: alt = vals.get("altitude", vals.get("alt"))
                if raw_hdg is None: raw_hdg = vals.get("yaw", vals.get("heading"))
                if raw_pitch is None: raw_pitch = vals.get("pitch")
                if raw_roll is None: raw_roll = vals.get("roll")

        current_state = self.telemetry_mgr.get_state()

        # Safely convert attitude floats
        f_hdg = float(raw_hdg) if raw_hdg is not None else current_state.heading_deg
        f_pitch = float(raw_pitch) if raw_pitch is not None else current_state.pitch_deg
        f_roll = float(raw_roll) if raw_roll is not None else current_state.roll_deg

        # Apply Tare calibration offsets
        corr_hdg = (f_hdg - self.offset_heading) % 360.0
        corr_pitch = f_pitch - self.offset_pitch
        corr_roll = f_roll - self.offset_roll

        # Apply Attitude Anti-Jitter Smoothing Filter
        smooth_hdg, smooth_pitch, smooth_roll = self.smoother.filter(corr_hdg, corr_pitch, corr_roll)

        new_lat = float(lat) if (lat is not None and str(lat).strip() not in ("", "--", "None", "null")) else current_state.lat
        new_lon = float(lon) if (lon is not None and str(lon).strip() not in ("", "--", "None", "null")) else current_state.lon
        new_alt = float(alt) if (alt is not None and str(alt).strip() not in ("", "--", "None", "null")) else current_state.alt_m

        self.telemetry_mgr.update_manual(
            heading=smooth_hdg,
            pitch=smooth_pitch,
            roll=smooth_roll,
            lat=new_lat,
            lon=new_lon,
            alt_m=new_alt
        )

    def _parse_nmea_sentence(self, line: str) -> Optional[dict]:
        """Parses standard GPS NMEA sentences ($GPGGA, $GNGGA, $GPRMC, $GNRMC)."""
        parts = line.strip().split("*")[0].split(",")
        if len(parts) < 6:
            return None
        sentence = parts[0].upper()
        res = {}
        try:
            if sentence.endswith("GGA") and len(parts) >= 10:
                raw_lat, lat_dir = parts[2], parts[3].upper()
                raw_lon, lon_dir = parts[4], parts[5].upper()
                alt_str = parts[9]
                if raw_lat and len(raw_lat) >= 4 and lat_dir in ("N", "S"):
                    deg = float(raw_lat[:2])
                    minutes = float(raw_lat[2:])
                    res["lat"] = (deg + minutes / 60.0) * (-1 if lat_dir == "S" else 1)
                if raw_lon and len(raw_lon) >= 5 and lon_dir in ("E", "W"):
                    deg = float(raw_lon[:3])
                    minutes = float(raw_lon[3:])
                    res["lon"] = (deg + minutes / 60.0) * (-1 if lon_dir == "W" else 1)
                if alt_str:
                    res["alt"] = float(alt_str)
                return res if "lat" in res else None

            elif sentence.endswith("RMC") and len(parts) >= 9:
                if parts[2].upper() == "A":  # Status Active
                    raw_lat, lat_dir = parts[3], parts[4].upper()
                    raw_lon, lon_dir = parts[5], parts[6].upper()
                    track_str = parts[8]
                    if raw_lat and len(raw_lat) >= 4 and lat_dir in ("N", "S"):
                        deg = float(raw_lat[:2])
                        minutes = float(raw_lat[2:])
                        res["lat"] = (deg + minutes / 60.0) * (-1 if lat_dir == "S" else 1)
                    if raw_lon and len(raw_lon) >= 5 and lon_dir in ("E", "W"):
                        deg = float(raw_lon[:3])
                        minutes = float(raw_lon[3:])
                        res["lon"] = (deg + minutes / 60.0) * (-1 if lon_dir == "W" else 1)
                    if track_str:
                        res["heading"] = float(track_str)
                    return res if "lat" in res else None
        except Exception:
            return None
        return None

    def _parse_raw_telemetry(self, raw_str: str):
        if not raw_str:
            return

        s_clean = raw_str.strip()
        if s_clean.startswith("$GP") or s_clean.startswith("$GN"):
            nmea_d = self._parse_nmea_sentence(s_clean)
            if nmea_d:
                self._handle_parsed_dict(nmea_d)
                return

        if s_clean.startswith("{") and s_clean.endswith("}"):
            try:
                data = json.loads(s_clean)
                self._handle_parsed_dict(data)
                return
            except Exception:
                pass

        parts = [p.strip() for p in s_clean.replace(";", ",").split(",")]
        if len(parts) >= 3:
            try:
                d = {
                    "heading": float(parts[0]),
                    "pitch": float(parts[1]),
                    "roll": float(parts[2])
                }
                if len(parts) >= 5:
                    d["lat"] = float(parts[3])
                    d["lon"] = float(parts[4])
                if len(parts) >= 6:
                    d["alt"] = float(parts[5])
                self._handle_parsed_dict(d)
            except ValueError:
                pass
