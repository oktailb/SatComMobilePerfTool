import 'dart:async';
import 'package:flutter/material.dart';
import 'package:wakelock_plus/wakelock_plus.dart';
import 'package:satcom_mobile_perf/data/services/flight_sensors_service.dart';
import 'package:satcom_mobile_perf/data/services/network_benchmark_service.dart';
import 'package:satcom_mobile_perf/data/services/raw_flight_recorder_service.dart';
import 'package:satcom_mobile_perf/data/services/sgp4_orbital_service.dart';
import 'package:satcom_mobile_perf/domain/models/attitude_state.dart';
import 'package:satcom_mobile_perf/domain/models/network_metric.dart';
import 'package:satcom_mobile_perf/domain/models/session_models.dart';
import 'package:satcom_mobile_perf/ui/widgets/fused_compass_map_widget.dart';

class CockpitHomeScreen extends StatefulWidget {
  const CockpitHomeScreen({super.key});

  @override
  State<CockpitHomeScreen> createState() => _CockpitHomeScreenState();
}

class _CockpitHomeScreenState extends State<CockpitHomeScreen> {
  final _orbitalService = Sgp4OrbitalService();
  final _sensorsService = FlightSensorsService();
  final _netService = NetworkBenchmarkService();
  final _recorderService = RawFlightRecorderService();

  AttitudeState _attitude = AttitudeState(timestamp: DateTime.now());
  LiveNetworkMetric _netMetric = LiveNetworkMetric(timestamp: DateTime.now());
  List<SatellitePosition> _visibleSats = [];
  List<SatelliteFootprint> _footprints = [];
  final List<double> _kbpsHistory = [];

  // Rolling 15s (~30 samples at 2 Hz) and Total Session Averages for Flight Test Engineer
  final List<double> _rollingKbps = [];
  final List<double> _rollingRtt = [];
  final List<double> _rollingJitter = [];
  final List<double> _rollingLoss = [];
  double _sumSessionKbps = 0.0;
  int _cntSessionKbps = 0;
  double _sumSessionRtt = 0.0;
  double _sumSessionJitter = 0.0;
  int _cntSessionRtt = 0;
  double _sumSessionLoss = 0.0;
  int _cntSessionLoss = 0;

  // Configuration State
  String _selectedConstellation = 'Starlink';
  ServerEndpointPreset _selectedServerPreset = ServerEndpointPreset.presets.first;
  final TextEditingController _customServerCtrl =
      TextEditingController(text: '89.187.160.1');
  BandwidthPreset _selectedBandwidth = BandwidthPreset.fromId('100M');

  // By default, AUTO 4-Mode Time-Division Multiplexing is enabled so the Flight Test Engineer
  // does not have to guess between UDP/TCP or UP/DOWN.
  bool _autoCycleFourModes = true;
  TestPhaseMode _selectedMode = TestPhaseMode.udpDownload;
  bool _isStoppingOrExporting = false;

  bool? _serverOnline;

  Timer? _orbitalAndRecordTimer;
  StreamSubscription<AttitudeState>? _attSub;
  StreamSubscription<LiveNetworkMetric>? _netSub;

  @override
  void initState() {
    super.initState();
    _initServices();
  }

