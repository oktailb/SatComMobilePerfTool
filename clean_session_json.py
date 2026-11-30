#!/usr/bin/env python3
"""
Utility Script to Clean & Trim Oversized SatCom Session JSON / .tar.gz Files
- Prints key flight & network metrics (record count, duration, modes breakdown,
  average throughput/RTT/loss, attitude range, satellite count before/after).
- Trims `all_visible_satellites` in each record to the top N most relevant satellites
  (default: 8, sorted by highest elevation / closest distance).
- Supports both `.json` files and `.tar.gz` archives.

Usage:
  python clean_session_json.py <path_to_file.json_or_tar.gz> [--max-sats 8] [--inplace] [--pretty]
"""

import os
import sys
import glob
import json
import tarfile
import argparse
from io import BytesIO

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")


def clean_json_data(data: dict, max_sats: int = 8) -> dict:
    """
    Trims `all_visible_satellites` in each sample to the top `max_sats` highest-elevation
    satellites and returns summary statistics.
    """
    samples = data.get("samples", [])
    total_records = len(samples)

    sats_before_total = 0
    sats_before_max = 0
    sats_after_total = 0

    mode_stats: dict[str, dict] = {}
    constellations = set()
    primary_sats = set()
    headings = []

    for s in samples:
        if not isinstance(s, dict):
            continue

        c_name = s.get("constellation")
        if c_name:
            constellations.add(str(c_name))

        p_sat = s.get("sat_name")
        if p_sat and p_sat != "N/A":
            primary_sats.add(str(p_sat))

        hdg = s.get("heli_heading_deg")
        if isinstance(hdg, (int, float)):
            headings.append(float(hdg))

        # Mode breakdown
        ttype = str(s.get("test_type", "IDLE"))
        tp_kbps = s.get("throughput_kbps")
        if tp_kbps is None:
            # Fallback if older file only has throughput_mbps
            tp_kbps = float(s.get("throughput_mbps", 0.0)) * 1000.0
        else:
            tp_kbps = float(tp_kbps)

        rtt = float(s.get("rtt_ms", 0.0))
        loss = float(s.get("packet_loss_pct", 0.0))

        st = mode_stats.setdefault(
            ttype,
            {"count": 0, "sum_kbps": 0.0, "sum_rtt": 0.0, "cnt_rtt": 0, "sum_loss": 0.0}
        )
        st["count"] += 1
        st["sum_kbps"] += max(0.0, tp_kbps)
        if rtt >= 0:
            st["sum_rtt"] += rtt
            st["cnt_rtt"] += 1
        st["sum_loss"] += max(0.0, loss)

        # Trim all_visible_satellites to top `max_sats` (sorted by highest elevation_deg)
        vis_list = s.get("all_visible_satellites")
        if isinstance(vis_list, list):
            n_before = len(vis_list)
            sats_before_total += n_before
            if n_before > sats_before_max:
                sats_before_max = n_before

            # Sort by elevation_deg descending (highest / closest satellite first)
            vis_list.sort(
                key=lambda sat: float(sat.get("elevation_deg", 0.0)) if isinstance(sat, dict) else 0.0,
                reverse=True,
            )
            trimmed = vis_list[:max_sats]
            s["all_visible_satellites"] = trimmed
            sats_after_total += len(trimmed)

    data["sample_count"] = total_records
    data["max_relevant_satellites_per_sample"] = max_sats

    return {
        "session_name": data.get("session_name", "Unknown"),
        "start_time_utc": data.get("start_time_utc", data.get("start_time", "N/A")),
        "end_time_utc": data.get("end_time_utc", "N/A"),
        "total_records": total_records,
        "constellations": sorted(constellations),
        "primary_sats_count": len(primary_sats),
        "sats_before_total": sats_before_total,
        "sats_before_avg": (sats_before_total / total_records) if total_records else 0.0,
        "sats_before_max": sats_before_max,
        "sats_after_total": sats_after_total,
        "sats_after_avg": (sats_after_total / total_records) if total_records else 0.0,
        "mode_stats": mode_stats,
        "heading_min": min(headings) if headings else 0.0,
        "heading_max": max(headings) if headings else 0.0,
    }


