"""
Cross-Platform Standalone Packaging & Distribution Script (Windows & Linux)
Helicopter SatCom Benchmark & Qualification Suite

Builds a 100% self-contained portable distribution (with embedded Python interpreter,
PySide6/Qt6, Skyfield, NumPy, and offline TLEs) for:
- Windows (x64): embeds Python + iperf3.exe + cygwin1.dll -> generates folder & .zip archive
- Linux (x86_64 / ARM64): embeds Python + Qt6 + TLEs -> generates folder & .tar.gz archive
"""

import os
import sys
import shutil
import tarfile
import zipfile
import platform
import subprocess

PROJECT_DIR = os.path.abspath(os.path.dirname(__file__))
DIST_DIR = os.path.join(PROJECT_DIR, "dist")
BUILD_DIR = os.path.join(PROJECT_DIR, "build")


def check_pyinstaller() -> bool:
    try:
        import PyInstaller  # noqa: F401
        return True
    except ImportError:
        return False


def build_portable_package(single_file: bool = False, create_archive: bool = True):
    sys_name = platform.system().lower()
    arch_name = platform.machine().lower()
    is_windows = (os.name == "nt" or sys_name == "windows")
    sep = ";" if is_windows else ":"

    print("==================================================================")
    print(f"  Helicopter SatCom Benchmark - Standalone Builder ({platform.system()} {arch_name})")
    print("==================================================================")

    if not check_pyinstaller():
        print("[*] Installing PyInstaller...")
        subprocess.check_call([sys.executable, "-m", "pip", "install", "pyinstaller"])

    entry_point = os.path.join(PROJECT_DIR, "main.py")

    # Bundle only essential assets (exclude heavy tile_cache from binary payload)
    add_data_items = [
        (os.path.join(PROJECT_DIR, "assets", "tle"), os.path.join("assets", "tle")),
        (os.path.join(PROJECT_DIR, "assets", "ssl"), os.path.join("assets", "ssl")),
        (os.path.join(PROJECT_DIR, "assets", "world_map_data.py"), "assets"),
        (os.path.join(PROJECT_DIR, "GUIDE_UTILISATEUR.md"), "."),
        (os.path.join(PROJECT_DIR, "USER_GUIDE.md"), "."),
        (os.path.join(PROJECT_DIR, "USER_GUIDE_JA.md"), "."),
        (os.path.join(PROJECT_DIR, "README.md"), "."),
    ]

    if is_windows:
        for win_bin in ("iperf3.exe", "cygwin1.dll"):
            p = os.path.join(PROJECT_DIR, win_bin)
            if os.path.exists(p):
                add_data_items.append((p, "."))

    cmd = [
        sys.executable, "-m", "PyInstaller",
        "--name=HelicopterSatComBench",
        "--noconfirm",
        "--clean",
    ]

    if is_windows:
        cmd.append("--windowed")

    for src, dst in add_data_items:
        if os.path.exists(src):
            cmd.append(f"--add-data={src}{sep}{dst}")

    if single_file:
        cmd.append("--onefile")
    else:
        cmd.append("--onedir")

    cmd.append(entry_point)

    print(f"\n[*] Running PyInstaller:\n{' '.join(cmd)}\n")
    res = subprocess.run(cmd, cwd=PROJECT_DIR)
    if res.returncode != 0:
        print(f"\n[!] Build failed with exit code {res.returncode}")
        sys.exit(res.returncode)

    out_dir = os.path.join(DIST_DIR, "HelicopterSatComBench")

    # On Windows --onedir, also place iperf3.exe & cygwin1.dll right next to HelicopterSatComBench.exe
    if is_windows and not single_file and os.path.isdir(out_dir):
        for win_bin in ("iperf3.exe", "cygwin1.dll"):
            src_bin = os.path.join(PROJECT_DIR, win_bin)
            if os.path.exists(src_bin):
                shutil.copy2(src_bin, os.path.join(out_dir, win_bin))

    # On Linux --onedir, include run_linux.sh helper inside the portable folder
    if not is_windows and not single_file and os.path.isdir(out_dir):
        sh_src = os.path.join(PROJECT_DIR, "run_linux.sh")
        if os.path.exists(sh_src):
            shutil.copy2(sh_src, os.path.join(out_dir, "run_linux.sh"))

    archive_path = None
    if create_archive:
        if is_windows:
            archive_path = os.path.join(DIST_DIR, "HelicopterSatComBench-Windows-x64.zip")
            print(f"[*] Creating portable Windows ZIP archive: {archive_path} ...")
            with zipfile.ZipFile(archive_path, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as zf:
                if single_file:
                    exe_file = os.path.join(DIST_DIR, "HelicopterSatComBench.exe")
                    zf.write(exe_file, arcname="HelicopterSatComBench.exe")
                else:
                    for root, _, files in os.walk(out_dir):
                        for f in files:
                            full_p = os.path.join(root, f)
                            rel_p = os.path.relpath(full_p, DIST_DIR)
                            zf.write(full_p, arcname=rel_p)
        else:
            archive_path = os.path.join(DIST_DIR, "HelicopterSatComBench-Linux-x86_64.tar.gz")
            print(f"[*] Creating portable Linux TAR.GZ archive: {archive_path} ...")
            with tarfile.open(archive_path, "w:gz", compresslevel=6) as tf:
                if single_file:
                    bin_file = os.path.join(DIST_DIR, "HelicopterSatComBench")
                    tf.add(bin_file, arcname="HelicopterSatComBench")
                else:
                    tf.add(out_dir, arcname="HelicopterSatComBench")

    print("\n==================================================================")
    print("  [SUCCESS] Standalone Deliverable Built Successfully!")
    print(f"  Output Directory : {DIST_DIR}")
    if archive_path and os.path.exists(archive_path):
        size_mb = os.path.getsize(archive_path) / (1024 * 1024)
        print(f"  Portable Archive : {archive_path} ({size_mb:.1f} MB)")
    print("==================================================================")


if __name__ == "__main__":
    is_onefile = "--onefile" in sys.argv
    no_archive = "--no-archive" in sys.argv
    build_portable_package(single_file=is_onefile, create_archive=not no_archive)