  void _showToast(String message, {int durationMs = 2200}) {
    if (!mounted) return;
    final messenger = ScaffoldMessenger.maybeOf(context);
    if (messenger == null) return;
    messenger.hideCurrentSnackBar();
    messenger.showSnackBar(
      SnackBar(
        content: Text(
          message,
          style: const TextStyle(
            color: Colors.white,
            fontSize: 12,
            fontWeight: FontWeight.w600,
          ),
        ),
        behavior: SnackBarBehavior.floating,
        backgroundColor: const Color(0xE61E293B),
        duration: Duration(milliseconds: durationMs),
        margin: const EdgeInsets.symmetric(horizontal: 14, vertical: 10),
        padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 8),
        shape: RoundedRectangleBorder(
          borderRadius: BorderRadius.circular(8),
          side: const BorderSide(color: Color(0xFF38BDF8), width: 1),
        ),
      ),
    );
  }

  Future<void> _initServices() async {
    try {
      await WakelockPlus.enable();
    } catch (_) {}

    // 1. Load local/cached TLE immediately for instant startup
    await _orbitalService.loadConstellation(_selectedConstellation);
    _recomputeOrbits();

    // 2. Automatically trigger online CelesTrak TLE refresh at startup in background
    _autoRefreshTleInBackground(_selectedConstellation);

    await _sensorsService.start();
    _attSub = _sensorsService.attitudeStream.listen((att) {
      if (mounted) {
        setState(() => _attitude = att);
      }
    });

    _netService.configureTarget(
      hostPort: _customServerCtrl.text,
      bandwidth: _selectedBandwidth,
    );
    _netService.startPingMonitor();
    _probeCurrentServer(silent: true);

    _netSub = _netService.metricStream.listen((m) {
      if (!mounted) return;
      setState(() {
        _netMetric = m;
        _kbpsHistory.add(m.throughputKbps);
        if (_kbpsHistory.length > 60) {
          _kbpsHistory.removeAt(0);
        }

        // Update 15s sliding window (~30 ticks at 0.5s interval) and session totals
        const int window15s = 30;
        if (_netService.isRunning && m.mode != TestPhaseMode.idle) {
          _rollingKbps.add(m.throughputKbps);
          if (_rollingKbps.length > window15s) _rollingKbps.removeAt(0);
          _sumSessionKbps += m.throughputKbps;
          _cntSessionKbps++;
        }

        if (m.rttMs >= 0) {
          _rollingRtt.add(m.rttMs);
          if (_rollingRtt.length > window15s) _rollingRtt.removeAt(0);
          _rollingJitter.add(m.jitterMs);
          if (_rollingJitter.length > window15s) _rollingJitter.removeAt(0);
          if (_netService.isRunning) {
            _sumSessionRtt += m.rttMs;
            _sumSessionJitter += m.jitterMs;
            _cntSessionRtt++;
          }
        }

        if (_netService.isRunning) {
          _rollingLoss.add(m.packetLossPct);
          if (_rollingLoss.length > window15s) _rollingLoss.removeAt(0);
          _sumSessionLoss += m.packetLossPct;
          _cntSessionLoss++;
        }
      });
    });

    // 1 Hz orbital propagation + continuous raw flight data recording tick
    _orbitalAndRecordTimer = Timer.periodic(const Duration(seconds: 1), (_) {
      _recomputeOrbits();
      if (_recorderService.isRecording) {
        final primary = _visibleSats.isNotEmpty ? _visibleSats.first : null;
        final sample = CorrelatedSample.fromLive(
          att: _attitude,
          constellation: _selectedConstellation,
          primarySat: primary,
          allSats: _visibleSats,
          net: _netMetric,
        );
        _recorderService.recordSample(sample);
        if (mounted) setState(() {});
      }
    });
  }

  Future<void> _autoRefreshTleInBackground(String constellation, {bool showStartToast = false}) async {
    if (showStartToast) {
      _showToast('Synchronisation TLE $constellation (CelesTrak)...', durationMs: 1500);
    }
    final cnt = await _orbitalService.loadConstellation(
      constellation,
      forceOnlineUpdate: true,
    );
    _recomputeOrbits();
    if (mounted) {
      final isOnline = _orbitalService.wasRefreshedOnlineThisSession(constellation);
      _showToast(
        isOnline
            ? '🛰️ TLE $constellation mis à jour en ligne ($cnt satellites)'
            : '🛰️ TLE $constellation chargé depuis le cache ($cnt satellites)',
      );
    }
  }

  void _recomputeOrbits() {
    final res = _orbitalService.computeSkyAndFootprints(
      lat: _attitude.lat,
      lon: _attitude.lon,
      altM: _attitude.altM,
      headingDeg: _attitude.headingDeg,
      pitchDeg: _attitude.pitchDeg,
      rollDeg: _attitude.rollDeg,
      minElevationDeg: 5.0,
    );
    if (mounted) {
      setState(() {
        _visibleSats = res.visibleSatellites;
        _footprints = res.footprints;
      });
    }
  }

  Future<void> _probeCurrentServer({bool silent = false}) async {
    setState(() => _serverOnline = null);
    final res = await _netService.probeServer(hostPort: _customServerCtrl.text);
    if (mounted) {
      setState(() {
        _serverOnline = res.$1;
      });
      if (!silent) {
        _showToast('Serveur ${_customServerCtrl.text} : ${res.$3}');
      }
    }
  }

  Future<void> _onConstellationChanged(String? newConst) async {
    if (newConst == null) return;
    setState(() {
      _selectedConstellation = newConst;
    });
    final cnt = await _orbitalService.loadConstellation(newConst);
    _recomputeOrbits();
    if (!_orbitalService.wasRefreshedOnlineThisSession(newConst)) {
      await _autoRefreshTleInBackground(newConst, showStartToast: true);
    } else {
      _showToast('🛰️ $newConst actif ($cnt satellites)');
    }
  }

  /// Single unified START / STOP action:
  /// - START: launches either the transparent AUTO 4-Mode cycle (3s slices in continuous loop)
  ///   or the specific chosen mode, AND records all 78 raw telemetry columns at 1 Hz (Top 8 satellites).
  /// - STOP: immediately locks against double-tap, snapshots & compresses CSV+JSON into `.tar.gz`.
  Future<void> _onToggleStartStop() async {
    if (_isStoppingOrExporting) {
      return;
    }

    if (_netService.isRunning) {
      setState(() => _isStoppingOrExporting = true);
      _netService.stopTest();
      final tarGzPath = await _recorderService.stopAndExportCompressed();
      if (mounted) {
        setState(() => _isStoppingOrExporting = false);
        if (tarGzPath != null) {
          final fileName = tarGzPath.split('/').last;
          final kb = (_recorderService.lastCompressedBytes / 1024.0).toStringAsFixed(1);
          _showToast('✅ Archive prête : $fileName ($kb Ko)', durationMs: 3200);
        } else {
          _showToast('⏹ Test arrêté');
        }
      }
      return;
    }

    _netService.configureTarget(
      hostPort: _customServerCtrl.text,
      bandwidth: _selectedBandwidth,
    );

    final modeTag = _autoCycleFourModes ? 'AUTO_4MODES' : _selectedMode.code;
    // Reset session & sliding averages for the new test point
    setState(() {
      _rollingKbps.clear();
      _rollingRtt.clear();
      _rollingJitter.clear();
      _rollingLoss.clear();
      _sumSessionKbps = 0.0;
      _cntSessionKbps = 0;
      _sumSessionRtt = 0.0;
      _sumSessionJitter = 0.0;
      _cntSessionRtt = 0;
      _sumSessionLoss = 0.0;
      _cntSessionLoss = 0;
    });
    _recorderService.startSession(
      tag: 'Vol_${_selectedConstellation}_$modeTag',
    );
    _showToast('▶ Enregistrement démarré ($modeTag • ${_selectedBandwidth.id})');

    if (_autoCycleFourModes) {
      await _netService.runContinuousAutoCycleFourModes(
        bandwidth: _selectedBandwidth,
        sliceSeconds: 3,
      );
    } else {
      await _netService.runSingleMode(
        mode: _selectedMode,
        durationSeconds: 0,
        bandwidth: _selectedBandwidth,
      );
    }

    if (_recorderService.isRecording && !_isStoppingOrExporting) {
      if (mounted) setState(() => _isStoppingOrExporting = true);
      final tarGzPath = await _recorderService.stopAndExportCompressed();
      if (mounted) {
        setState(() => _isStoppingOrExporting = false);
        if (tarGzPath != null) {
          final fileName = tarGzPath.split('/').last;
          final kb = (_recorderService.lastCompressedBytes / 1024.0).toStringAsFixed(1);
          _showToast('✅ Archive prête : $fileName ($kb Ko)', durationMs: 3200);
        }
      }
    }
  }

  @override
  void dispose() {
    _orbitalAndRecordTimer?.cancel();
    _attSub?.cancel();
    _netSub?.cancel();
    _sensorsService.dispose();
    _netService.dispose();
    _customServerCtrl.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final isRunning = _netService.isRunning;
    final isRec = _recorderService.isRecording;

    return Scaffold(
      backgroundColor: const Color(0xFF0B1120),
      body: SafeArea(
        child: Padding(
          padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 6),
          child: Column(
            children: [
              // 1. Top Cockpit Header Bar: Constellation + Refresh TLE + Export (.tar.gz)
              _buildTopHeader(isRec),
              const SizedBox(height: 6),

              // 2. Main Unified View: Bright 2D Map + Transparent 360° Compass & Skyview Dome
              Expanded(
                child: FusedCompassMapWidget(
                  attitude: _attitude,
                  visibleSatellites: _visibleSats,
                  footprints: _footprints,
                  constellation: _selectedConstellation,
                  isBenchmarkRunning: isRunning,
                  mountOrientation: _sensorsService.mountOrientation,
                  onToggleMountOrientation: () {
                    setState(() {
                      _sensorsService.toggleMountOrientation();
                    });
                    final mode = _sensorsService.mountOrientation;
                    _showToast(
                      mode == PhoneMountOrientation.upright
                          ? '📱 Mode DEBOUT (écran face au pilote, dos vers le nez)'
                          : '📱 Mode À PLAT (écran vers le ciel, haut vers le nez)',
                    );
                  },
                  onCalibrateTare: () {
                    _sensorsService.calibratePitchRollTare();
                    _showToast('🎯 Tare 0° appliquée (compensation support cabine)');
                  },
                  onResetTare: () {
                    _sensorsService.resetTare();
                    _showToast('🎯 Tare réinitialisée (valeurs brutes capteurs)');
                  },
                ),
              ),
              const SizedBox(height: 6),

              // 3. Live Network Metrics Strip (Kbps, RTT/Jitter, Loss/Retrans + Sparkline)
              _buildMetricsStrip(),
              const SizedBox(height: 6),

              // 4. Bottom Control Deck (Server, 10K-10G ComboBox, AUTO / 4 Modes + Unified START/STOP)
              _buildBottomControlDeck(isRunning),
            ],
          ),
        ),
      ),
    );
  }

  Widget _buildTopHeader(bool isRec) {
    final hasArchive = _recorderService.lastExportedTarGzPath != null;

    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 5),
      decoration: BoxDecoration(
        color: const Color(0xFF0F172A),
        borderRadius: BorderRadius.circular(8),
        border: Border.all(color: const Color(0xFF1E293B)),
      ),
      child: Row(
        children: [
          const Icon(Icons.satellite_alt, color: Color(0xFF38BDF8), size: 18),
          const SizedBox(width: 6),
          DropdownButtonHideUnderline(
            child: DropdownButton<String>(
              value: _selectedConstellation,
              dropdownColor: const Color(0xFF1E293B),
              style: const TextStyle(
                color: Color(0xFFF8FAFC),
                fontWeight: FontWeight.bold,
                fontSize: 13,
              ),
              items: const ['Starlink', 'OneWeb', 'Iridium NEXT', 'GPS (NAVSTAR)']
                  .map((c) => DropdownMenuItem(value: c, child: Text(c)))
                  .toList(),
              onChanged: _onConstellationChanged,
            ),
          ),
          const SizedBox(width: 2),
          IconButton(
            visualDensity: VisualDensity.compact,
            padding: EdgeInsets.zero,
            constraints: const BoxConstraints(minWidth: 30, minHeight: 30),
            tooltip: 'Rafraîchir les TLE en ligne (CelesTrak)',
            icon: const Icon(Icons.sync, color: Color(0xFF38BDF8), size: 17),
            onPressed: () => _autoRefreshTleInBackground(
              _selectedConstellation,
              showStartToast: true,
            ),
          ),
          const Spacer(),
          // Always-visible Export / Share (.tar.gz) button on the right
          InkWell(
            onTap: () async {
              if (_netService.isRunning) {
                _showToast('⏳ Arrêt du test et compression .tar.gz en cours...');
                await _onToggleStartStop();
              } else if (_isStoppingOrExporting || _recorderService.isExporting) {
                _showToast('⏳ Finalisation de l\'archive .tar.gz...');
              }
              final ok = await _recorderService.shareLastSessionFiles();
              if (!ok && mounted) {
                _showToast('Aucune session terminée à partager. Lancez START puis STOP d\'abord.');
              }
            },
            child: Container(
              padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 6),
              decoration: BoxDecoration(
                color: hasArchive ? const Color(0xFF0284C7) : const Color(0xFF1E293B),
                borderRadius: BorderRadius.circular(6),
                border: Border.all(
                  color: hasArchive ? const Color(0xFF38BDF8) : const Color(0xFF475569),
                ),
              ),
              child: Row(
                mainAxisSize: MainAxisSize.min,
                children: [
                  Icon(
                    Icons.ios_share,
                    color: hasArchive ? Colors.white : const Color(0xFF38BDF8),
                    size: 15,
                  ),
                  const SizedBox(width: 5),
                  Text(
                    'Exporter .tar.gz',
                    style: TextStyle(
                      color: hasArchive ? Colors.white : const Color(0xFF38BDF8),
                      fontSize: 11.5,
                      fontWeight: FontWeight.bold,
                    ),
                  ),
                ],
              ),
            ),
          ),
        ],
      ),
    );
  }

  static double _avgList(List<double> list) {
    if (list.isEmpty) return 0.0;
    double s = 0.0;
    for (final v in list) {
      s += v;
    }
    return s / list.length;
  }

  Widget _buildMetricsStrip() {
    final kbps = _netMetric.throughputKbps;
    final rtt = _netMetric.rttMs;
    final jitter = _netMetric.jitterMs;
    final loss = _netMetric.packetLossPct;

    final avg15sKbps = _avgList(_rollingKbps);
    final avgTotKbps = _cntSessionKbps > 0 ? (_sumSessionKbps / _cntSessionKbps) : 0.0;

    final avg15sRtt = _avgList(_rollingRtt);
    final avgTotRtt = _cntSessionRtt > 0 ? (_sumSessionRtt / _cntSessionRtt) : avg15sRtt;
    final avg15sJit = _avgList(_rollingJitter);
    final avgTotJit = _cntSessionRtt > 0 ? (_sumSessionJitter / _cntSessionRtt) : avg15sJit;

    final avg15sLoss = _avgList(_rollingLoss);
    final avgTotLoss = _cntSessionLoss > 0 ? (_sumSessionLoss / _cntSessionLoss) : 0.0;

    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 6),
      decoration: BoxDecoration(
        color: const Color(0xFF0F172A),
        borderRadius: BorderRadius.circular(8),
        border: Border.all(color: const Color(0xFF1E293B)),
      ),
      child: Column(
        mainAxisSize: MainAxisSize.min,
        children: [
          // Row 1: Immediate Real-Time Measurements
          Row(
            children: [
              Expanded(
                flex: 4,
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(
                      'DÉBIT (${_netMetric.testType})',
                      style: const TextStyle(
                        color: Color(0xFF94A3B8),
                        fontSize: 9.5,
                        fontWeight: FontWeight.bold,
                      ),
                    ),
                    const SizedBox(height: 1),
                    Row(
                      crossAxisAlignment: CrossAxisAlignment.baseline,
                      textBaseline: TextBaseline.alphabetic,
                      children: [
                        Text(
                          _formatKbpsValue(kbps),
                          style: const TextStyle(
                            color: Color(0xFF38BDF8),
                            fontSize: 18,
                            fontWeight: FontWeight.bold,
                          ),
                        ),
                        const SizedBox(width: 4),
                        const Text(
                          'Kbps',
                          style: TextStyle(
                            color: Color(0xFF94A3B8),
                            fontSize: 10.5,
                            fontWeight: FontWeight.bold,
                          ),
                        ),
                      ],
                    ),
                  ],
                ),
              ),
              Expanded(
                flex: 3,
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    const Text(
                      'RTT / GIGUE',
                      style: TextStyle(
                        color: Color(0xFF94A3B8),
                        fontSize: 9.5,
                        fontWeight: FontWeight.bold,
                      ),
                    ),
                    const SizedBox(height: 1),
                    Text(
                      rtt >= 0 ? '${rtt.toStringAsFixed(0)} ms' : 'Timeout',
                      style: TextStyle(
                        color: rtt >= 0 ? const Color(0xFF34D399) : const Color(0xFFF87171),
                        fontSize: 14.5,
                        fontWeight: FontWeight.bold,
                      ),
                    ),
                    Text(
                      'Jit: ${jitter.toStringAsFixed(1)} ms',
                      style: const TextStyle(color: Color(0xFF64748B), fontSize: 9.0),
                    ),
                  ],
                ),
              ),
              Expanded(
                flex: 3,
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    const Text(
                      'PERTES / RETR',
                      style: TextStyle(
                        color: Color(0xFF94A3B8),
                        fontSize: 9.5,
                        fontWeight: FontWeight.bold,
                      ),
                    ),
                    const SizedBox(height: 1),
                    Text(
                      '${loss.toStringAsFixed(1)} %',
                      style: TextStyle(
                        color: loss > 2.0 ? const Color(0xFFF87171) : const Color(0xFFE2E8F0),
                        fontSize: 14.5,
                        fontWeight: FontWeight.bold,
                      ),
                    ),
                    Text(
                      'Retr: ${_netMetric.retransmissions}',
                      style: const TextStyle(color: Color(0xFF64748B), fontSize: 9.0),
                    ),
                  ],
                ),
              ),
              SizedBox(
                width: 62,
                height: 32,
                child: CustomPaint(
                  painter: _SparklinePainter(_kbpsHistory),
                ),
              ),
            ],
          ),
          const Padding(
            padding: EdgeInsets.symmetric(vertical: 4),
            child: Divider(height: 1, thickness: 1, color: Color(0xFF1E293B)),
          ),
          // Row 2: FTE Averages Line (Sliding 15s Average for maneuvers + Total Session Average for test cards)
          Row(
            children: [
              Expanded(
                flex: 4,
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(
                      'Moy 15s : ${_formatKbpsValue(avg15sKbps)} Kbps',
                      style: const TextStyle(
                        color: Color(0xFF7DD3FC),
                        fontSize: 10.5,
                        fontWeight: FontWeight.bold,
                      ),
                    ),
                    Text(
                      'Moy Tot : ${_formatKbpsValue(avgTotKbps)} Kbps',
                      style: const TextStyle(
                        color: Color(0xFF94A3B8),
                        fontSize: 10.0,
                        fontWeight: FontWeight.w600,
                      ),
                    ),
                  ],
                ),
              ),
              Expanded(
                flex: 3,
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(
                      'Moy 15s : ${avg15sRtt.toStringAsFixed(0)} ms (${avg15sJit.toStringAsFixed(1)})',
                      style: const TextStyle(
                        color: Color(0xFF6EE7B7),
                        fontSize: 10.5,
                        fontWeight: FontWeight.bold,
                      ),
                    ),
                    Text(
                      'Moy Tot : ${avgTotRtt.toStringAsFixed(0)} ms (${avgTotJit.toStringAsFixed(1)})',
                      style: const TextStyle(
                        color: Color(0xFF94A3B8),
                        fontSize: 10.0,
                        fontWeight: FontWeight.w600,
                      ),
                    ),
                  ],
                ),
              ),
              Expanded(
                flex: 3,
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(
                      'Moy 15s : ${avg15sLoss.toStringAsFixed(1)} %',
                      style: const TextStyle(
                        color: Color(0xFFE2E8F0),
                        fontSize: 10.5,
                        fontWeight: FontWeight.bold,
                      ),
                    ),
                    Text(
                      'Moy Tot : ${avgTotLoss.toStringAsFixed(1)} %',
                      style: const TextStyle(
                        color: Color(0xFF94A3B8),
                        fontSize: 10.0,
                        fontWeight: FontWeight.w600,
                      ),
                    ),
                  ],
                ),
              ),
              const SizedBox(width: 62),
            ],
          ),
        ],
      ),
    );
  }

  Widget _buildBottomControlDeck(bool isRunning) {
    const fteSubtitles = {
      TestPhaseMode.udpDownload: 'Réception RF',
      TestPhaseMode.udpUpload: 'Émission RF',
      TestPhaseMode.tcpDownload: 'DL Fichier/Web',
      TestPhaseMode.tcpUpload: 'UL Vidéo/Data',
    };

    return Container(
      padding: const EdgeInsets.all(9),
      decoration: BoxDecoration(
        color: const Color(0xFF0F172A),
        borderRadius: BorderRadius.circular(10),
        border: Border.all(color: const Color(0xFF1E293B)),
      ),
      child: Column(
        mainAxisSize: MainAxisSize.min,
        children: [
          // Row 1: Server Preset + Custom IP + Probe
          Row(
            children: [
              Icon(
                Icons.circle,
                size: 10,
                color: _serverOnline == null
                    ? const Color(0xFF94A3B8)
                    : (_serverOnline! ? const Color(0xFF22C55E) : const Color(0xFFEF4444)),
              ),
              const SizedBox(width: 6),
              Expanded(
                flex: 5,
                child: Container(
                  height: 34,
                  padding: const EdgeInsets.symmetric(horizontal: 8),
                  decoration: BoxDecoration(
                    color: const Color(0xFF1E293B),
                    borderRadius: BorderRadius.circular(6),
                    border: Border.all(color: const Color(0xFF334155)),
                  ),
                  child: DropdownButtonHideUnderline(
                    child: DropdownButton<ServerEndpointPreset>(
                      isExpanded: true,
                      value: _selectedServerPreset,
                      dropdownColor: const Color(0xFF1E293B),
                      style: const TextStyle(color: Color(0xFFF8FAFC), fontSize: 11.5),
                      items: ServerEndpointPreset.presets
                          .map((p) => DropdownMenuItem(
                                value: p,
                                child: Text(p.label, overflow: TextOverflow.ellipsis),
                              ))
                          .toList(),
                      onChanged: isRunning
                          ? null
                          : (p) {
                              if (p == null) return;
                              setState(() {
                                _selectedServerPreset = p;
                                if (p.id != 'custom') {
                                  _customServerCtrl.text = p.formatted;
                                  _netService.configureTarget(hostPort: p.formatted);
                                  _probeCurrentServer();
                                }
                              });
                            },
                    ),
                  ),
                ),
              ),
              const SizedBox(width: 6),
              Expanded(
                flex: 4,
                child: SizedBox(
                  height: 34,
                  child: TextField(
                    controller: _customServerCtrl,
                    enabled: !isRunning,
                    style: const TextStyle(color: Colors.white, fontSize: 11.5),
                    decoration: InputDecoration(
                      contentPadding: const EdgeInsets.symmetric(horizontal: 8, vertical: 0),
                      filled: true,
                      fillColor: const Color(0xFF1E293B),
                      hintText: 'IP:Port',
                      hintStyle: const TextStyle(color: Color(0xFF64748B), fontSize: 11),
                      border: OutlineInputBorder(
                        borderRadius: BorderRadius.circular(6),
                        borderSide: const BorderSide(color: Color(0xFF334155)),
                      ),
                    ),
                    onSubmitted: (val) {
                      _netService.configureTarget(hostPort: val);
                      _probeCurrentServer();
                    },
                  ),
                ),
              ),
              const SizedBox(width: 5),
              InkWell(
                onTap: isRunning ? null : () => _probeCurrentServer(silent: false),
                child: Container(
                  height: 34,
                  padding: const EdgeInsets.symmetric(horizontal: 8),
                  decoration: BoxDecoration(
                    color: const Color(0xFF1E293B),
                    borderRadius: BorderRadius.circular(6),
                    border: Border.all(color: const Color(0xFF38BDF8)),
                  ),
                  child: const Icon(Icons.network_check, color: Color(0xFF38BDF8), size: 16),
                ),
              ),
            ],
          ),
          const SizedBox(height: 7),

          // Row 2: Bandwidth Limit ComboBox (10K to 10G in Kbps)
          Row(
            children: [
              const Text(
                'Limite Débit :',
                style: TextStyle(
                  color: Color(0xFF94A3B8),
                  fontSize: 11,
                  fontWeight: FontWeight.w600,
                ),
              ),
              const SizedBox(width: 8),
              Expanded(
                child: Container(
                  height: 34,
                  padding: const EdgeInsets.symmetric(horizontal: 8),
                  decoration: BoxDecoration(
                    color: const Color(0xFF1E293B),
                    borderRadius: BorderRadius.circular(6),
                    border: Border.all(color: const Color(0xFF334155)),
                  ),
                  child: DropdownButtonHideUnderline(
                    child: DropdownButton<BandwidthPreset>(
                      isExpanded: true,
                      value: _selectedBandwidth,
                      dropdownColor: const Color(0xFF1E293B),
                      style: const TextStyle(
                        color: Color(0xFF38BDF8),
                        fontSize: 12,
                        fontWeight: FontWeight.bold,
                      ),
                      items: BandwidthPreset.typicalPresets
                          .map((b) => DropdownMenuItem(
                                value: b,
                                child: Text('${b.displayLabel} — ${b.category}',
                                    overflow: TextOverflow.ellipsis),
                              ))
                          .toList(),
                      onChanged: isRunning
                          ? null
                          : (b) {
                              if (b == null) return;
                              setState(() => _selectedBandwidth = b);
                            },
                    ),
                  ),
                ),
              ),
            ],
          ),
          const SizedBox(height: 7),

          // Row 3: FTE Mode Selector: [AUTO 4 MODES (Default)] or Manual Mode with plain-French FTE subtitle
          Row(
            children: [
              Expanded(
                flex: 3,
                child: Padding(
                  padding: const EdgeInsets.only(right: 3),
                  child: InkWell(
                    onTap: isRunning
                        ? null
                        : () => setState(() => _autoCycleFourModes = true),
                    child: Container(
                      padding: const EdgeInsets.symmetric(vertical: 5),
                      decoration: BoxDecoration(
                        color: _autoCycleFourModes
                            ? const Color(0xFF0284C7)
                            : const Color(0xFF1E293B),
                        borderRadius: BorderRadius.circular(6),
                        border: Border.all(
                          color: _autoCycleFourModes
                              ? const Color(0xFF38BDF8)
                              : const Color(0xFF334155),
                        ),
                      ),
                      alignment: Alignment.center,
                      child: Column(
                        mainAxisSize: MainAxisSize.min,
                        children: [
                          Text(
                            'AUTO 4x',
                            style: TextStyle(
                              color: _autoCycleFourModes
                                  ? Colors.white
                                  : const Color(0xFF94A3B8),
                              fontWeight: FontWeight.bold,
                              fontSize: 10.5,
                            ),
                          ),
                          Text(
                            'Cycle 3s',
                            style: TextStyle(
                              color: _autoCycleFourModes
                                  ? const Color(0xFFE0F2FE)
                                  : const Color(0xFF64748B),
                              fontSize: 8.5,
                            ),
                          ),
                        ],
                      ),
                    ),
                  ),
                ),
              ),
              ...TestPhaseMode.activeModes.map((mode) {
                final isSelectedManual = !_autoCycleFourModes && _selectedMode == mode;
                final isActiveNow = isRunning && _netMetric.mode == mode;
                return Expanded(
                  flex: 3,
                  child: Padding(
                    padding: const EdgeInsets.symmetric(horizontal: 1.5),
                    child: InkWell(
                      onTap: isRunning
                          ? null
                          : () => setState(() {
                                _autoCycleFourModes = false;
                                _selectedMode = mode;
                              }),
                      child: Container(
                        padding: const EdgeInsets.symmetric(vertical: 5),
                        decoration: BoxDecoration(
                          color: isActiveNow
                              ? const Color(0xFF059669)
                              : (isSelectedManual
                                  ? const Color(0xFF0284C7)
                                  : const Color(0xFF1E293B)),
                          borderRadius: BorderRadius.circular(6),
                          border: Border.all(
                            color: isActiveNow
                                ? const Color(0xFF34D399)
                                : (isSelectedManual
                                    ? const Color(0xFF38BDF8)
                                    : const Color(0xFF334155)),
                          ),
                        ),
                        alignment: Alignment.center,
                        child: Column(
                          mainAxisSize: MainAxisSize.min,
                          children: [
                            Text(
                              mode.code.replaceAll('_', ' '),
                              style: TextStyle(
                                color: (isSelectedManual || isActiveNow)
                                    ? Colors.white
                                    : const Color(0xFF94A3B8),
                                fontWeight: FontWeight.bold,
                                fontSize: 10,
                              ),
                            ),
                            Text(
                              fteSubtitles[mode] ?? '',
                              style: TextStyle(
                                color: (isSelectedManual || isActiveNow)
                                    ? const Color(0xFFE0F2FE)
                                    : const Color(0xFF64748B),
                                fontSize: 8.0,
                              ),
                              overflow: TextOverflow.ellipsis,
                            ),
                          ],
                        ),
                      ),
                    ),
                  ),
                );
              }),
            ],
          ),
          const SizedBox(height: 8),

          // Row 4: Single Unified START / STOP Button
          SizedBox(
            width: double.infinity,
            child: ElevatedButton.icon(
              style: ElevatedButton.styleFrom(
                backgroundColor: _isStoppingOrExporting
                    ? const Color(0xFFD97706)
                    : (isRunning ? const Color(0xFFDC2626) : const Color(0xFF059669)),
                foregroundColor: Colors.white,
                padding: const EdgeInsets.symmetric(vertical: 12),
                shape: RoundedRectangleBorder(
                  borderRadius: BorderRadius.circular(8),
                ),
              ),
              onPressed: _isStoppingOrExporting ? null : _onToggleStartStop,
              icon: Icon(
                _isStoppingOrExporting
                    ? Icons.hourglass_top
                    : (isRunning ? Icons.stop_circle : Icons.play_circle_fill),
                size: 20,
              ),
              label: Text(
                _isStoppingOrExporting
                    ? 'COMPRESSION .tar.gz EN COURS...'
                    : (isRunning
                        ? 'STOP (● REC ${_recorderService.sampleCount}s • ${_netMetric.testType})'
                        : (_autoCycleFourModes
                            ? 'START (AUTO 4 MODES EN BOUCLE + REC BRUT)'
                            : 'START (${_selectedMode.code.replaceAll("_", " ")} CONTINU + REC BRUT)')),
                style: const TextStyle(fontWeight: FontWeight.bold, fontSize: 12.5),
              ),
            ),
          ),
        ],
      ),
    );
  }

  static String _formatKbpsValue(double kbps) {
    if (kbps <= 0) return '0.0';
    if (kbps < 100) return kbps.toStringAsFixed(1);
    final intVal = kbps.round().toString();
    final buf = StringBuffer();
    for (int i = 0; i < intVal.length; i++) {
      if (i > 0 && (intVal.length - i) % 3 == 0) {
        buf.write(' ');
      }
      buf.write(intVal[i]);
    }
    return buf.toString();
  }
}

class _SparklinePainter extends CustomPainter {
  final List<double> values;
  _SparklinePainter(this.values);

  @override
  void paint(Canvas canvas, Size size) {
    if (values.length < 2) return;
    double maxV = 10.0;
    for (final v in values) {
      if (v > maxV) maxV = v;
    }

    final path = Path();
    for (int i = 0; i < values.length; i++) {
      final x = (i / (values.length - 1)) * size.width;
      final y = size.height - (values[i] / maxV).clamp(0.0, 1.0) * (size.height - 4) - 2;
      if (i == 0) {
        path.moveTo(x, y);
      } else {
        path.lineTo(x, y);
      }
    }

    canvas.drawPath(
      path,
      Paint()
        ..style = PaintingStyle.stroke
        ..strokeWidth = 1.6
        ..color = const Color(0xFF38BDF8),
    );
  }

  @override
  bool shouldRepaint(covariant _SparklinePainter oldDelegate) => true;
}