def print_metrics_report(file_path: str, stats: dict, raw_size_bytes: int, clean_size_bytes: int, out_path: str):
    reduction_pct = ((1.0 - clean_size_bytes / raw_size_bytes) * 100.0) if raw_size_bytes > 0 else 0.0
    print("=" * 72)
    print(f"  RAPPORT DE NETTOYAGE SESSION : {os.path.basename(file_path)}")
    print("=" * 72)
    print(f"  Session            : {stats['session_name']}")
    print(f"  Début -> Fin (UTC) : {stats['start_time_utc']} -> {stats['end_time_utc']}")
    print(f"  Nombre de records  : {stats['total_records']} échantillons")
    print(f"  Constellation(s)   : {', '.join(stats['constellations']) if stats['constellations'] else 'N/A'}")
    print(f"  Satellites #1 vus  : {stats['primary_sats_count']} satellites primaires distincts")
    print(f"  Plage de Cap (HDG) : {stats['heading_min']:.1f}° à {stats['heading_max']:.1f}°")
    print("-" * 72)
    print("  Satellites enregistrés dans `all_visible_satellites` :")
    print(
        f"    - AVANT : {stats['sats_before_total']} entrées au total "
        f"(moy. {stats['sats_before_avg']:.1f} sats/record, max {stats['sats_before_max']})"
    )
    print(
        f"    - APRÈS : {stats['sats_after_total']} entrées au total "
        f"(moy. {stats['sats_after_avg']:.1f} sats/record)"
    )
    print("-" * 72)
    print("  Répartition par Mode Réseau :")
    for mode, m_st in stats["mode_stats"].items():
        cnt = m_st["count"]
        avg_kbps = m_st["sum_kbps"] / cnt if cnt else 0.0
        avg_rtt = m_st["sum_rtt"] / m_st["cnt_rtt"] if m_st["cnt_rtt"] else 0.0
        avg_loss = m_st["sum_loss"] / cnt if cnt else 0.0
        print(
            f"    • {mode:<12} : {cnt:>5} records | "
            f"Débit moy: {avg_kbps:>10.1f} Kbps | "
            f"RTT moy: {avg_rtt:>6.1f} ms | "
            f"Pertes: {avg_loss:>5.2f} %"
        )
    print("-" * 72)
    print(f"  Taille AVANT       : {raw_size_bytes / 1024.0:>10.1f} Ko ({raw_size_bytes / (1024*1024):.2f} Mo)")
    print(f"  Taille APRÈS       : {clean_size_bytes / 1024.0:>10.1f} Ko ({clean_size_bytes / (1024*1024):.2f} Mo) [-{reduction_pct:.1f}%]")
    print(f"  Fichier généré     : {out_path}")
    print("=" * 72 + "\n")


