"""
Runtime Path Resolution Helper for Source & Frozen (PyInstaller) Execution
Ensures that bundled read-only resources (iperf3.exe, bundled TLEs) are found
inside PyInstaller's `_MEIPASS` bundle, while writable directories (`benches/`,
`assets/tle/` cache updates, `assets/tile_cache/`, `assets/ssl/`) are persisted
next to the executable on Windows and Linux.
"""

import os
import sys
import shutil


def is_frozen() -> bool:
    return bool(getattr(sys, "frozen", False))


def get_bundle_dir() -> str:
    """Directory containing bundled read-only assets (sys._MEIPASS when frozen)."""
    if is_frozen():
        return getattr(sys, "_MEIPASS", os.path.dirname(sys.executable))
    return os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))


def get_app_dir() -> str:
    """Writable directory alongside the executable (or project root when running from source)."""
    if is_frozen():
        return os.path.dirname(os.path.abspath(sys.executable))
    return os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))


def get_bundled_resource(*rel_parts: str) -> str:
    """Returns path to a bundled file (checking app_dir first, then bundle_dir)."""
    app_candidate = os.path.join(get_app_dir(), *rel_parts)
    if os.path.exists(app_candidate):
        return app_candidate
    return os.path.join(get_bundle_dir(), *rel_parts)


def get_writable_dir(*rel_parts: str, seed_from_bundle: bool = False) -> str:
    """
    Returns a writable directory path next to the executable (or project root).
    If seed_from_bundle=True and the directory is empty, copies initial files from bundle_dir.
    """
    target_dir = os.path.join(get_app_dir(), *rel_parts)
    os.makedirs(target_dir, exist_ok=True)

    if seed_from_bundle and is_frozen():
        bundle_src = os.path.join(get_bundle_dir(), *rel_parts)
        if os.path.isdir(bundle_src) and bundle_src != target_dir:
            for fname in os.listdir(bundle_src):
                src_f = os.path.join(bundle_src, fname)
                dst_f = os.path.join(target_dir, fname)
                if os.path.isfile(src_f) and not os.path.exists(dst_f):
                    try:
                        shutil.copy2(src_f, dst_f)
                    except Exception:
                        pass

    return target_dir
