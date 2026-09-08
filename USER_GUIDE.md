# Comprehensive User Guide — Helicopter SatCom Benchmark & Qualification Suite (EC135)

This document provides full technical and operational instructions for installation, configuration, ground bench testing, flight trials, and data analysis for the embedded helicopter satellite connectivity benchmark suite.

---

## Table of Contents

1. [Overview & Objectives](#1-overview--objectives)
2. [Prerequisites & Installation](#2-prerequisites--installation)
3. [Graphical Interface (GUI), Themes & Internationalization (i18n)](#3-graphical-interface-gui-themes--internationalization-i18n)
4. [Mobile Live Telemetry & Smartphone Pairing (iOS & Android)](#4-mobile-live-telemetry--smartphone-pairing-ios--android)
5. [Integrated Network Diagnostics Tool](#5-integrated-network-diagnostics-tool)
6. [Attitude Control & Flight Profile Simulator](#6-attitude-control--flight-profile-simulator)
7. [Orbital Tracking & Physical Masking Models](#7-orbital-tracking--physical-masking-models)
8. [Network Benchmarks (Dedicated SatCom Adapter, iperf3 & Pure Python)](#8-network-benchmarks-dedicated-satcom-adapter-iperf3--pure-python)
9. [Session Recording & Export Formats (v1 Legacy & v2 Consolidated)](#9-session-recording--export-formats-v1-legacy--v2-consolidated)
10. [Standalone Packaging & Zero-Dependency Distribution](#10-standalone-packaging--zero-dependency-distribution)
11. [Command-Line Mode (CLI / Headless)](#11-command-line-mode-cli--headless)
12. [Troubleshooting & Frequently Asked Questions (FAQ)](#12-troubleshooting--frequently-asked-questions-faq)

---

## 1. Overview & Objectives

The **Helicopter SatCom Benchmark & Orientation Qualifier (EC135)** is an engineering software suite designed to measure, correlate, and qualify the radio-frequency performance of an onboard satellite communication link (e.g. Starlink, OneWeb, Iridium NEXT, GPS) with the 3D dynamic attitude of the aircraft:

- **Aircraft 3D Attitude**: Heading ($0-360^\circ$), Pitch ($\pm 45^\circ$), Roll ($\pm 60^\circ$).
- **Constellation Orbital Tracking**: Real-time topocentric ephemeris calculations via *Skyfield* and CelesTrak TLEs.
- **Real-Time Network Telemetry**: Throughput (Mbps), RTT ping latency (ms), jitter (ms), packet loss (%), and TCP retransmissions.
- **Physical Obstruction Models**: Main rotor disk blockage ($\text{El} \ge 60^\circ$), tail boom / empennage masking, and fuselage horizon cutoffs.

---

## 2. Prerequisites & Installation

### System Requirements
- **Operating System**: Windows 10 / 11 (64-bit)
- **Python**: Version 3.10 or higher (or standalone portable packaged bundle)
- **Network**: Wi-Fi / Hotspot for smartphone telemetry stream, and active network connection to target benchmark server.

### Installation Steps

```powershell
# 1. Create a virtual environment (recommended)
python -m venv .venv
.\.venv\Scripts\Activate.ps1

# 2. Install dependencies
pip install -r requirements.txt
```

> [!NOTE]
> The standalone `iperf3.exe` executable and `cygwin1.dll` library are pre-bundled at the project root. No system-wide cygwin installation or administrator privileges are required.

---

## 3. Graphical Interface (GUI), Themes & Internationalization (i18n)

Start the interactive dashboard:

```powershell
python main.py
```

### 🌍 Live Internationalization (English, French, Japanese)
The application supports on-the-fly language switching without restarting:
- **English (Default)**
- **Français**
- **Japanese (日本語)**

Selecting a language from the top-right dropdown instantly updates all tabs, sliders, charts, control panels, log messages, and diagnostics.

### ☀️ Day Mode / 🌙 Night Mode
Switch between visual themes with the header toggle button:
- **Night Mode (Dark Cockpit)**: Dark blue theme (`#0b1120` / `#0f172a`) preventing eye strain in cockpits or darkened flight test laboratories.
- **Day Mode (High Contrast Light)**: Crisp high-contrast daylight theme (`#f1f5f9` / `#ffffff`) optimized for sunlight readability on flight line tablets or rugged laptops.

---

## 4. Mobile Live Telemetry & Smartphone Pairing (iOS & Android)

The suite allows using any modern smartphone mounted in the cockpit as an inertial measurement unit (IMU) and precision GPS sensor.

### Method 1: Zero-Install Web Sensor Streamer (HTTPS Recommended)

1. Open the **« 📱 Smartphone Stream (iOS/Android) »** tab.
2. The **« 🔐 Secure HTTPS Mode »** is enabled by default (Port `8443`).
3. **Scan the displayed QR Code** using the phone's camera (iPhone or Android).
4. **Local Certificate Acceptance**:
   - *iOS / Safari*: Tap *« Show Details »* -> *« Visit this website »*.
   - *Android / Chrome*: Tap *« Advanced »* -> *« Proceed to site (unsafe) »*.
   *(This is standard for local self-signed certificates and strictly required by mobile OS to unlock GPS & Gyroscopes).*
5. The web app *Airbus Helicopters SatCom IMU* opens.
6. Tap **« ▶ ACTIVATE SENSORS »** and grant sensor & location permissions.
7. Heading, Pitch, Roll, and precision GPS stream live to the PC at **20 Hz**!

### Anti-Jitter Smoothing Filter
To eliminate sensor noise, vibrations, and magnetic fluctuations:
- The app integrates an **EMA filter with circular trigonometry smoothing** for Heading (guaranteeing zero jump across $359^\circ \leftrightarrow 0^\circ$).
- Selectable smoothing levels in the GUI:
  - **Medium (Optimal Flight - Default)**: Balanced responsiveness and stability.
  - **High (Ultra Smooth)**: Ideal for calm flight trials and smooth radar displays.
  - **Low (Fast Response)**: Prioritizes instant reactivity.
  - **Raw (No Filter)**: Direct unadulterated sensor output.

### Mounting Tare Calibration (Helicopter Longitudinal Alignment)
1. Point the aircraft or test jig along the desired reference axis.
2. Click **« 🎯 Align / Tare (Heli Axis) »**.
3. Offset angles ($\Delta \text{HDG}, \Delta \text{Pitch}, \Delta \text{Roll}$) are memorized and subtracted in real time from all telemetry.

---

## 5. Integrated Network Diagnostics Tool

If the smartphone cannot load the QR page or stream telemetry:

1. Click **« 🔍 Network Diagnostics »** in the smartphone tab.
2. The diagnostic engine tests:
   - Local HTTP loopback probe (`127.0.0.1:8080/health`).
   - Active network adapters (Wi-Fi, Ethernet, Hotspot, USB Tethering).
   - Identifies corporate network restrictions and suggests immediate fixes:
     - **AP Client Isolation**: Turn on **Windows Mobile Hotspot** on the laptop and connect the phone directly to it, or use **USB Tethering**.
     - **Windows Defender Firewall**: Verify inbound permission on port 8080.

---

## 6. Attitude Control & Flight Profile Simulator

### Airbus Helicopters Site Presets
Quickly switch observer coordinates to reference flight test locations:
- **Marignane (HQ / Test Center)**: $43.4367^\circ\text{ N}, 5.2150^\circ\text{ E}, 30\text{ m}$
- **Kobe (Japan - AH Japan)**: $34.6328^\circ\text{ N}, 135.2289^\circ\text{ E}, 10\text{ m}$
- **Donauwörth (Germany - H135/H145)**: $48.7118^\circ\text{ N}, 10.7767^\circ\text{ E}, 400\text{ m}$
- **Grand Prairie, TX (USA - AH NA)**: $32.7001^\circ\text{ N}, -97.0475^\circ\text{ E}, 155\text{ m}$
- **Albacete (Spain - AH España)**: $38.9486^\circ\text{ N}, -1.8636^\circ\text{ E}, 700\text{ m}$
- **Oxford / Kidlington (UK - AH UK)**: $51.8368^\circ\text{ N}, -1.3200^\circ\text{ E}, 85\text{ m}$
- **Toulouse / Blagnac (France)**: $43.6047^\circ\text{ N}, 1.4442^\circ\text{ E}, 250\text{ m}$

### Automated Flight Simulation Scenarios
- **360° Yaw Scan**: Continuous yaw rotation at $6^\circ/\text{s}$ (full turn in 60s).
- **Pitch Oscillation**: Sinusoidal pitch variation ($\pm 20^\circ$).
- **Coordinated Bank Turn**: Coordinated roll angle with proportional heading change.

---

## 7. Orbital Tracking & Physical Masking Models

- **Radar Skyview 360°**: Real-time polar display of satellites in view, antenna boresight vector, and aircraft orientation.
- **Main Rotor Disk Mask ($\text{El} \ge 60^\circ$)**: Overhead risk zone warning against beam micro-cuts caused by spinning blades.
- **Tail Boom Mask ($160^\circ - 200^\circ, \text{El} < 25^\circ$)**: Rear empennage shadow zone.

---

## 8. Network Benchmarks (Dedicated SatCom Adapter, iperf3 & Pure Python)

### 1. Dedicated SatCom Network Interface Selection
In the Benchmark Configuration panel, the **« SatCom Network Adapter (Ping/iperf3) »** dropdown lets you bind tests to a dedicated adapter (e.g., Ethernet cable connected to Starlink modem or satellite terminal):
- **Full Independence**: Keep local Wi-Fi for smartphone IMU while isolating RF measurements to the SatCom WAN interface.
- **Source Binding**: Passes `-S <Source_IP>` to ICMP ping and `-B <Source_IP>` to iperf3.

### 2. Embedded Native iperf3
- Single test: TCP/UDP, Upload/Download, configurable bandwidth.
- Automated 4-Phase Suite: runs `UDP UP -> TCP UP -> UDP DOWN -> TCP DOWN` sequentially.

### 3. Pure Python Socket Fallback (Zero-Binary)
Enabling **« Pure Python Benchmark (Zero-Binary) »** switches the throughput engine to native Python sockets without calling external binaries.

---

## 9. Session Recording & Export Formats (v1 Legacy & v2 Consolidated)

| Export Format | Description | Output Files |
|---|---|---|
| **Consolidated Telemetry (v2 + CSV)** | Complete flight test dataset (Attitude + Satellites + Network + 10° Sectorized Polar Heatmap Matrix) | `*.csv`, `*.json` |
| **Legacy bench.ps1 Archive (v1)** | Backward-compatible format matching legacy `bench.ps1` tools (`DateTest`, `CommandeLabel`, `MachineDeTest`, `ResultatsIperf`) | `*_Legacy_v1.json` |
| **All Formats** | Generates v1, v2, and CSV simultaneously | `*.csv`, `*.json`, `*_Legacy_v1.json` |

---

## 10. Standalone Packaging & Zero-Dependency Distribution

To deploy the suite on flight line laptops without requiring Python or pip:

```powershell
# Build portable standalone distribution folder (in ./dist/HelicopterSatComBench/)
python build_standalone.py

# Or build single-file self-contained executable
python build_standalone.py --onefile
```

---

## 11. Command-Line Mode (CLI / Headless)

```powershell
# Quick calculation for Kobe site with heading 180°
python main.py --cli --site kobe --heading 180

# 15s iperf3 test bound to specific SatCom interface IP
python main.py --cli --site marignane --server 89.187.160.1 --bind-ip 192.168.1.50 --proto TCP --dir UPLOAD --duration 15 --run-iperf
```

---

## 12. Troubleshooting & Frequently Asked Questions (FAQ)

### Q: Smartphone cannot connect to web server port 8080.
- Click **« 🔍 Network Diagnostics »** in the app.
- Turn on **Windows Mobile Hotspot** on the PC or use **USB Tethering** to bypass corporate Wi-Fi AP Client Isolation.

### Q: Are legacy JSON files compatible with previous analysis tools?
- Yes. Select **« Legacy bench.ps1 Archive (JSON v1) »** or **« All Formats »** in the recording panel.