def process_single_file(file_path: str, max_sats: int = 8, inplace: bool = False, pretty: bool = False):
    if not os.path.exists(file_path):
        print(f"[!] Fichier introuvable : {file_path}")
        return

    raw_size = os.path.getsize(file_path)
    indent_arg = 2 if pretty else None
    separators_arg = (",", ": ") if pretty else (",", ":")

    # Case 1: .tar.gz archive containing .json and .csv
    if file_path.lower().endswith(".tar.gz") or file_path.lower().endswith(".tgz"):
        members_data: dict[str, bytes] = {}
        json_member_name = None
        stats = None

        with tarfile.open(file_path, "r:gz") as tar:
            for member in tar.getmembers():
                if member.isfile():
                    extracted = tar.extractfile(member)
                    if extracted:
                        raw_bytes = extracted.read()
                        if member.name.lower().endswith(".json") and not member.name.lower().endswith("_legacy_v1.json"):
                            json_member_name = member.name
                            data = json.loads(raw_bytes.decode("utf-8"))
                            stats = clean_json_data(data, max_sats=max_sats)
                            clean_str = json.dumps(data, indent=indent_arg, separators=separators_arg)
                            members_data[member.name] = clean_str.encode("utf-8")
                            # Also write standalone cleaned .json next to the archive for immediate script use
                            json_out_path = os.path.join(os.path.dirname(file_path) or ".", os.path.basename(member.name))
                            if not inplace:
                                base_j, ext_j = os.path.splitext(json_out_path)
                                json_out_path = f"{base_j}_cleaned{ext_j}"
                            with open(json_out_path, "wb") as jf:
                                jf.write(members_data[member.name])
                        else:
                            members_data[member.name] = raw_bytes

        if stats is None:
            print(f"[!] Aucun fichier JSON de session trouvé dans l'archive {file_path}")
            return

        if inplace:
            out_archive = file_path
        else:
            if file_path.lower().endswith(".tar.gz"):
                out_archive = file_path[:-7] + "_cleaned.tar.gz"
            else:
                out_archive = file_path[:-4] + "_cleaned.tgz"

        with tarfile.open(out_archive, "w:gz", compresslevel=6) as tar_out:
            for m_name, m_bytes in members_data.items():
                info = tarfile.TarInfo(name=m_name)
                info.size = len(m_bytes)
                tar_out.addfile(info, BytesIO(m_bytes))

        clean_size = os.path.getsize(out_archive)
        print_metrics_report(file_path, stats, raw_size, clean_size, out_archive)
        return

    # Case 2: Standard .json file
    with open(file_path, "r", encoding="utf-8") as f:
        data = json.load(f)

    if "samples" not in data:
        print(f"[i] Ignoré ({os.path.basename(file_path)}) : pas de clé 'samples' (format Legacy v1 ?).")
        return

    stats = clean_json_data(data, max_sats=max_sats)

    if inplace:
        out_path = file_path
    else:
        base, ext = os.path.splitext(file_path)
        out_path = f"{base}_cleaned{ext}"

    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=indent_arg, separators=separators_arg)

    clean_size = os.path.getsize(out_path)
    print_metrics_report(file_path, stats, raw_size, clean_size, out_path)


def main():
    parser = argparse.ArgumentParser(
        description="Nettoie un fichier JSON ou .tar.gz de session SatCom (affiche les métriques et limite les satellites à 8)."
    )
    parser.add_argument(
        "files",
        nargs="*",
        help="Chemin(s) vers le(s) fichier(s) .json ou .tar.gz à nettoyer (si omis, traite le dernier fichier dans benches/).",
    )
    parser.add_argument(
        "--max-sats",
        type=int,
        default=8,
        help="Nombre maximum de satellites pertinents à conserver par record (défaut: 8).",
    )
    parser.add_argument(
        "-i", "--inplace",
        action="store_true",
        help="Écrase directement le fichier d'origine au lieu de créer un fichier *_cleaned.json.",
    )
    parser.add_argument(
        "--pretty",
        action="store_true",
        help="Indente le JSON de sortie (par défaut: JSON compacté sur une ligne pour une taille minimale).",
    )

    args = parser.parse_args()
    targets = []

    if args.files:
        for pattern in args.files:
            expanded = glob.glob(pattern)
            targets.extend(expanded if expanded else [pattern])
    else:
        # Default: find most recent non-legacy .json or .tar.gz in benches/
        bench_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), "benches")
        if os.path.isdir(bench_dir):
            candidates = [
                os.path.join(bench_dir, f)
                for f in os.listdir(bench_dir)
                if (f.endswith(".json") or f.endswith(".tar.gz"))
                and not f.endswith("_Legacy_v1.json")
                and not f.endswith("_cleaned.json")
                and not f.endswith("_cleaned.tar.gz")
            ]
            if candidates:
                candidates.sort(key=os.path.getmtime, reverse=True)
                targets = [candidates[0]]

    if not targets:
        print("Usage: python clean_session_json.py <fichier.json ou fichier.tar.gz> [--max-sats 8] [--inplace]")
        sys.exit(1)

    for t_path in targets:
        process_single_file(t_path, max_sats=args.max_sats, inplace=args.inplace, pretty=args.pretty)


if __name__ == "__main__":
    main()
