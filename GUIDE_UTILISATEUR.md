# Guide Utilisateur Complet — Helicopter SatCom Benchmark & Qualification Suite (EC135)

Ce document fournit la documentation complète pour l'installation, la configuration, l'utilisation en vol d'essai ou au sol, et l'exploitation des données du banc de qualification de connectivité satellite embarquée.

---

## Sommaire

1. [Présentation et Objectifs](#1-présentation-et-objectifs)
2. [Prérequis et Installation](#2-prérequis-et-installation)
3. [Interface Graphique (GUI), Thèmes & Multilingue (i18n)](#3-interface-graphique-gui-thèmes--multilingue-i18n)
4. [Télémétrie Mobile & Appairage Smartphone (iOS & Android)](#4-télémétrie-mobile--appairage-smartphone-ios--android)
5. [Outil de Diagnostic Réseau Intégré](#5-outil-de-diagnostic-réseau-intégré)
6. [Contrôle d'Attitude & Simulation de Profils de Vol](#6-contrôle-dattitude--simulation-de-profils-de-vol)
7. [Calculs Orbitaux & Masquages Physiques](#7-calculs-orbitaux--masquages-physiques)
8. [Exécution des Benchmarks Réseau (iperf3 & Mode Pur Python)](#8-exécution-des-benchmarks-réseau-iperf3--mode-pur-python)
9. [Enregistrement et Formats d'Export (v1 Hérité & v2 Consolidé)](#9-enregistrement-et-formats-dexport-v1-hérité--v2-consolidé)
10. [Packaging Autonome & Distribution Sans Dépendance](#10-packaging-autonome--distribution-sans-dépendance)
11. [Mode Ligne de Commande (CLI / Headless)](#11-mode-ligne-de-commande-cli--headless)
12. [Dépannage & Foire Aux Questions (FAQ)](#12-dépannage--foire-aux-questions-faq)

---

## 1. Présentation et Objectifs

La suite logicielle **Helicopter SatCom Benchmark (EC135)** est un outil d'ingénierie conçu pour mesurer, corréler et qualifier les performances radioélectriques d'une liaison satellite embarquée sur hélicoptère en fonction de la dynamique tridimensionnelle de l'aéronef :

- **Attitude de l'appareil** : Cap (*Heading* $0-360^\circ$), Tangage (*Pitch* $\pm 45^\circ$), Roulis (*Roll* $\pm 60^\circ$).
- **Position des constellations orbitales** : Starlink, OneWeb, Iridium NEXT, GPS/NAVSTAR calculées en temps réel via *Skyfield*.
- **Performances réseau réelles** : Débit crête et moyen (Mbps), gigue (ms), latence RTT (ms), pertes de paquets (%) et retransmissions TCP.
- **Caractérisation des masquages** : Occultation par le disque rotor principal ($\text{El} \ge 60^\circ$), l'empennage/poutre de queue et la cellule.

---

## 2. Prérequis et Installation

### Configuration Requise
- **Système d'exploitation** : Windows 10 / 11 (64-bit)
- **Python** : Version 3.10 ou supérieure (ou exécutable autonome packagé)
- **Réseau** : Adaptateur Wi-Fi ou partage de connexion 4G/5G pour la liaison mobile smartphone, et accès au serveur de test réseau.

### Installation des Dépendances

```powershell
# 1. Créer un environnement virtuel (recommandé)
python -m venv .venv
.\.venv\Scripts\Activate.ps1

# 2. Installer les packages requis
pip install -r requirements.txt
```

---

## 3. Interface Graphique (GUI), Thèmes & Multilingue (i18n)

Pour démarrer l'application avec tableau de bord interactif :

```powershell
python main.py
```

### 🌍 Internationalisation en Direct (Anglais, Français, Japonais)
L'application supporte le changement de langue instantané et dynamique :
- **Anglais (English - Défaut)**
- **Français**
- **Japonais (日本語)**

Le sélecteur de langue dans le bandeau supérieur réapplique la traduction à l'ensemble des onglets, jauges, graphes, panneaux et messages sans redémarrage.

### ☀️ Mode Jour / 🌙 Mode Nuit
Un bouton à bascule permet d'alterner à tout moment entre :
- **Mode Nuit (Dark Cockpit)** : fond sombre `#0b1120`, idéal en cabine de pilotage ou en laboratoire.
- **Mode Jour (High Contrast Light)** : fond clair à fort contraste pour une lisibilité optimale en plein soleil sur le tarmac ou en vol.

---

## 4. Télémétrie Mobile & Appairage Smartphone (iOS & Android)

L'application intègre un récepteur de télémétrie sans fil permettant d'utiliser un smartphone (iPhone ou Android) fixé dans le cockpit comme centrale inertielle (IMU) et capteur GPS de précision.

### Méthode 1 : Streamer Web HTML5 Direct (HTTPS Recommandé — Zéro Installation)

1. Ouvrez l'onglet **« 📱 Télémétrie Smartphone (iOS/Android) »**.
2. L'option **« 🔐 Mode Sécurisé HTTPS »** est activée par défaut (Port `8443`).
3. **Scannez le QR Code affiché** avec l'appareil photo du téléphone (iPhone ou Android).
4. **Autorisation du certificat local** : Lors de la première ouverture en HTTPS :
   - *iOS / Safari* : Cliquez sur *« Afficher les détails »* puis *« Visiter ce site web »*.
   - *Android / Chrome* : Cliquez sur *« Paramètres avancés »* puis *« Continuer vers le site (non sécurisé) »*.
   *(Cette étape est indispensable sur les navigateurs mobiles modernes pour débloquer l'accès au GPS et aux gyroscopes).*
5. La page web *Airbus Helicopters SatCom IMU* s'affiche.
6. Appuyez sur **« ▶ ACTIVER LES CAPTEURS »** et acceptez les autorisations de mouvement et de position.
7. Le Cap, Tangage, Roulis et les coordonnées GPS sont transmis en direct à **20 Hz** vers le PC !

### Filtrage et Lissage Anti-Sauts (Anti-Jitter)
Pour éliminer les tremblements, les vibrations de cabine ou le bruit magnétique :
- L'application intègre un **filtre EMA à lissage trigonométrique circulaire** pour le Cap (évite tout saut lors du franchissement du Nord $359^\circ \leftrightarrow 0^\circ$).
- Le niveau de filtrage est ajustable dans l'IHM via le menu déroulant :
  - **Moyen / Medium (Optimal Vol - Par défaut)** : Excellent compromis entre réactivité et fluidité.
  - **Fort / High (Ultra Lissé)** : Idéal pour les vols calmes ou présentations visuelles.
  - **Faible / Low (Réponse Rapide)** : Priorité à la réactivité maximale.
  - **Brut / Raw** : Désactive tout filtrage pour l'analyse brute des capteurs.

### Calibrage de la Tare (Alignement Axe Hélicoptère)
1. Orientez l'appareil selon l'axe de référence.
2. Cliquez sur **« 🎯 Aligner / Tare (Axe Hélicoptère) »**.
3. Les écarts angulaires ($\Delta \text{Cap}, \Delta \text{Tangage}, \Delta \text{Roulis}$) sont mémorisés et compensés en temps réel pour l'inclinaison physique du support du téléphone.

---

## 5. Outil de Diagnostic Réseau Intégré

Si la page web mobile ne se charge pas ou si les capteurs ne communiquent pas avec le PC (ex : sur les réseaux d'entreprise ou réseaux d'essais fermés) :

1. Cliquez sur le bouton orange **« 🔍 Network Diagnostics / Diagnostic Réseau »** dans l'onglet smartphone.
2. La boîte de dialogue exécute une batterie de tests automatiques :
   - Test de sonde locale HTTP loopback (`127.0.0.1:8080/health`).
   - Analyse des interfaces réseau (Wi-Fi, Point d'accès, Câble USB, Ethernet).
   - Détection des causes de blocage et recommandations immédiates :
     - **AP Isolation Wi-Fi** : activer le *Point d'accès sans fil mobile* de Windows sur le PC ou le partage de connexion USB.
     - **Pare-feu Windows** : autoriser le port 8080.

---

## 6. Contrôle d'Attitude & Simulation de Profils de Vol

### Presets de Sites Airbus Helicopters
Sélectionnez directement une base d'essais pour mettre à jour instantanément les coordonnées géodésiques WGS-84 :
- **Marignane (Siège / HQ)** : $43.4367^\circ\text{ N}, 5.2150^\circ\text{ E}, 30\text{ m}$
- **Kobe (Japon)** : $34.6328^\circ\text{ N}, 135.2289^\circ\text{ E}, 10\text{ m}$
- **Donauwörth (Allemagne)** : $48.7118^\circ\text{ N}, 10.7767^\circ\text{ E}, 400\text{ m}$
- **Grand Prairie (USA)** : $32.7001^\circ\text{ N}, -97.0475^\circ\text{ E}, 155\text{ m}$
- **Albacete (Espagne)** : $38.9486^\circ\text{ N}, -1.8636^\circ\text{ E}, 700\text{ m}$
- **Oxford (UK)** : $51.8368^\circ\text{ N}, -1.3200^\circ\text{ E}, 85\text{ m}$
- **Toulouse (France)** : $43.6047^\circ\text{ N}, 1.4442^\circ\text{ E}, 250\text{ m}$

### Profils de Vol Automatiques
- **360° Yaw Scan** : Rotation continue sur lacet ($6^\circ/\text{s}$).
- **Pitch Oscillation** : Mouvement sinusoïdal $\pm 20^\circ$.
- **Coordinated Bank Turn** : Virage incliné combiné.

---

## 7. Calculs Orbitaux & Masquages Physiques

- **Radar Skyview 360°** : Affichage polaire des satellites, cône de visée antenne et silhouette orientée de l'appareil.
- **Masque Disque Rotor Principal ($\text{El} \ge 60^\circ$)** : Zone zénithale à risque de micro-coupures de faisceau.
- **Masque Poutre de Queue ($160^\circ - 200^\circ, \text{El} < 25^\circ$)** : Zone d'occultation arrière.

---

## 8. Exécution des Benchmarks Réseau (iperf3 & Mode Pur Python)

### 1. Sélection de la Carte Réseau Dédiée SatCom (Indépendante du Serveur Web)
Le logiciel permet de **sélectionner précisément la carte réseau source** utilisée pour les mesures de Ping ICMP, de gigue, de latence RTT et de débit `iperf3` :
- Dans le panneau de configuration du test, le menu **« SatCom Network Adapter / Carte Réseau SatCom »** liste l'ensemble des cartes physiques (ex : carte Ethernet reliée au modem satellite, antenne Starlink, adaptateur WAN).
- **Indépendance totale** : vous pouvez utiliser le Wi-Fi local ou un point d'accès pour la liaison smartphone avec le cockpit, tout en effectuant les mesures de performance réseau sur la liaison satellite filaire ou WAN dédiée.
- **Paramètre d'ancrage** : transmet automatiquement l'argument `-S <IP_Source>` pour les pings ICMP et `-B <IP_Source>` pour `iperf3` (ou `bind()` en socket pur Python).

### 2. Benchmark iperf3 Natif (Embarqué)
Le projet embarque directement `iperf3.exe` et `cygwin1.dll` à sa racine. Il ne nécessite aucune installation Cygwin tierce.
- Mode simple : TCP ou UDP, Upload ou Download, débit paramétrable.
- Suite complète automatisée en 4 phases successives (`UDP UP -> TCP UP -> UDP DOWN -> TCP DOWN`).

### 3. Mode Pur Python (Zero-Binary Socket Fallback)
En cochant l'option **« Pure Python Benchmark (Zero-Binary) »**, le banc de test bascule sur un générateur de trafic 100% natif en sockets Python pures, sans appel à aucun binaire externe, garantissant une portabilité absolue sur n'importe quel OS ou environnement restreint.

---

## 9. Enregistrement et Formats d'Export (v1 Hérité & v2 Consolidé)

L'utilisateur peut choisir le format d'export dans l'IHM via le menu déroulant :

| Format d'Export | Description | Fichiers Générés |
|---|---|---|
| **Consolidated Telemetry (v2 + CSV)** | Format par défaut complet pour l'analyse de vol (Attitude + Géométrie + Réseau + Matrice Polaire sectorisée par 10°) | `*.csv`, `*.json` |
| **Legacy bench.ps1 Archive (v1)** | Format compatible avec les scripts et archives historiques (`DateTest`, `CommandeLabel`, `MachineDeTest`, `ResultatsIperf`) | `*_Legacy_v1.json` |
| **All Formats** | Génère l'ensemble des formats en une seule session | `*.csv`, `*.json`, `*_Legacy_v1.json` |

---

## 10. Packaging Autonome & Distribution Sans Dépendance

Pour distribuer le banc de test sur des PC de techniciens ou des laptops de maintenance **sans avoir besoin d'installer Python ni pip** :

Un script de packaging automatisé est fourni à la racine :

```powershell
# Créer le dossier portable autonome (dans ./dist/HelicopterSatComBench/)
python build_standalone.py

# Ou créer un exécutable unique tout-en-un
python build_standalone.py --onefile
```

Le dossier `dist/HelicopterSatComBench` obtenu contient l'ensemble des bibliothèques Python (PySide6, Skyfield, pyqtgraph, etc.), les assets TLE et le binaire iperf3. Il suffit de copier ce dossier sur une clé USB ou un disque cible.

---

## 11. Mode Ligne de Commande (CLI / Headless)

```powershell
# Sélection de site et calcul orbital
python main.py --cli --site kobe --heading 180

# Benchmark satellite + iperf3 de 15s
python main.py --cli --site marignane --server 89.187.160.1 --proto TCP --dir UPLOAD --duration 15 --run-iperf
```

---

## 12. Dépannage & Foire Aux Questions (FAQ)

### Q : Le téléphone ne parvient pas à joindre le serveur web sur le port 8080.
- Cliquez sur **« 🔍 Network Diagnostics »** dans l'application.
- Activez le **Point d'accès sans fil mobile** de Windows sur le PC ou utilisez le partage de connexion USB pour vous affranchir des règles d'isolation Wi-Fi (AP Client Isolation) des réseaux d'entreprise.

### Q : Les formats JSON historiques sont-ils utilisables avec d'anciens outils d'analyse ?
- Oui. Sélectionnez **« Legacy bench.ps1 Archive (JSON v1) »** ou **« All Formats »** dans le panneau d'enregistrement pour obtenir la structure exacte requise par vos scripts d'analyse historiques.
