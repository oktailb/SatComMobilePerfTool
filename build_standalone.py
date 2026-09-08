"""
Standalone Packaging & Distribution Script
Helicopter SatCom Benchmark & Qualification Suite (EC135)

Builds a 100% self-contained portable distribution folder or single-file executable
using PyInstaller, including all assets, offline TLE caches, iperf3.exe, and cygwin1.dll.
"""

import os
import sys
import shutil
import subprocess

PROJECT_DIR = os.path.abspath(os.path.dirname(__file__))
DIST_DIR = os.path.join(PROJECT_DIR, "dist")
BUILD_DIR = os.path.join(PROJECT_DIR, "build")


def check_pyinstaller():
    try:
        import PyInstaller
        return True
    except ImportError:
        return False


def build_portable_package(single_file: bool = False):
    print("==================================================================")
    print("  Helicopter SatCom Benchmark - Standalone Packaging Tool")
    print("==================================================================")

    if not check_pyinstaller():
        print("[!] PyInstaller is not installed. Installing pyinstaller...")
        subprocess.check_call([sys.executable, "-m", "pip", "install", "pyinstaller"])

    entry_point = os.path.join(PROJECT_DIR, "main.py")
    icon_path = os.path.join(PROJECT_DIR, "speedtestookla.png")
    tle_assets = os.path.join(PROJECT_DIR, "assets")

    # Command arguments for PyInstaller
    cmd = [
        sys.executable, "-m", "PyInstaller",
        "--name=HelicopterSatComBench",
        "--noconfirm",
        "--windowed",  # GUI mode
        f"--add-data={PROJECT_DIR}/iperf3.exe;.",
        f"--add-data={PROJECT_DIR}/cygwin1.dll;.",
        f"--add-data={PROJECT_DIR}/assets;assets",
        f"--add-data={PROJECT_DIR}/GUIDE_UTILISATEUR.md;.",
        f"--add-data={PROJECT_DIR}/README.md;.",
    ]

    if single_file:
        cmd.append("--onefile")
    else:
        cmd.append("--onedir")

    cmd.append(entry_point)

    print(f"\n[*] Executing packaging command:\n{' '.join(cmd)}\n")
    res = subprocess.run(cmd, cwd=PROJECT_DIR)

    if res.returncode == 0:
        out_folder = os.path.join(DIST_DIR, "HelicopterSatComBench" if not single_file else "")
        print("\n==================================================================")
        print("  [SUCCESS] Standalone Portable Application Built Successfully!")
        print(f"  Destination: {DIST_DIR}")
        print("  This folder can be copied to any Windows PC without needing Python or pip installed.")
        print("==================================================================")
    else:
        print("\n[!] Build failed with return code:", res.returncode)


if __name__ == "__main__":
    is_onefile = "--onefile" in sys.argv
    build_portable_package(single_file=is_onefile)
