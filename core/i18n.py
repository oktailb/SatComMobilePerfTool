"""
Internationalization (i18n) Engine for Helicopter SatCom Benchmark
Supports English (en - default), French (fr), and Japanese (ja).
Provides real-time dynamic language switching with listener callbacks.
"""

from typing import Callable

# Global language state: default is English
_CURRENT_LANG = "en"
_LISTENERS: list[Callable[[str], None]] = []

TRANSLATIONS = {
    # -------------------------------------------------------------
    # General & App Header
    # -------------------------------------------------------------
    "app_title": {
        "en": "Helicopter SatCom Benchmark & Orientation Qualifier - EC135",
        "fr": "Banc de Test SatCom Hélicoptère & Qualification d'Assiette - EC135",
        "ja": "ヘリコプター衛星通信ベンチマーク＆姿勢評価システム - EC135",
    },
    "header_title": {
        "en": "HELICOPTER SATCOM BENCHMARK",
        "fr": "BANC DE TEST SATCOM HÉLICOPTÈRE",
        "ja": "ヘリコプター衛星通信ベンチマーク",
    },
    "hdg_label": {
        "en": "HDG",
        "fr": "CAP",
        "ja": "方位",
    },
    "pitch_roll_label": {
        "en": "P: {pitch:+.1f}° | R: {roll:+.1f}°",
        "fr": "T: {pitch:+.1f}° | R: {roll:+.1f}°",
        "ja": "仰角: {pitch:+.1f}° | 横転: {roll:+.1f}°",
    },
    "sat_label": {
        "en": "SAT: {name} (El: {el:.0f}°)",
        "fr": "SAT : {name} (El : {el:.0f}°)",
        "ja": "衛星: {name} (仰角: {el:.0f}°)",
    },
    "no_sat_visible": {
        "en": "SAT: No Satellite Visible",
        "fr": "SAT : Aucun satellite visible",
        "ja": "衛星: 捕捉可能な衛星なし",
    },
    "los_clear": {
        "en": "LOS: CLEAR",
        "fr": "VUE : DÉGAGÉE",
        "ja": "視線: クリア",
    },
    "los_rotor_risk": {
        "en": "LOS: ROTOR SWEEP RISK",
        "fr": "VUE : RISQUE BALAYAGE ROTOR",
        "ja": "視線: ローター干渉リスク",
    },
    "los_masked": {
        "en": "LOS: MASKED / BLOCKED",
        "fr": "VUE : OCCULTÉE / MASQUÉE",
        "ja": "視線: 遮蔽／ブロック",
    },
    "status_ready": {
        "en": "Ready | Skyfield Orbit Engine Active | Ping Monitor Running",
        "fr": "Prêt | Moteur Orbital Skyfield Actif | Sonde Ping en cours",
        "ja": "準備完了 | Skyfield軌道計算稼働中 | Ping監視中",
    },
    "recording_status": {
        "en": "RECORDING FLIGHT SESSION...",
        "fr": "ENREGISTREMENT DE VOL EN COURS...",
        "ja": "フライトセッション記録中...",
    },
    "theme_day": {
        "en": "☀️ Day Mode",
        "fr": "☀️ Mode Jour",
        "ja": "☀️ デイモード",
    },
    "theme_night": {
        "en": "🌙 Night Mode",
        "fr": "🌙 Mode Nuit",
        "ja": "🌙 ナイトモード",
    },

    # -------------------------------------------------------------
    # Visualization Tabs
    # -------------------------------------------------------------
    "tab_radar": {
        "en": "Radar Skyview (360°)",
        "fr": "Radar Skyview (360°)",
        "ja": "スカイビューレーダー (360°)",
    },
    "tab_footprint_map": {
        "en": "🗺️ 2D Coverage Map (Footprints)",
        "fr": "🗺️ Carte Couverture 2D (Footprints)",
        "ja": "🗺️ 2Dカバレッジマップ (フットプリント)",
    },
    "tab_heatmap": {
        "en": "Antenna Polar Heatmap",
        "fr": "Diagramme Polaire d'Antenne",
        "ja": "アンテナ極座標ヒートマップ",
    },
    "tab_mobile": {
        "en": "📱 Smartphone Stream (iOS/Android)",
        "fr": "📱 Smartphone Direct (iOS/Android)",
        "ja": "📱 スマートフォン連携 (iOS/Android)",
    },

    # -------------------------------------------------------------
    # Attitude Widget
    # -------------------------------------------------------------
    "attitude_group": {
        "en": "Helicopter Attitude & Flight Presets",
        "fr": "Attitude Hélicoptère & Profils de Vol",
        "ja": "ヘリコプター姿勢＆フライトプリセット",
    },
    "site_label": {
        "en": "Airbus Site / Location:",
        "fr": "Site Airbus / Position :",
        "ja": "エアバス拠点／座標:",
    },
    "heading_slider": {
        "en": "Heading (HDG):",
        "fr": "Cap (HDG) :",
        "ja": "機首方位 (HDG):",
    },
    "pitch_slider": {
        "en": "Pitch (Nose Up/Down):",
        "fr": "Tangage (Cabré/Piqué) :",
        "ja": "ピッチ (機首上げ/下げ):",
    },
    "roll_slider": {
        "en": "Roll (Bank Angle):",
        "fr": "Roulis (Inclinaison) :",
        "ja": "ロール (バンク角):",
    },
    "sim_profiles": {
        "en": "Flight Simulation:",
        "fr": "Simulation de Vol :",
        "ja": "フライトシミュレーション:",
    },
    "sim_manual": {
        "en": "Manual Control",
        "fr": "Contrôle Manuel",
        "ja": "手動コントロール",
    },
    "sim_yaw_360": {
        "en": "360° Yaw Turn Scan (60s)",
        "fr": "Scan 360° Lacet (60s)",
        "ja": "360° 旋回スキャン (60秒)",
    },
    "sim_pitch_osc": {
        "en": "Pitch Oscillation (±20°)",
        "fr": "Oscillation Tangage (±20°)",
        "ja": "ピッチ振動 (±20°)",
    },
    "sim_bank_turn": {
        "en": "Coordinated Bank Turn",
        "fr": "Virage Incliné Coordonné",
        "ja": "旋回バンク飛行",
    },
    "btn_reset_attitude": {
        "en": "Reset Level Attitude",
        "fr": "Remettre à Plat",
        "ja": "水平姿勢にリセット",
    },

    # -------------------------------------------------------------
    # Charts & Live Metrics
    # -------------------------------------------------------------
    "chart_throughput": {
        "en": "Instantaneous Throughput (Mbps)",
        "fr": "Débit Instantané (Mbps)",
        "ja": "瞬間スループット (Mbps)",
    },
    "chart_latency_jitter": {
        "en": "Latency RTT (ms) & Jitter (ms)",
        "fr": "Latence RTT (ms) & Gigue (ms)",
        "ja": "遅延 RTT (ms) ＆ ジッター (ms)",
    },
    "chart_loss_retrans": {
        "en": "Packet Loss (%) & TCP Retransmissions",
        "fr": "Pertes de Paquets (%) & Retransmissions TCP",
        "ja": "パケット損失率 (%) ＆ TCP再送数",
    },

    # -------------------------------------------------------------
    # Control Panel
    # -------------------------------------------------------------
    "bench_iface_label": {
        "en": "SatCom Network Adapter (Ping/iperf3):",
        "fr": "Carte Réseau SatCom (Ping/iperf3) :",
        "ja": "SatCom ネットワークカード (Ping/iperf3):",
    },
    "iface_auto_default": {
        "en": "⭐ System Default Route (Auto)",
        "fr": "⭐ Route Système par Défaut (Auto)",
        "ja": "⭐ システム既定ルート (自動)",
    },
    "ctrl_test_config": {
        "en": "Benchmark & Constellation Configuration",
        "fr": "Configuration Benchmark & Constellation",
        "ja": "ベンチマーク＆衛星コンステレーション設定",
    },
    "fte_ops_title": {
        "en": "🚀 Flight Test Engineer (FTE) - 1-Click Operations",
        "fr": "🚀 Essais en Vol (FTE) - Opérations 1-Clic",
        "ja": "🚀 飛行試験（FTE）- ワンクリック操作",
    },
    "fte_stepper_idle": {
        "en": "Status: Idle | Ready for Flight Profile",
        "fr": "État : En attente | Prêt pour Profil d'Essai",
        "ja": "状態: 待機中 | 試験プロファイル待機",
    },
    "fte_stepper_phase_1": {
        "en": "Phase 1/4: 📥 Video / Voice DL (UDP Stream)",
        "fr": "Phase 1/4 : 📥 Flux Vidéo / Voix bord (UDP Download)",
        "ja": "フェーズ 1/4: 📥 音声・映像受信 (UDP Download)",
    },
    "fte_stepper_phase_2": {
        "en": "Phase 2/4: 📤 Sensor Telemetry UL (UDP Stream)",
        "fr": "Phase 2/4 : 📤 Télémesure Capteurs -> Sol (UDP Upload)",
        "ja": "フェーズ 2/4: 📤 機体テレメトリ送信 (UDP Upload)",
    },
    "fte_stepper_phase_3": {
        "en": "Phase 3/4: 📥 Data Files DL (TCP Download)",
        "fr": "Phase 3/4 : 📥 Données / Fichiers Sol -> Bord (TCP Download)",
        "ja": "フェーズ 3/4: 📥 データ・ファイル受信 (TCP Download)",
    },
    "fte_stepper_phase_4": {
        "en": "Phase 4/4: 📤 Heavy Data Uplink (TCP Upload)",
        "fr": "Phase 4/4 : 📤 Envoi Fichiers Lourds -> Sol (TCP Upload)",
        "ja": "フェーズ 4/4: 📤 大容量データ送信 (TCP Upload)",
    },
    "fte_stepper_audit_360": {
        "en": "🛰️ 360° Orbit Audit: Continuous GPS Telemetry Stream (Performing 360° Turn)...",
        "fr": "🛰️ Audit 360° : Envoi continu télémétrie GPS (Virage 360° en cours...)",
        "ja": "🛰️ 360°旋回診断中: GPSテレメトリ連続送信 (360°旋回飛行を実施中)...",
    },
    "advanced_toggle_show": {
        "en": "▼ ⚙️ Show Advanced Settings & Manual Single Probe",
        "fr": "▼ ⚙️ Afficher Paramètres Avancés & Test Manuel Unitaire",
        "ja": "▼ ⚙️ 詳細設定＆単一テストを表示",
    },
    "advanced_toggle_hide": {
        "en": "▲ ⚙️ Hide Advanced Settings",
        "fr": "▲ ⚙️ Masquer Paramètres Avancés",
        "ja": "▲ ⚙️ 詳細設定を非表示",
    },
    "btn_start_360_audit": {
        "en": "🛰️ 360° Tracking / GPS Masking Audit",
        "fr": "🛰️ Audit Masquage 360° / Télémétrie GPS",
        "ja": "🛰️ 360°遮蔽＆GPSテレメトリ診断",
    },
    "btn_start_suite_dynamic": {
        "en": "🚀 Full Suite (4 × {dur}s = {total}s)",
        "fr": "🚀 Suite Complète (4 × {dur}s = {total}s)",
        "ja": "🚀 総合テスト (4 × {dur}秒 = {total}秒)",
    },
    "btn_start_suite_dyn": {
        "en": "🚀 Full Suite (4 × {dur}s = {total}s)",
        "fr": "🚀 Suite Complète (4 × {dur}s = {total}s)",
        "ja": "🚀 総合テスト (4 × {dur}秒 = {total}秒)",
    },
    "phase_duration_label": {
        "en": "Phase Duration:",
        "fr": "Durée Phase :",
        "ja": "フェーズ時間:",
    },
    "constellation_label": {
        "en": "Constellation:",
        "fr": "Constellation :",
        "ja": "衛星群:",
    },
    "btn_force_tle": {
        "en": "🔄 Force TLE Update",
        "fr": "🔄 Forcer màj TLE",
        "ja": "🔄 TLE強制更新",
    },
    "server_label": {
        "en": "iperf3 Target Server IP:",
        "fr": "IP Serveur Cible iperf3 :",
        "ja": "iperf3 ターゲットサーバーIP:",
    },
    "server_location_label": {
        "en": "Region / Location:",
        "fr": "Région / Localisation :",
        "ja": "地域・ロケーション:",
    },
    "server_preset_label": {
        "en": "Preset Server:",
        "fr": "Serveur Prédéfini :",
        "ja": "プリセットサーバー:",
    },
    "region_all": {
        "en": "🌍 All Regions",
        "fr": "🌍 Toutes les Régions",
        "ja": "🌍 すべての地域",
    },
    "region_jp_asia": {
        "en": "🇯🇵 Japan & Asia-Pacific",
        "fr": "🇯🇵 Japon & Asie-Pacifique",
        "ja": "🇯🇵 日本・アジア太平洋",
    },
    "region_europe": {
        "en": "🇪🇺 France & Europe",
        "fr": "🇪🇺 France & Europe",
        "ja": "🇪🇺 フランス・ヨーロッパ",
    },
    "region_north_america": {
        "en": "🇺🇸 North America",
        "fr": "🇺🇸 Amérique du Nord",
        "ja": "🇺🇸 北米",
    },
    "region_local": {
        "en": "🖥️ Local Loopback (127.0.0.1)",
        "fr": "🖥️ Boucle Locale Embarquée (127.0.0.1)",
        "ja": "🖥️ 内蔵ループバック (127.0.0.1)",
    },
    "region_custom": {
        "en": "✏️ Custom / Manual Entry",
        "fr": "✏️ Saisie Libre / Personnalisée",
        "ja": "✏️ 手動入力・カスタム",
    },
    "btn_probe_server": {
        "en": "🔍 Test",
        "fr": "🔍 Tester",
        "ja": "🔍 接続テスト",
    },
    "chk_local_server": {
        "en": "🖥️ Local Server (127.0.0.1)",
        "fr": "🖥️ Serveur Local Embarqué (127.0.0.1)",
        "ja": "🖥️ 内蔵ローカルサーバー (127.0.0.1)",
    },
    "server_probe_ok": {
        "en": "✔ Server {server}:5201 is online and ready.",
        "fr": "✔ Serveur {server}:5201 en ligne et opérationnel.",
        "ja": "✔ サーバー {server}:5201 は正常に稼働しています。",
    },
    "server_probe_fail": {
        "en": "❌ Server {server}:5201 unreachable: {error}",
        "fr": "❌ Serveur {server}:5201 injoignable : {error}",
        "ja": "❌ サーバー {server}:5201 接続エラー: {error}",
    },
    "server_status_desc_online": {
        "en": "🟢 Online (TCP RTT ~{rtt} ms)",
        "fr": "🟢 En ligne (RTT TCP ~{rtt} ms)",
        "ja": "🟢 オンライン (TCP RTT ~{rtt} ms)",
    },
    "lbl_server_status_title": {
        "en": "Server Status:",
        "fr": "Statut Serveur :",
        "ja": "サーバー状態:",
    },
    "server_status_desc_busy": {
        "en": "🟠 Server Busy (another test in progress - try again later)",
        "fr": "🟠 Serveur Occupé (test en cours par un autre client - réessayez plus tard)",
        "ja": "🟠 サーバー混雑中 (他クライアントがテスト中 - しばらくお待ちください)",
    },
    "server_status_desc_offline": {
        "en": "🔴 Offline / Unreachable ({msg})",
        "fr": "🔴 Inaccessible / Hors ligne ({msg})",
        "ja": "🔴 オフライン / 接続不可 ({msg})",
    },
    "server_status_desc_checking": {
        "en": "🔄 Checking server availability...",
        "fr": "🔄 Test de disponibilité du serveur...",
        "ja": "🔄 接続確認中...",
    },
    "server_status_desc_unknown": {
        "en": "⚪ Status unknown (click 🔄 to check)",
        "fr": "⚪ Statut non testé (cliquer 🔄 pour tester)",
        "ja": "⚪ 未確認 (🔄 をクリックして確認)",
    },
    "server_status_desc_local_ready": {
        "en": "🟢 Local iperf3 server ready (127.0.0.1:5201)",
        "fr": "🟢 Serveur local iperf3 opérationnel (127.0.0.1:5201)",
        "ja": "🟢 内蔵ローカルサーバー稼働中 (127.0.0.1:5201)",
    },
    "server_status_desc_local_stopped": {
        "en": "⚪ Local server stopped (Check box to start)",
        "fr": "⚪ Serveur local arrêté (Cocher la case pour démarrer)",
        "ja": "⚪ 内蔵ローカルサーバー停止中 (開始するにはチェック)",
    },
    "server_status_busy_badge": {
        "en": "Busy",
        "fr": "Occupé",
        "ja": "ビジー",
    },
    "server_status_offline_badge": {
        "en": "Offline",
        "fr": "Inaccessible",
        "ja": "停止中",
    },
    "btn_refresh_server_tip": {
        "en": "Refresh server health & availability (Fast TCP ping)",
        "fr": "Actualiser la disponibilité du serveur (Ping TCP rapide)",
        "ja": "サーバー稼働状態を今すぐ再確認 (高速TCP Ping)",
    },
    "proto_label": {
        "en": "Protocol:",
        "fr": "Protocole :",
        "ja": "プロトコル:",
    },
    "direction_label": {
        "en": "Direction:",
        "fr": "Sens :",
        "ja": "通信方向:",
    },
    "duration_label": {
        "en": "Duration (s):",
        "fr": "Durée (s) :",
        "ja": "測定時間 (秒):",
    },
    "bandwidth_label": {
        "en": "Target Bandwidth:",
        "fr": "Débit Cible :",
        "ja": "目標帯域幅:",
    },
    "btn_start_single": {
        "en": "▶ Start Single Test",
        "fr": "▶ Démarrer Test Simple",
        "ja": "▶ 単一テスト開始",
    },
    "btn_start_suite": {
        "en": "🚀 Full 4-Phase Suite (40s)",
        "fr": "🚀 Suite Complète 4 Phases (40s)",
        "ja": "🚀 4フェーズ総合テスト (40秒)",
    },
    "btn_stop_test": {
        "en": "⏹ Stop Test",
        "fr": "⏹ Arrêter Test",
        "ja": "⏹ テスト停止",
    },
    "ctrl_record_group": {
        "en": "Flight Session Recorder",
        "fr": "Enregistreur de Session de Vol",
        "ja": "フライトセッションレコーダー",
    },
    "session_name_label": {
        "en": "Session Name:",
        "fr": "Nom de Session :",
        "ja": "セッション名:",
    },
    "export_format_label": {
        "en": "Export Format:",
        "fr": "Format d'Export :",
        "ja": "エクスポート形式:",
    },
    "format_consolidated_v2": {
        "en": "Consolidated Telemetry (JSON v2 + CSV)",
        "fr": "Télémétrie Consolidée (JSON v2 + CSV)",
        "ja": "統合テレメトリ (JSON v2 + CSV)",
    },
    "format_legacy_v1": {
        "en": "Legacy bench.ps1 Archive (JSON v1)",
        "fr": "Archive Héritée bench.ps1 (JSON v1)",
        "ja": "レガシー bench.ps1 形式 (JSON v1)",
    },
    "format_all": {
        "en": "All Formats (JSON v1 + JSON v2 + CSV)",
        "fr": "Tous les Formats (JSON v1 + JSON v2 + CSV)",
        "ja": "全形式一括出力 (JSON v1 + v2 + CSV)",
    },
    "btn_record_start": {
        "en": "● Record Flight (REC)",
        "fr": "● Enregistrer Vol (REC)",
        "ja": "● 記録開始 (REC)",
    },
    "btn_record_stop": {
        "en": "■ Stop & Export",
        "fr": "■ Arrêter & Exporter",
        "ja": "■ 停止＆エクスポート",
    },

    # -------------------------------------------------------------
    # Smartphone Stream & QR Code Widget
    # -------------------------------------------------------------
    "mobile_mode_group": {
        "en": "1. Smartphone Link Method (100% Free)",
        "fr": "1. Méthode de Liaison Smartphone (100% Gratuite)",
        "ja": "1. スマホ接続方式 (完全無料)",
    },
    "mode_web_qr": {
        "en": "🌐 Direct Web Sensor + Live QR Code (Zero Install - Safari/Chrome)",
        "fr": "🌐 Mode Web Direct avec QR Code (Zéro-Installation - Safari/Chrome)",
        "ja": "🌐 ダイレクトWebセンサー ＆ QRコード (インストール不要 - Safari/Chrome)",
    },
    "mode_udp": {
        "en": "📶 UDP Stream (Phyphox Free / HyperIMU)",
        "fr": "📶 Mode UDP (Phyphox Gratuit / HyperIMU)",
        "ja": "📶 UDPストリーム (Phyphox / HyperIMU)",
    },
    "mode_serial": {
        "en": "🔵 Bluetooth Serial (COM Port - Android)",
        "fr": "🔵 Mode Bluetooth Série (Port COM - Android)",
        "ja": "🔵 Bluetoothシリアル (COMポート - Android)",
    },
    "mobile_connect_group": {
        "en": "2. Instant QR Connection & Instructions",
        "fr": "2. Connexion Flash par QR Code & Instructions",
        "ja": "2. QRコード接続＆セットアップガイド",
    },
    "network_iface_label": {
        "en": "Network Adapter:",
        "fr": "Carte Réseau :",
        "ja": "ネットワークカード:",
    },
    "btn_refresh": {
        "en": "🔄 Refresh",
        "fr": "🔄 Rafraîchir",
        "ja": "🔄 更新",
    },
    "btn_open_pc": {
        "en": "🌐 Open on this PC",
        "fr": "🌐 Ouvrir sur ce PC",
        "ja": "🌐 このPCで開く",
    },
    "btn_diag_net": {
        "en": "🔍 Network Diagnostics",
        "fr": "🔍 Diagnostic Réseau",
        "ja": "🔍 ネットワーク診断",
    },
    "listening_port_label": {
        "en": "Listening Port:",
        "fr": "Port d'écoute :",
        "ja": "受信ポート:",
    },
    "com_port_label": {
        "en": "Bluetooth COM Port:",
        "fr": "Port COM Bluetooth :",
        "ja": "Bluetooth COMポート:",
    },
    "qr_card_title": {
        "en": "📷 SCAN QR CODE",
        "fr": "📷 SCANNER QR",
        "ja": "📷 QRコードをスキャン",
    },
    "web_instructions": {
        "en": (
            "✨ <b>INSTANT CONNECTION:</b><br>"
            "1. Connect smartphone to PC's Wi-Fi (or mobile 4G/5G hotspot).<br>"
            "2. <b>Scan the QR Code</b> with phone camera (iPhone / Android).<br>"
            "3. Tap <b>« ACTIVATE SENSORS »</b>: Heading, Pitch, Roll & GPS stream live at 20 Hz!<br>"
            "☀️ <i>Screen is kept automatically awake (anti-sleep built-in).</i>"
        ),
        "fr": (
            "✨ <b>CONNEXION INSTANTANÉE :</b><br>"
            "1. Connectez le smartphone au Wi-Fi du PC (ou partage de connexion 4G/5G).<br>"
            "2. <b>Scannez le QR Code</b> avec l'appareil photo du téléphone (iPhone / Android).<br>"
            "3. Appuyez sur <b>« ACTIVER LES CAPTEURS »</b> : le Cap, Tangage, Roulis et GPS sont transmis en direct à 20 Hz !<br>"
            "☀️ <i>L'écran reste allumé automatiquement (anti-veille intégré).</i>"
        ),
        "ja": (
            "✨ <b>インスタント接続手順:</b><br>"
            "1. スマホをPCと同じWi-Fi（またはスマホのテザリング）に接続します。<br>"
            "2. スマホのカメラで<b>QRコードをスキャン</b>します (iPhone / Android)。<br>"
            "3. <b>「センサーを有効化」</b>をタップ: 方位・ピッチ・ロール・GPSが20Hzでリアルタイム送信されます！<br>"
            "☀️ <i>画面のスリープ防止（自動点灯維持）が自動で有効化されます。</i>"
        ),
    },
    "udp_instructions": {
        "en": "📱 <b>Open-Source App « Phyphox »</b> : Configure UDP broadcast to <b>{ip}:{port}</b>.",
        "fr": "📱 <b>Application Gratuite « Phyphox »</b> : Configurez l'envoi réseau UDP vers <b>{ip}:{port}</b>.",
        "ja": "📱 <b>無料アプリ「Phyphox」</b> : 送信先をUDP <b>{ip}:{port}</b> に設定してください。",
    },
    "serial_instructions": {
        "en": "🔵 <b>Bluetooth Serial (Android) :</b> Pair smartphone in Windows -> Select COM port.",
        "fr": "🔵 <b>Bluetooth Série (Android) :</b> Appairez le smartphone dans Windows -> Sélectionnez le port COM.",
        "ja": "🔵 <b>Bluetoothシリアル (Android) :</b> Windowsでペアリング後、COMポートを選択してください。",
    },
    "mobile_ctrl_group": {
        "en": "3. Control & Helicopter Alignment (Tare)",
        "fr": "3. Contrôle & Alignement Hélicoptère (Tare)",
        "ja": "3. コントロール＆ヘリコプター軸キャリブレーション (風袋引き)",
    },
    "btn_start_receiver": {
        "en": "Start Receiver (Start)",
        "fr": "Démarrer le Récepteur (Start)",
        "ja": "受信機を起動 (Start)",
    },
    "btn_stop_receiver": {
        "en": "Stop Receiver (Stop)",
        "fr": "Arrêter le Récepteur (Stop)",
        "ja": "受信機を停止 (Stop)",
    },
    "btn_tare": {
        "en": "🎯 Align / Tare (Heli Axis)",
        "fr": "🎯 Aligner / Tare (Axe Hélicoptère)",
        "ja": "🎯 ヘリ軸キャリブレーション (風袋引き)",
    },
    "btn_reset_tare": {
        "en": "Reset Tare",
        "fr": "Réinitialiser Tare",
        "ja": "キャリブレーション初期化",
    },
    "badge_state_stopped": {
        "en": "Status: STOPPED",
        "fr": "État : ARRÊTÉ",
        "ja": "状態: 停止中",
    },
    "badge_state_active": {
        "en": "Status: ACTIVE",
        "fr": "État : ACTIF",
        "ja": "状態: 稼働中",
    },
    "badge_packets": {
        "en": "Packets: {count}",
        "fr": "Paquets reçus : {count}",
        "ja": "受信パケット数: {count}",
    },
    "badge_tare_val": {
        "en": "Tare: HDG {hdg:.1f}° | P {pitch:.1f}°",
        "fr": "Tare : Cap {hdg:.1f}° | T {pitch:.1f}°",
        "ja": "補正値: 方位 {hdg:.1f}° | 仰角 {pitch:.1f}°",
    },
    "chk_https": {
        "en": "🔐 Secure HTTPS Mode (Required to unlock Mobile GPS & Gyroscopes)",
        "fr": "🔐 Mode Sécurisé HTTPS (Requis pour débloquer GPS & Gyroscopes)",
        "ja": "🔐 セキュアHTTPSモード (スマホのGPS＆ジャイロを完全許可)",
    },
    "https_tip": {
        "en": "💡 <b>HTTPS Note:</b> When opening on phone, tap <b>« Advanced / Proceed »</b> once to authorize local self-signed certificate.",
        "fr": "💡 <b>Note HTTPS :</b> À l'ouverture sur le téléphone, appuyez sur <b>« Paramètres avancés / Continuer »</b> pour autoriser le certificat local.",
        "ja": "💡 <b>HTTPS利用時の注意:</b> スマホの初回アクセス時に<b>「詳細設定 / サイトへ移動」</b>をタップして自己署名証明書を許可してください。",
    },
    "smoothing_label": {
        "en": "Orientation Smoothing (Anti-Jitter Filter):",
        "fr": "Lissage d'Orientation (Filtre Anti-Sauts) :",
        "ja": "姿勢スムージング (ジッター低減フィルター):",
    },
    "smooth_off": {
        "en": "Raw (No Filter)",
        "fr": "Brut (Sans Filtre)",
        "ja": "生データ (フィルター無効)",
    },
    "smooth_low": {
        "en": "Low (Fast Response)",
        "fr": "Faible (Réponse Rapide)",
        "ja": "弱 (高速応答)",
    },
    "smooth_med": {
        "en": "Medium (Optimal Flight)",
        "fr": "Moyen (Optimal Vol)",
        "ja": "中 (フライト最適化)",
    },
    "smooth_high": {
        "en": "High (Ultra Smooth)",
        "fr": "Fort (Ultra Lissé)",
        "ja": "強 (超高平滑化)",
    },
    "tare_dialog_title": {
        "en": "Tare Calibrated",
        "fr": "Tare Calibrée",
        "ja": "風袋引き完了",
    },
    "tare_dialog_msg": {
        "en": "Smartphone orientation aligned with helicopter longitudinal axis!\nOffsets: Heading: {hdg:.1f}°, Pitch: {pitch:.1f}°, Roll: {roll:.1f}°",
        "fr": "Orientation du smartphone alignée avec l'axe longitudinal de l'hélicoptère !\nDécalages : Cap: {hdg:.1f}°, Tangage: {pitch:.1f}°, Roulis: {roll:.1f}°",
        "ja": "スマートフォンの向きがヘリコプターの前後軸に補正されました！\nオフセット値: 方位: {hdg:.1f}°、ピッチ: {pitch:.1f}°、ロール: {roll:.1f}°",
    },

    "diag_dlg_title": {
        "en": "Network & Smartphone Connectivity Diagnostics",
        "fr": "Diagnostic Réseau & Connexion Smartphone",
        "ja": "ネットワーク＆スマホ接続診断",
    },
    "diag_header": {
        "en": "🔍 Network & Smartphone Connectivity Diagnostic",
        "fr": "🔍 Diagnostic de Connectivité Réseau & Smartphone",
        "ja": "🔍 ネットワーク＆スマホ接続診断",
    },
    "diag_web_status": {
        "en": "Web Server Status:",
        "fr": "État du Serveur Web :",
        "ja": "Webサーバー状態:",
    },
    "diag_running": {
        "en": "RUNNING (Port {port})",
        "fr": "ACTIF (Port {port})",
        "ja": "稼働中 (ポート {port})",
    },
    "diag_stopped": {
        "en": "STOPPED",
        "fr": "ARRÊTÉ",
        "ja": "停止中",
    },
    "diag_loopback_probe": {
        "en": "Local Loopback Probe (127.0.0.1:{port}):",
        "fr": "Sonde Locale Loopback (127.0.0.1:{port}) :",
        "ja": "ローカルループバックテスト (127.0.0.1:{port}):",
    },
    "diag_passed": {
        "en": "PASSED (200 OK)",
        "fr": "RÉUSSI (200 OK)",
        "ja": "成功 (200 OK)",
    },
    "diag_failed": {
        "en": "FAILED",
        "fr": "ÉCHEC",
        "ja": "失敗",
    },
    "diag_ifaces_title": {
        "en": "Detected Network Interfaces:",
        "fr": "Cartes Réseau Détectées :",
        "ja": "検出されたネットワークインターフェース:",
    },
    "diag_recom_title": {
        "en": "Recommendations & Troubleshooting:",
        "fr": "Recommandations & Dépannage :",
        "ja": "推奨事項＆トラブルシューティング:",
    },
    "diag_rec_loopback_ok": {
        "en": "✔ Local Web Service is listening and responding properly on 0.0.0.0:{port}",
        "fr": "✔ Le service web local écoute et répond correctement sur 0.0.0.0:{port}",
        "ja": "✔ ローカルWebサービスは 0.0.0.0:{port} で正常に応答しています",
    },
    "diag_rec_loopback_fail": {
        "en": "❌ Local web server loopback failed. Check if port {port} is occupied.",
        "fr": "❌ Échec de la boucle locale du serveur web. Vérifiez si le port {port} est occupé.",
        "ja": "❌ ローカルWebサーバーのループバックに失敗しました。ポート {port} が占有されていないか確認してください。",
    },
    "diag_rec_ap_isolation": {
        "en": "💡 <b>Corporate Wi-Fi Client Isolation</b>: Corporate or guest Wi-Fi networks block devices from communicating with each other. Enable <b>Windows Mobile Hotspot</b> on the PC or use <b>USB Tethering</b>.",
        "fr": "💡 <b>Isolation Wi-Fi d'entreprise</b> : Les réseaux d'entreprise interdisent aux appareils de communiquer entre eux. Activez le <b>Point d'accès sans fil mobile</b> de Windows ou utilisez le <b>Partage de connexion USB</b>.",
        "ja": "💡 <b>社内Wi-Fiクライアント分離</b>: 社内やゲストWi-Fiは機器同士の通信を遮断します。PCの<b>「モバイルホットスポット」</b>を有効にするか、<b>USBテザリング</b>を使用してください。",
    },
    "diag_rec_firewall": {
        "en": "💡 <b>Windows Firewall</b>: Ensure Python is allowed in Windows Defender Firewall rules for Private and Public networks.",
        "fr": "💡 <b>Pare-feu Windows</b> : Vérifiez que Python est autorisé dans les règles du Pare-feu Windows Defender pour les réseaux privés et publics.",
        "ja": "💡 <b>Windowsファイアウォール</b>: Windows DefenderファイアウォールでPythonの通信が許可されていることを確認してください。",
    },
    "diag_rec_permissions": {
        "en": "💡 <b>iOS / Android Permissions</b>: Ensure you tap 'ACTIVATE SENSORS' on the smartphone web page and allow motion/orientation permissions.",
        "fr": "💡 <b>Permissions Capteurs iOS / Android</b> : Appuyez sur 'ACTIVER LES CAPTEURS' sur le smartphone et validez l'accès aux capteurs.",
        "ja": "💡 <b>iOS / Android センサー権限</b>: スマホのWeb画面で「センサーを有効化」をタップし、センサーへのアクセスを許可してください。",
    },
    "diag_btn_close": {
        "en": "OK / Close",
        "fr": "OK / Fermer",
        "ja": "OK / 閉じる",
    },

    # -------------------------------------------------------------
    # Heatmap Widget
    # -------------------------------------------------------------
    "heatmap_title": {
        "en": "Antenna Radiation Polar Heatmap (360°)",
        "fr": "Diagramme de Rayonnement Polaire d'Antenne (360°)",
        "ja": "アンテナ放射極座標ヒートマップ (360°)",
    },
    "heatmap_btn_reset": {
        "en": "Clear Heatmap",
        "fr": "Effacer Diagramme",
        "ja": "ヒートマップ消去",
    },
    "heatmap_btn_export": {
        "en": "Export Heatmap Image",
        "fr": "Exporter Image",
        "ja": "画像エクスポート",
    },

    # -------------------------------------------------------------
    # Radar Widget
    # -------------------------------------------------------------
    "radar_legend_rotor": {
        "en": "Main Rotor Disk (El >= 60°)",
        "fr": "Disque Rotor Principal (El >= 60°)",
        "ja": "メインローターディスク (仰角 >= 60°)",
    },
    "radar_legend_tail": {
        "en": "Tail Boom Mask (El < 25°)",
        "fr": "Masque Poutre de Queue (El < 25°)",
        "ja": "テールブーム遮蔽 (仰角 < 25°)",
    },
    "radar_alt": {
        "en": "Alt: {alt}m",
        "fr": "Alt : {alt}m",
        "ja": "高度: {alt}m",
    },
    "sat_badge_full": {
        "en": "🛰️ {name} | El: {el}° | Az: {az}°{dist}",
        "fr": "🛰️ {name} | El : {el}° | Az : {az}°{dist}",
        "ja": "🛰️ {name} | 仰角: {el}° | 方位角: {az}°{dist}",
    },

    # -------------------------------------------------------------
    # 2D Footprint Map Widget & Tile Manager
    # -------------------------------------------------------------
    "map_btn_center": {
        "en": "🎯 Center Aircraft",
        "fr": "🎯 Centrer Aéronef",
        "ja": "🎯 機体位置へ移動",
    },
    "map_btn_world": {
        "en": "🌐 World View",
        "fr": "🌐 Vue Monde",
        "ja": "🌐 全世界表示",
    },
    "map_btn_footprints_on": {
        "en": "👁️ Footprints: ON",
        "fr": "👁️ Cercles: ON",
        "ja": "👁️ カバレッジ: ON",
    },
    "map_btn_footprints_off": {
        "en": "👁️ Footprints: OFF",
        "fr": "👁️ Cercles: OFF",
        "ja": "👁️ カバレッジ: OFF",
    },
    "map_btn_night_on": {
        "en": "🌙 Night: ON",
        "fr": "🌙 Nuit: ON",
        "ja": "🌙 ナイト: ON",
    },
    "map_btn_night_off": {
        "en": "🌙 Night: OFF",
        "fr": "🌙 Nuit: OFF",
        "ja": "🌙 ナイト: OFF",
    },
    "map_btn_day": {
        "en": "☀️ Day",
        "fr": "☀️ Jour",
        "ja": "☀️ デイ",
    },
    "map_zoom_label": {
        "en": "🔍 Zoom: {z}/19",
        "fr": "🔍 Zoom: {z}/19",
        "ja": "🔍 ズーム: {z}/19",
    },
    "map_aircraft_label": {
        "en": "Aircraft ({lat}, {lon})",
        "fr": "Aéronef ({lat}, {lon})",
        "ja": "航空機 ({lat}, {lon})",
    },
    "map_legend_bar": {
        "en": "Ground Footprint: {radius} | Covered: {sats} sat | Zoom: {zoom}/19 (OSM)",
        "fr": "Empreinte sol : {radius} | Couvert : {sats} sat | Zoom : {zoom}/19 (OSM)",
        "ja": "地上フットプリント: {radius} | 捕捉: {sats} 衛星 | ズーム: {zoom}/19 (OSM)",
    },
    "map_legend_prefetch": {
        "en": " | ⚡ Prefetch: {count}",
        "fr": " | ⚡ Précharge : {count}",
        "ja": " | ⚡ 先行読込: {count}",
    },
    "map_status_title": {
        "en": "🗺️ OpenStreetMap: {constellation} ({count} sats, Radius ~{radius} km) | {status}",
        "fr": "🗺️ OpenStreetMap : {constellation} ({count} sats, Rayon ~{radius} km) | {status}",
        "ja": "🗺️ OpenStreetMap: {constellation} ({count} 衛星, 半径 ~{radius} km) | {status}",
    },
    "map_status_computing": {
        "en": "🗺️ OpenStreetMap: {constellation} (Computing...)",
        "fr": "🗺️ OpenStreetMap : {constellation} (Calcul en cours...)",
        "ja": "🗺️ OpenStreetMap: {constellation} (計算中...)",
    },
    "map_status_perf_paused": {
        "en": "⏸️ [Perf Test Active - Map Downloads Suspended]",
        "fr": "⏸️ [Test Perf actif - Téléchargement suspendu]",
        "ja": "⏸️ [ベンチマーク実行中 - 地図ダウンロード停止中]",
    },
    "map_status_covered": {
        "en": "✅ Covered ({count} sat)",
        "fr": "✅ Couvert ({count} sat)",
        "ja": "✅ カバレッジ内 ({count} 衛星)",
    },
    "map_status_no_coverage": {
        "en": "❌ Out of Direct Coverage",
        "fr": "❌ Hors couverture directe",
        "ja": "❌ カバレッジ外",
    },
    "map_tag_prefetch": {
        "en": " [⚡ Prefetch: {count} tiles]",
        "fr": " [⚡ Précharge: {count} dalles]",
        "ja": " [⚡ 先行読込: {count} 枚]",
    },
    "map_tile_status_active": {
        "en": "✅ Map download active",
        "fr": "✅ Téléchargement carte actif",
        "ja": "✅ 地図ダウンロード稼働中",
    },
    "map_tile_status_suspended": {
        "en": "⏸️ Map download suspended (Network test active)",
        "fr": "⏸️ Téléchargement carte suspendu (Test réseau actif)",
        "ja": "⏸️ 地図ダウンロード停止中 (ネットワークテスト実行中)",
    },
}


def get_current_language() -> str:
    """Returns currently selected language code ('en', 'fr', 'ja')."""
    return _CURRENT_LANG


def set_language(lang_code: str):
    """Sets current language and notifies registered listeners."""
    global _CURRENT_LANG
    if lang_code in ("en", "fr", "ja"):
        _CURRENT_LANG = lang_code
        for listener in _LISTENERS:
            try:
                listener(lang_code)
            except Exception:
                pass


def register_language_listener(callback: Callable[[str], None]):
    """Registers a UI widget listener to receive language change notifications."""
    if callback not in _LISTENERS:
        _LISTENERS.append(callback)


def t(key: str, **kwargs) -> str:
    """Translates a key into current language string with optional format arguments."""
    entry = TRANSLATIONS.get(key)
    if not entry:
        return key
    text = entry.get(_CURRENT_LANG, entry.get("en", key))
    if kwargs:
        try:
            return text.format(**kwargs)
        except Exception:
            return text
    return text
