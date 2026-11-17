# SatCom Flight Bench — Application Mobile de Vol (Flutter)

Application mobile épurée d'acquisition brute et de qualification de connectivité satellite embarquée en vol.

## Philosophie Opérationnelle (« Enregistreur Brut »)

Contrairement au banc PC de laboratoire, l'application mobile est conçue pour être **simple, lisible d'une seule main en cabine et non-intrusive** :
- **Le pilote décide de ses mouvements** : aucun scénario imposé (suppression des audits 360° forcés, des générateurs de virages/oscillations et des sliders manuels d'attitude).
- **Enregistrement brut maximal** : l'application enregistre en continu l'état complet de l'hélicoptère (GPS + centrale inertielle IMU), la géométrie orbitale complète des satellites visibles (positions, distances, angles relatifs 3D, ECEF, Doppler, FSPL) et les métriques réseau en temps réel. Le dépouillement fin s'effectue au calme sur PC après le vol via les fichiers `.csv` et `.json` exportés.
- **Boussole Skyview & Carte 2D fusionnées** : un seul composant visuel de type HSI aéronautique superpose la rose de cap $0-360^\circ$, les zones de masquage rotor/poutre de queue et les satellites visibles directement au-dessus de la carte centrée sur l'hélicoptère.
- **Les 4 modes essentiels** : `UDP Download`, `UDP Upload`, `TCP Download`, `TCP Upload` (exécutables individuellement ou en séquence automatique l'un après l'autre, jamais simultanément pour éviter l'auto-congestion et le verrouillage `iperf3`).
- **Limites de débit de `10K` à `10G` (en Kbps)** : sélection rapide par liste déroulante (ComboBox) couvrant de `10 Kbps` (`10K`) jusqu'à `10 Gbps` (`10G`).

---

## Structure de `mobile_app/lib/`

```text
mobile_app/lib/
├── main.dart                                       # Point d'entrée de l'application mobile
├── domain/
│   └── models/
│       ├── attitude_state.dart                     # État GPS + IMU 3D, vitesses angulaires, facteur de charge G, dérive (crab angle) & tare
│       ├── network_metric.dart                     # Les 4 modes de test + paliers de débit 10K..10G (Kbps)
│       └── session_models.dart                     # Échantillon corrélé complet (78 colonnes CSV + tableau JSON multi-satellites)
├── data/
│   └── services/
│       ├── sgp4_orbital_service.dart               # Propagateur orbital SGP4/J2 (Starlink, OneWeb, Iridium NEXT, GPS)
│       ├── flight_sensors_service.dart             # Acquisition passive GPS (geolocator) + IMU (sensors_plus) + Tare 0°
│       ├── network_benchmark_service.dart          # Moteur réseau 4 modes (UDP/TCP DL/UL) + sonde RTT/Jitter
│       └── raw_flight_recorder_service.dart        # Enregistreur brut CSV + JSON & partage natif (share_plus)
└── ui/
    ├── screens/
    │   └── cockpit_home_screen.dart                # Écran unique de vol ergonomique
    └── widgets/
        └── fused_compass_map_widget.dart           # Carte 2D OSM + Rose de Boussole 360° & Dôme Skyview fusionnés
```

---

## Paramètres Enregistrés en Brut (CSV 78 colonnes + JSON complet)

Chaque ligne du fichier `.csv` (et chaque entrée du `.json`) enregistre :
1. **Aéronef (GPS + IMU)** : `heli_lat`, `heli_lon`, `heli_alt_m`, `heli_gps_accuracy_m`, `heli_ground_speed_kmh`, `heli_ground_speed_kts`, `heli_vertical_speed_mps`, `heli_gps_track_deg`, `heli_heading_deg`, `heli_raw_heading_deg`, `heli_pitch_deg`, `heli_raw_pitch_deg`, `heli_roll_deg`, `heli_raw_roll_deg`, `heli_crab_angle_deg`, `heli_signed_drift_deg`, `heli_total_tilt_deg`, `heli_yaw_rate_dps`, `heli_pitch_rate_dps`, `heli_roll_rate_dps`, `heli_g_load`, `tare_heading_offset_deg`, `tare_pitch_offset_deg`, `tare_roll_offset_deg`.
2. **Constellation & Satellite Primaire (#1) + Candidats Handover (#2 et #3)** : `constellation`, `visible_sat_count`, `unmasked_sat_count`, `rotor_zone_sat_count`, `sat_name`, `sat_norad_id`, `sat_sub_lat`, `sat_sub_lon`, `sat_orbital_alt_km`, `sat_ecef_x_km`, `sat_ecef_y_km`, `sat_ecef_z_km`, `sat_vel_ecef_x_kms`, `sat_vel_ecef_y_kms`, `sat_vel_ecef_z_kms`, `sat_azimuth_deg`, `sat_elevation_deg`, `sat_distance_km`, `sat_central_earth_angle_deg`, `sat_range_rate_km_s`, `sat_doppler_shift_hz`, `sat_propagation_delay_ms`, `sat_fspl_db`, `sat_rel_azimuth_deg`, `sat_rel_elevation_deg`, `antenna_off_boresight_deg`, `is_masked`, `in_rotor_zone`, `mask_status` (+ `all_visible_satellites` intégral dans le JSON).
3. **Réseau** : `test_type`, `server_host`, `server_port`, `target_bw_label`, `target_bw_kbps`, `throughput_kbps`, `throughput_mbps`, `rtt_ms`, `jitter_ms`, `packet_loss_pct`, `retransmissions`.
