# Helicopter SatCom Benchmark & Qualification Suite (EC135)

Suite logicielle Python de banc de test et de qualification de connectivité satellite embarquée pour hélicoptère.

📚 **Documentation Multilingue / Multilingual User Guides / ユーザーガイド :**
- 🇬🇧 **[English User Guide (USER_GUIDE.md)](file:///c:/Users/ec135/Desktop/Network%20Connectivity%20Bench/USER_GUIDE.md)**
- 🇫🇷 **[Guide Utilisateur en Français (GUIDE_UTILISATEUR.md)](file:///c:/Users/ec135/Desktop/Network%20Connectivity%20Bench/GUIDE_UTILISATEUR.md)**
- 🇯🇵 **[日本語ユーザーガイド (USER_GUIDE_JA.md)](file:///c:/Users/ec135/Desktop/Network%20Connectivity%20Bench/USER_GUIDE_JA.md)**

Conçu pour évaluer et caractériser les performances radioélectriques d'une antenne satellite fixée sur un hélicoptère (ex. EC135) orienté dans diverses directions (au sol sur plateau tournant ou en vol d'essai : virages 360°, cabré/piqué, roulis, passage sous le disque rotor).

---

## Fonctionnalités Clés

1. **Poursuite Orbitale & Géométrie Hélicoptère (`Skyfield`)** :
   - Calcul en temps réel de la position des satellites visibles (Azimut, Élévation, Distance, Doppler).
   - Constellations supportées : **Starlink**, **OneWeb**, **Iridium NEXT**, **GPS / NAVSTAR** (avec cache hors-ligne et mise à jour en ligne TLE CelesTrak).
   - **Transformation de repère Body-Frame** : Calcul des angles relatifs d'incidence ($\alpha_{rel}, \beta_{rel}$) et angle hors-axe antenne en tenant compte du **Cap (Heading)**, du **Tangage (Pitch)** et du **Roulis (Roll)** de l'appareil.
   - **Détection des masquages physiques** : Identification des occultations par le **disque rotor principal** ($\text{El} \ge 60^\circ$), l'empennage/poutre de queue et la cellule.

2. **Mesures Réseau Temps Réel (`iperf3` + Sonde ICMP)** :
   - Flux continu temps réel avec `iperf3` (Upload/Download, TCP/UDP, débits configurables jusqu'à 1 Gbps).
   - Sonde continue de latence ICMP Ping haute fréquence pour détecter les micro-coupures de faisceau induites par les pales du rotor.
   - Métriques extraites en continu : Débit (Mbps), Jitter (ms), Pertes de paquets (%), Retransmissions TCP.

3. **Interface Graphique Temps Réel (PySide6 + PyQtGraph)** :
   - **Radar Polaire 360° (Skyview)** : Visualisation de la voûte céleste, position de l'hélicoptère orienté selon le cap, satellites en vue, cône de visée et zones d'occultation rotor/queue.
   - **Graphes Temps Réel 60 FPS** : Débit instantané, latence RTT / gigue, pertes et retransmissions.
   - **Diagramme de Rayonnement Polaire (Antenna Heatmap)** : Carte polaire 360° du débit moyen mesuré en fonction de l'angle relatif d'incidence pour repérer immédiatement les angles morts et les atténuations de structure.
   - **Contrôleur de Télémétrie** : Sliders manuels (Cap, Tangage, Roulis, Position GPS) et simulateur de profils de vol automatiques (scan 360° yaw, oscillations de tangage, virages inclinés).

4. **Télémétrie Mobile en Direct (iOS & Android)** :
   - Flux temps réel sans fil depuis un smartphone fixé dans l'hélicoptère (centrale inertielle IMU + GPS).
   - Support natif **iOS & Android** via l'application **Sensor Logger** (flux UDP JSON) ou **HyperIMU** (CSV / Bluetooth SPP / NMEA).
   - **Calibrage de Tare (Alignement Axe Hélicoptère)** en 1 clic pour compenser l'angle de fixation du téléphone.

5. **Enregistreur & Corrélateur de Session de Vol** :
   - Synchronisation à chaque seconde de toutes les métriques (Attitude + Géométrie satellite + Performances réseau).
   - Export automatique au format **CSV consolidé** et **JSON enrichi** dans le dossier `benches/`.

---

## Installation

Les dépendances sont spécifiées dans `requirements.txt` :

```bash
pip install -r requirements.txt
```

---

## Utilisation

### 1. Mode Interface Graphique (GUI)

Pour lancer le tableau de bord complet en temps réel :

```bash
python main.py
```

### 2. Mode Ligne de Commande (CLI / Headless)

Pour des tests automatisés ou des scripts d'intégration sans interface graphique :

```bash
# Sélection rapide d'un site Airbus Helicopters (marignane, kobe, donauworth, grand_prairie, albacete, oxford, toulouse)
python main.py --cli --site kobe --heading 180

# Calcul de visibilité satellite avec coordonnées personnalisées
python main.py --cli --heading 90 --pitch 5 --roll -10

# Calcul satellite + benchmark iperf3 de 10s
python main.py --cli --site marignane --server 89.187.160.1 --proto TCP --dir UPLOAD --duration 10 --run-iperf
```

---

## Structure du Projet

```
Network Connectivity Bench/
│
├── main.py                     # Lanceur principal (GUI ou CLI)
├── test_bench.py               # Script de validation du pipeline
├── requirements.txt            # Dépendances Python
│
├── core/
│   ├── sat_engine.py           # Calculs orbitaux Skyfield, repère hélicoptère et masques rotor
│   ├── net_engine.py           # Moteur iperf3 flux continu & sonde ping
│   ├── telemetry.py            # Modèle d'attitude (Heading, Pitch, Roll) et simulateur de vol
│   └── recorder.py             # Enregistreur de session synchronisé (CSV/JSON/Polar Matrix)
│
├── gui/
│   ├── app_window.py           # Fenêtre principale et intégration générale
│   └── widgets/
│       ├── polar_radar.py      # Radar polaire Skyview (satellites + hélico + masques)
│       ├── live_charts.py      # Graphes temps réel (PyQtGraph)
│       ├── antenna_heatmap.py  # Diagramme polaire d'antenne à 360°
│       ├── attitude_widget.py  # Commandes et jauges d'orientation
│       └── control_panel.py    # Panneau de contrôle des tests et de l'enregistrement
│
├── assets/
│   └── tle/                    # Cache hors-ligne des constellations (Starlink, OneWeb, Iridium, GPS)
│
├── benches/                    # Fichiers de résultats archivés (CSV et JSON)
├── iperf3.exe                  # Binaire iperf3 autonome pour Windows
└── cygwin1.dll                 # DLL d'exécution pour iperf3
```
